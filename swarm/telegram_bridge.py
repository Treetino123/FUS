"""Bidirectional Telegram Bridge for Heads-Up CEO.

- Employees message the CEO in Telegram with persona headers, budget counters, and inline action buttons.
- Resolving a Decision Card on Even Realities G2 edits the Telegram message live.
- Clicking an inline button or sending a command/message in Telegram syncs straight back to the G2 HUD.
"""
import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict, Optional
import httpx
from config import Config

logger = logging.getLogger("swarm.telegram")

AGENT_BADGES = {
    "scout": "Scout · EU Tenders & Sales",
    "relay": "Relay · Chief of Staff",
    "pulse": "Pulse · Crypto & DeFi",
    "ticker": "Ticker · Stocks & Energy",
    "wire": "Wire · News & Intel",
}


class TelegramSwarmBridge:
    def __init__(self):
        self._offset: int = 0
        self._running: bool = False

    @property
    def configured(self) -> bool:
        return bool(
            (Config.TELEGRAM_BOT_TOKEN or "").strip()
            and (Config.TELEGRAM_CHAT_ID or "").strip()
            and not Config.TELEGRAM_BOT_TOKEN.startswith("123456789:")
        )

    @property
    def _base_url(self) -> str:
        return f"https://api.telegram.org/bot{Config.TELEGRAM_BOT_TOKEN}"

    def _format_decision_text(self, decision: Dict[str, Any], agent: Optional[Dict[str, Any]] = None) -> str:
        codename = decision.get("agent_codename", "scout")
        badge = AGENT_BADGES.get(codename, f"🤖 {codename.upper()}")
        budget = f" ({agent['actions_today']}/{agent['daily_action_limit']} today)" if agent else ""
        priority = decision.get("priority", "NORMAL")
        prio_icon = "🔴" if priority == "URGENT" else ("🟠" if priority == "HIGH" else "🟢")
        lines = "\n".join(f"• {l}" for l in (decision.get("hud_lines") or []))
        status = decision.get("status", "PENDING")
        footer = ""
        if status != "PENDING":
            via = decision.get("resolved_via") or "HUD"
            note = f"\n📝 {decision['resolution_note']}" if decision.get("resolution_note") else ""
            footer = f"\n\n━━━━━━━━━━━━━━\n<b>{status}</b> via <code>{via}</code>{note}"

        return (
            f"{prio_icon} <b>{badge}</b>{budget}\n"
            f"<b>{decision.get('headline', '')}</b>\n\n"
            f"{lines}{footer}"
        )

    def _decision_keyboard(self, decision: Dict[str, Any]) -> Dict[str, Any]:
        did = decision["id"]
        codename = decision.get("agent_codename", "scout")
        row1 = [
            {"text": "✅ Approve", "callback_data": f"dec:{did}:APPROVED"},
            {"text": "❌ Reject", "callback_data": f"dec:{did}:REJECTED"},
        ]
        row2 = []
        if codename != "scout":
            row2.append({"text": "🔀 Delegate → Scout", "callback_data": f"del:{did}:scout"})
        row2.append({"text": f"⏸ Pause {codename.title()}", "callback_data": f"pause:{codename}"})
        return {"inline_keyboard": [row1, row2]}

    async def send_decision_card(
        self, decision: Dict[str, Any], agent: Optional[Dict[str, Any]] = None
    ) -> Optional[int]:
        if not self.configured:
            return None
        payload: Dict[str, Any] = {
            "chat_id": Config.TELEGRAM_CHAT_ID,
            "text": self._format_decision_text(decision, agent),
            "parse_mode": "HTML",
            "reply_markup": self._decision_keyboard(decision),
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self._base_url}/sendMessage", json=payload)
                if resp.status_code == 200:
                    return resp.json().get("result", {}).get("message_id")
                logger.warning("Telegram sendMessage HTTP %s: %s", resp.status_code, resp.text[:200])
        except Exception as e:
            logger.warning("Telegram send_decision_card error: %s", e)
        return None

    async def update_decision_card(
        self, decision: Dict[str, Any], agent: Optional[Dict[str, Any]] = None
    ) -> bool:
        tg_id = decision.get("telegram_message_id")
        if not self.configured or not tg_id:
            return False
        payload = {
            "chat_id": Config.TELEGRAM_CHAT_ID,
            "message_id": tg_id,
            "text": self._format_decision_text(decision, agent),
            "parse_mode": "HTML",
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self._base_url}/editMessageText", json=payload)
                return resp.status_code == 200
        except Exception as e:
            logger.warning("Telegram editMessageText error: %s", e)
            return False

    async def send_employee_message(
        self, codename: str, text: str, reply_to_message_id: Optional[int] = None
    ) -> Optional[int]:
        if not self.configured:
            return None
        badge = AGENT_BADGES.get(codename, f"🤖 {codename.upper()}")
        payload: Dict[str, Any] = {
            "chat_id": Config.TELEGRAM_CHAT_ID,
            "text": f"<b>{badge}</b>\n{text}",
            "parse_mode": "HTML",
        }
        if reply_to_message_id:
            payload["reply_to_message_id"] = reply_to_message_id
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self._base_url}/sendMessage", json=payload)
                if resp.status_code == 200:
                    return resp.json().get("result", {}).get("message_id")
        except Exception as e:
            logger.warning("Telegram send_employee_message error: %s", e)
        return None

    async def answer_callback(self, callback_query_id: str, text: str):
        if not self.configured:
            return
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                await client.post(
                    f"{self._base_url}/answerCallbackQuery",
                    json={"callback_query_id": callback_query_id, "text": text[:180]},
                )
        except Exception:
            pass

    async def poll_loop(
        self,
        on_callback: Callable[[str, str], Awaitable[str]],
        on_text_message: Callable[[str, str, int], Awaitable[None]],
    ):
        """Long-polls Telegram getUpdates for inline button clicks & incoming CEO messages."""
        if not self.configured:
            logger.info("Telegram bridge running in local mirror mode (set TELEGRAM_BOT_TOKEN & TELEGRAM_CHAT_ID to enable live Bot API).")
            return

        self._running = True
        logger.info("Telegram bidirectional long-polling started for chat %s.", Config.TELEGRAM_CHAT_ID)
        while self._running:
            try:
                async with httpx.AsyncClient(timeout=25.0) as client:
                    resp = await client.get(
                        f"{self._base_url}/getUpdates",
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
                            reply = await on_callback(data, cb["id"])
                            await self.answer_callback(cb["id"], reply)
                            continue
                        msg = upd.get("message")
                        if msg and msg.get("text"):
                            sender = (
                                msg.get("from", {}).get("first_name")
                                or msg.get("from", {}).get("username")
                                or "Telegram"
                            )
                            await on_text_message(sender, msg["text"], msg["message_id"])
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning("Telegram poll error: %s", e)
                await asyncio.sleep(5)

    def stop(self):
        self._running = False
