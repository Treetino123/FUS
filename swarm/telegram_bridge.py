"""Bidirectional Multi-Workspace Telegram Bridge for Heads-Up CEO.

- Supports ONE shared platform Telegram bot with 2-tap deep-link pairing (`/start pair_<CODE>`)
  so non-technical users never touch @BotFather or .env.
- Also supports legacy single-user TELEGRAM_CHAT_ID and optional per-workspace custom bot tokens.
- Supports inline Approve/Dismiss/Delegate/Pause/Undo buttons, live editMessageText sync,
  forwarded VIP messages, and Telegram voice notes.
"""
import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict, Optional

import httpx

from config import Config

logger = logging.getLogger("swarm.telegram")


class TelegramSwarmBridge:
    def __init__(self):
        self._offset: int = 0
        self._running: bool = False
        self._bot_username: str = ""
        self._bot_info_checked: bool = False

    @property
    def has_platform_bot(self) -> bool:
        tok = (Config.TELEGRAM_BOT_TOKEN or "").strip()
        return bool(tok and ":" in tok and not tok.startswith("123456789:"))

    @property
    def configured(self) -> bool:
        """True if legacy single-user bot+chat is configured OR platform bot is active."""
        return bool(self.has_platform_bot and (Config.TELEGRAM_CHAT_ID or "").strip())

    def _base_url(self, bot_token: Optional[str] = None) -> str:
        tok = (bot_token or Config.TELEGRAM_BOT_TOKEN or "").strip()
        return f"https://api.telegram.org/bot{tok}"

    async def get_bot_username(self, bot_token: Optional[str] = None) -> str:
        """Fetches and caches the platform bot @username for 2-tap deep-link pairing."""
        if not bot_token and self._bot_username:
            return self._bot_username
        tok = (bot_token or Config.TELEGRAM_BOT_TOKEN or "").strip()
        if not tok or ":" not in tok or tok.startswith("123456789:"):
            return ""
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(f"https://api.telegram.org/bot{tok}/getMe")
                if resp.status_code == 200 and resp.json().get("ok"):
                    uname = resp.json()["result"].get("username", "")
                    if not bot_token:
                        self._bot_username = uname
                        self._bot_info_checked = True
                    return uname
        except Exception as e:
            logger.warning("Telegram getMe failed: %s", e)
        return ""

    def _resolve_chat_and_token(self, workspace: Optional[Dict[str, Any]] = None) -> tuple[str, str]:
        if workspace:
            chat_id = (workspace.get("telegram_chat_id") or "").strip()
            custom_tok = (workspace.get("telegram_bot_token") or "").strip()
            if chat_id:
                tok = custom_tok or (Config.TELEGRAM_BOT_TOKEN or "").strip()
                if tok and ":" in tok and not tok.startswith("123456789:"):
                    return chat_id, tok
            # Backward compat for 'default' workspace using .env TELEGRAM_CHAT_ID
            if workspace.get("workspace_id") == "default" and self.configured:
                return Config.TELEGRAM_CHAT_ID.strip(), Config.TELEGRAM_BOT_TOKEN.strip()
            return "", ""
        if self.configured:
            return Config.TELEGRAM_CHAT_ID.strip(), Config.TELEGRAM_BOT_TOKEN.strip()
        return "", ""

    def _badge_for(self, codename: str, agent: Optional[Dict[str, Any]] = None) -> str:
        if agent:
            return f"{agent.get('display_name', codename.title())} · {agent.get('role', 'Helper')}"
        return f"{codename.title()}"

    def _format_decision_text(self, decision: Dict[str, Any], agent: Optional[Dict[str, Any]] = None) -> str:
        codename = decision.get("agent_codename", "helper")
        badge = self._badge_for(codename, agent)
        budget = f" ({agent['actions_today']}/{agent['daily_action_limit']} today)" if agent else ""
        priority = decision.get("priority", "NORMAL")
        prio_icon = "🔴" if priority == "URGENT" else ("🟠" if priority == "HIGH" else "🟢")
        lines = "\n".join(f"• {l}" for l in (decision.get("hud_lines") or []))
        status = decision.get("status", "PENDING")
        footer = ""
        if status == "PENDING_UNDO":
            footer = "\n\n━━━━━━━━━━━━━━\n⏳ <b>Executing shortly…</b> tap Undo to cancel"
        elif status != "PENDING":
            via = decision.get("resolved_via") or "HUD"
            note = f"\n📝 {decision['resolution_note']}" if decision.get("resolution_note") else ""
            footer = f"\n\n━━━━━━━━━━━━━━\n<b>{status}</b> via <code>{via}</code>{note}"

        return (
            f"{prio_icon} <b>{badge}</b>{budget}\n"
            f"<b>{decision.get('headline', '')}</b>\n\n"
            f"{lines}{footer}"
        )

    def _decision_keyboard(
        self, decision: Dict[str, Any], delegate_target: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        did = decision["id"]
        codename = decision.get("agent_codename", "helper")
        verb = decision.get("action_verb") or "Approve"
        if decision.get("status") == "PENDING_UNDO":
            return {"inline_keyboard": [[{"text": "↩️ Undo", "callback_data": f"undo:{did}"}]]}
        row1 = [
            {"text": f"✅ {verb}", "callback_data": f"dec:{did}:APPROVED"},
            {"text": "❌ Dismiss", "callback_data": f"dec:{did}:REJECTED"},
        ]
        row2 = []
        if delegate_target and delegate_target.get("codename") != codename:
            tcode = delegate_target["codename"]
            tname = delegate_target.get("display_name", tcode.title())
            row2.append({"text": f"🔀 Hand off → {tname}", "callback_data": f"del:{did}:{tcode}"})
        row2.append({"text": f"⏸ Pause {codename.title()}", "callback_data": f"pause:{codename}"})
        return {"inline_keyboard": [row1, row2]}

    async def send_decision_card(
        self,
        decision: Dict[str, Any],
        agent: Optional[Dict[str, Any]] = None,
        workspace: Optional[Dict[str, Any]] = None,
        delegate_target: Optional[Dict[str, Any]] = None,
    ) -> Optional[int]:
        chat_id, tok = self._resolve_chat_and_token(workspace)
        if not chat_id or not tok:
            return None
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "text": self._format_decision_text(decision, agent),
            "parse_mode": "HTML",
            "reply_markup": self._decision_keyboard(decision, delegate_target),
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self._base_url(tok)}/sendMessage", json=payload)
                if resp.status_code == 200:
                    return resp.json().get("result", {}).get("message_id")
                logger.warning("Telegram sendMessage HTTP %s: %s", resp.status_code, resp.text[:200])
        except Exception as e:
            logger.warning("Telegram send_decision_card error: %s", e)
        return None

    async def update_decision_card(
        self,
        decision: Dict[str, Any],
        agent: Optional[Dict[str, Any]] = None,
        workspace: Optional[Dict[str, Any]] = None,
    ) -> bool:
        tg_id = decision.get("telegram_message_id")
        chat_id, tok = self._resolve_chat_and_token(workspace)
        if not chat_id or not tok or not tg_id:
            return False
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": tg_id,
            "text": self._format_decision_text(decision, agent),
            "parse_mode": "HTML",
        }
        if decision.get("status") in ("PENDING", "PENDING_UNDO"):
            payload["reply_markup"] = self._decision_keyboard(decision)
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self._base_url(tok)}/editMessageText", json=payload)
                return resp.status_code == 200
        except Exception as e:
            logger.warning("Telegram editMessageText error: %s", e)
            return False

    async def send_employee_message(
        self,
        codename: str,
        text: str,
        reply_to_message_id: Optional[int] = None,
        agent: Optional[Dict[str, Any]] = None,
        workspace: Optional[Dict[str, Any]] = None,
        chat_id_override: Optional[str] = None,
    ) -> Optional[int]:
        chat_id, tok = self._resolve_chat_and_token(workspace)
        if chat_id_override:
            chat_id = str(chat_id_override)
            if not tok and self.has_platform_bot:
                tok = Config.TELEGRAM_BOT_TOKEN.strip()
        if not chat_id or not tok:
            return None
        badge = self._badge_for(codename, agent)
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "text": f"<b>{badge}</b>\n{text}",
            "parse_mode": "HTML",
        }
        if reply_to_message_id:
            payload["reply_to_message_id"] = reply_to_message_id
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self._base_url(tok)}/sendMessage", json=payload)
                if resp.status_code == 200:
                    return resp.json().get("result", {}).get("message_id")
        except Exception as e:
            logger.warning("Telegram send_employee_message error: %s", e)
        return None

    async def download_file_bytes(self, file_id: str, bot_token: Optional[str] = None) -> Optional[bytes]:
        tok = (bot_token or Config.TELEGRAM_BOT_TOKEN or "").strip()
        if not tok or not file_id:
            return None
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.get(f"{self._base_url(tok)}/getFile", params={"file_id": file_id})
                if r.status_code != 200 or not r.json().get("ok"):
                    return None
                fpath = r.json()["result"]["file_path"]
                dl = await client.get(f"https://api.telegram.org/file/bot{tok}/{fpath}")
                if dl.status_code == 200:
                    return dl.content
        except Exception as e:
            logger.warning("Telegram download_file_bytes error: %s", e)
        return None

    async def answer_callback(self, callback_query_id: str, text: str, bot_token: Optional[str] = None):
        tok = (bot_token or Config.TELEGRAM_BOT_TOKEN or "").strip()
        if not tok:
            return
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                await client.post(
                    f"{self._base_url(tok)}/answerCallbackQuery",
                    json={"callback_query_id": callback_query_id, "text": text[:180]},
                )
        except Exception:
            pass

    async def poll_loop(
        self,
        on_callback: Callable[[str, str, str], Awaitable[str]],
        on_text_message: Callable[[str, str, int, str, str], Awaitable[None]],
        on_voice_message: Optional[Callable[[str, bytes, int, str], Awaitable[None]]] = None,
    ):
        """Long-polls Telegram getUpdates for inline buttons, messages, forwards, pairings & voice notes."""
        if not self.has_platform_bot:
            logger.info("Telegram bridge running in local mode (set TELEGRAM_BOT_TOKEN to enable live 2-tap pairing).")
            return

        await self.get_bot_username()
        self._running = True
        logger.info("Telegram multi-workspace long-polling started (@%s).", self._bot_username or "bot")
        while self._running:
            try:
                async with httpx.AsyncClient(timeout=25.0) as client:
                    resp = await client.get(
                        f"{self._base_url()}/getUpdates",
                        params={"offset": self._offset, "timeout": 15},
                    )
                    if resp.status_code != 200:
                        await asyncio.sleep(5)
                        continue
                    for upd in resp.json().get("result", []):
                        self._offset = max(self._offset, upd["update_id"] + 1)
                        cb = upd.get("callback_query")
                        if cb:
                            data = cb.get("data", "")
                            chat_id = str((cb.get("message") or {}).get("chat", {}).get("id", ""))
                            reply = await on_callback(data, cb["id"], chat_id)
                            await self.answer_callback(cb["id"], reply)
                            continue
                        msg = upd.get("message")
                        if not msg:
                            continue
                        chat_id = str((msg.get("chat") or {}).get("id", ""))
                        sender = (
                            msg.get("from", {}).get("first_name")
                            or msg.get("from", {}).get("username")
                            or "Telegram"
                        )
                        # Detect forwarded messages cleanly (Bot API 7.0+ forward_origin or legacy forward_from)
                        forwarded_from = ""
                        fo = msg.get("forward_origin") or {}
                        if fo:
                            su = fo.get("sender_user") or {}
                            forwarded_from = (
                                su.get("first_name")
                                or fo.get("sender_user_name")
                                or (fo.get("chat") or {}).get("title")
                                or "Forwarded"
                            )
                        elif msg.get("forward_from"):
                            forwarded_from = msg["forward_from"].get("first_name") or "Forwarded"
                        elif msg.get("forward_sender_name"):
                            forwarded_from = msg["forward_sender_name"]

                        if msg.get("voice") and on_voice_message:
                            file_id = msg["voice"].get("file_id", "")
                            ogg_bytes = await self.download_file_bytes(file_id)
                            if ogg_bytes:
                                await on_voice_message(sender, ogg_bytes, msg["message_id"], chat_id)
                            continue

                        text = msg.get("text") or msg.get("caption")
                        if text:
                            await on_text_message(sender, text, msg["message_id"], chat_id, forwarded_from)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning("Telegram poll error: %s", e)
                await asyncio.sleep(5)

    def stop(self):
        self._running = False
