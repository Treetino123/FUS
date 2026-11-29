"""Multi-Workspace Swarm Runtime: Heartbeats, Signal Guardrails, 5s Undo Buffer, Artifacts & Realtime EventBus."""
import asyncio
import logging
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from fastapi import WebSocket

from swarm.agents import (
    BaseAgent,
    PulseAgent,
    RelayAgent,
    ScoutAgent,
    TickerAgent,
    WireAgent,
    resolve_plugin,
)
from swarm.router import parse_ceo_command, propose_agents_from_goal, transcribe_audio_bytes
from swarm.store import ACTION_MODE_VERBS, SwarmStore
from swarm.telegram_bridge import TelegramSwarmBridge
from swarm.templates import get_starter_pack

logger = logging.getLogger("swarm.runtime")


class EventBus:
    """Broadcasts live state changes to connected Even G2 HUDs & Phone/Web HQ clients per workspace."""

    def __init__(self):
        self._clients: Dict[WebSocket, str] = {}

    async def connect(self, ws: WebSocket, workspace_id: str = "default"):
        await ws.accept()
        self._clients[ws] = workspace_id

    def disconnect(self, ws: WebSocket):
        self._clients.pop(ws, None)

    async def broadcast(self, event_type: str, payload: Dict[str, Any], workspace_id: str = "default"):
        dead = []
        message = {"type": event_type, "payload": payload, "ts": datetime.now().isoformat()}
        for ws, ws_id in list(self._clients.items()):
            if ws_id != workspace_id:
                continue
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._clients.pop(ws, None)


class SwarmRuntime:
    def __init__(
        self,
        store: Optional[SwarmStore] = None,
        telegram: Optional[TelegramSwarmBridge] = None,
        undo_delay_sec: float = 5.0,
    ):
        self.store = store or SwarmStore()
        self.telegram = telegram or TelegramSwarmBridge()
        self.bus = EventBus()
        self.undo_delay_sec = undo_delay_sec
        # Preserved for direct plugin access / test patching on built-ins
        self.plugins: Dict[str, BaseAgent] = {
            "scout": ScoutAgent(),
            "relay": RelayAgent(),
            "pulse": PulseAgent(),
            "ticker": TickerAgent(),
            "wire": WireAgent(),
        }
        self._bg_tasks: List[asyncio.Task] = []
        self._undo_tasks: Dict[int, asyncio.Task] = {}
        self._catchup_notes: Dict[str, str] = {}

    def _get_plugin(self, agent_row: Dict[str, Any]) -> BaseAgent:
        code = (agent_row.get("codename") or "").lower()
        atype = (agent_row.get("agent_type") or "").lower()
        if code in self.plugins and (
            atype in ("", "builtin", "treetino_scout", "telegram_triage", "pulse_builtin", "ticker_builtin")
            or (code == "wire" and atype == "news_watcher" and not (agent_row.get("config") or {}).get("feeds"))
        ):
            return self.plugins[code]
        return resolve_plugin(agent_row)

    def _is_quiet_or_paused(self, workspace: Dict[str, Any]) -> bool:
        if workspace.get("focus_mode"):
            return True
        snooze = (workspace.get("snooze_until") or "").strip()
        if snooze:
            try:
                if datetime.fromisoformat(snooze) > datetime.now():
                    return True
            except Exception:
                pass
        qs = (workspace.get("quiet_start") or "").strip()
        qe = (workspace.get("quiet_end") or "").strip()
        if qs and qe and len(qs) == 5 and len(qe) == 5:
            now_hm = datetime.now().strftime("%H:%M")
            if qs < qe:
                if qs <= now_hm < qe:
                    return True
            else:
                # Overnight window e.g. 22:00 -> 07:30
                if now_hm >= qs or now_hm < qe:
                    return True
        return False

    def _is_telegram_live(self, workspace: Dict[str, Any]) -> bool:
        chat_id, tok = self.telegram._resolve_chat_and_token(workspace)
        return bool(chat_id and tok)

    def get_hud_snapshot(self, workspace_id: str = "default") -> Dict[str, Any]:
        ws = self.store.get_workspace(workspace_id)
        agents = self.store.list_agents(workspace_id=workspace_id)
        pending_undo = self.store.list_decisions(status="PENDING_UNDO", limit=5, workspace_id=workspace_id)
        pending = self.store.list_decisions(status="PENDING", limit=15, workspace_id=workspace_id)
        recent = self.store.list_decisions(limit=25, workspace_id=workspace_id)
        messages = self.store.list_messages(limit=25, workspace_id=workspace_id)
        artifacts = self.store.list_artifacts(workspace_id=workspace_id, limit=30)
        tg_live = self._is_telegram_live(ws)

        # Attach friendly display_name onto decision cards
        name_map = {a["codename"]: a["display_name"] for a in agents}
        for d in (*pending_undo, *pending, *recent):
            d["agent_name"] = name_map.get(d["agent_codename"], d["agent_codename"].title())

        active_count = sum(1 for a in agents if a["status"] in ("ACTIVE", "WORKING", "NEEDS_APPROVAL"))
        if ws.get("focus_mode"):
            header = f"Focus Mode · {len(pending)} waiting"
        else:
            header = f"{active_count}/{len(agents)} on duty · {len(pending)} waiting · Telegram {'on' if tg_live else 'offline'}"

        return {
            "user": self.store.get_user_by_workspace(workspace_id),
            "workspace": {
                "workspace_id": ws["workspace_id"],
                "display_name": ws["display_name"],
                "pairing_code": ws["pairing_code"],
                "webhook_token": ws["webhook_token"],
                "telegram_connected": tg_live,
                "focus_mode": ws["focus_mode"],
                "snooze_until": ws["snooze_until"],
                "quiet_start": ws["quiet_start"],
                "quiet_end": ws["quiet_end"],
                "glasses_wearing": ws["glasses_wearing"],
                "glasses_battery": ws["glasses_battery"],
                "onboarded": ws["onboarded"] or len(agents) > 0,
            },
            "header": header,
            "telegram_live": tg_live,
            "catchup_note": self._catchup_notes.get(workspace_id, ""),
            "agents": agents,
            "pending_undo": pending_undo,
            "pending_decisions": pending,
            "all_decisions": recent,
            "artifacts": artifacts,
            "messages": messages,
        }

    async def start_background_loops(self):
        self._bg_tasks.append(asyncio.create_task(self._heartbeat_loop()))
        self._bg_tasks.append(
            asyncio.create_task(
                self.telegram.poll_loop(
                    on_callback=self._on_telegram_callback,
                    on_text_message=self._on_telegram_message,
                    on_voice_message=self._on_telegram_voice,
                )
            )
        )

    async def stop_background_loops(self):
        self.telegram.stop()
        for t in list(self._undo_tasks.values()):
            t.cancel()
        self._undo_tasks.clear()
        for t in self._bg_tasks:
            t.cancel()
        self._bg_tasks.clear()

    async def _heartbeat_loop(self):
        last_run: Dict[Tuple[str, str], float] = {}
        while True:
            try:
                now_ts = asyncio.get_event_loop().time()
                ws_cache = {w["workspace_id"]: w for w in self.store.list_workspaces()}
                for ag in self.store.list_all_agents():
                    ws_id = ag.get("workspace_id", "default")
                    ws = ws_cache.get(ws_id)
                    if ws and self._is_quiet_or_paused(ws):
                        continue
                    code = ag["codename"]
                    if ag["status"] != "ACTIVE":
                        continue
                    interval = max(30, int(ag.get("heartbeat_sec", 300)))
                    key = (ws_id, code)
                    if now_ts - last_run.get(key, 0.0) >= interval:
                        last_run[key] = now_ts
                        await self.trigger_heartbeat(code, workspace_id=ws_id, manual=False)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning("Heartbeat loop error: %s", e)
            await asyncio.sleep(15)

    def _pick_delegate_target(self, exclude_codename: str, workspace_id: str) -> Optional[Dict[str, Any]]:
        candidates = [
            ag for ag in self.store.list_agents(workspace_id=workspace_id)
            if ag["codename"] != exclude_codename and ag["status"] != "PAUSED"
        ]
        if not candidates:
            return None
        # Prefer actionable / research helpers over raw URL-diff or price-guardrail watchers
        priority_order = {
            "treetino_scout": 0,
            "opportunity_radar": 1,
            "telegram_triage": 2,
            "webhook_bridge": 3,
            "news_watcher": 4,
            "market_guardrail": 5,
            "page_watcher": 6,
        }
        candidates.sort(key=lambda a: priority_order.get((a.get("agent_type") or "").lower(), 5))
        return candidates[0]

    async def trigger_heartbeat(
        self, codename: str, workspace_id: str = "default", manual: bool = True
    ) -> Dict[str, Any]:
        code = codename.lower()
        agent_row = self.store.get_agent(code, workspace_id=workspace_id)
        if not agent_row:
            return {"ok": False, "error": f"Unknown helper '{codename}'"}
        if agent_row["status"] == "PAUSED":
            return {"ok": False, "error": f"{agent_row['display_name']} is currently paused. Resume them first."}
        if int(agent_row.get("actions_today", 0)) >= int(agent_row.get("daily_action_limit", 1)):
            self.store.set_agent_status(code, "BUDGET_EXCEEDED", workspace_id=workspace_id)
            await self.bus.broadcast("hud_update", self.get_hud_snapshot(workspace_id), workspace_id=workspace_id)
            return {
                "ok": False,
                "error": f"{agent_row['display_name']} reached today's limit ({agent_row['daily_action_limit']}/{agent_row['daily_action_limit']}). Raise the daily limit in Edit to run again.",
            }

        plugin = self._get_plugin(agent_row)
        self.store.set_agent_status(code, "WORKING", workspace_id=workspace_id)
        run_cfg = dict(agent_row.get("config") or {})
        run_cfg["_manual"] = manual
        user_profile = self.store.get_user_by_workspace(workspace_id) or {}
        profile_ctx = " · ".join(p for p in (user_profile.get("role_title"), user_profile.get("bio_context")) if p)
        run_cfg["_instructions"] = " | ".join(p for p in (agent_row.get("instructions") or "", profile_ctx) if p)
        run_cfg["_action_mode"] = agent_row.get("action_mode") or "SAVE"

        try:
            cards = await asyncio.to_thread(plugin.heartbeat, run_cfg)
        except Exception as e:
            logger.warning("Heartbeat failed for %s/%s: %s", workspace_id, code, e)
            self.store.set_agent_status(code, "ACTIVE", f"Check failed: {e}", workspace_id=workspace_id)
            return {"ok": False, "error": f"Couldn't reach live data right now ({e})."}

        # Persist updated page hash or wallet balance if watcher ran
        if "_new_hash" in run_cfg:
            self.store.update_agent(
                code,
                workspace_id=workspace_id,
                config={"last_hash": run_cfg["_new_hash"]},
            )
        if "_new_balance" in run_cfg:
            self.store.update_agent(
                code,
                workspace_id=workspace_id,
                config={"last_balance": run_cfg["_new_balance"]},
            )

        ws = self.store.get_workspace(workspace_id)
        delegate_target = self._pick_delegate_target(code, workspace_id)
        created_cards = []
        for spec in cards:
            mode = spec.get("action_mode") or agent_row.get("action_mode") or "SAVE"
            verb = spec.get("action_verb") or ACTION_MODE_VERBS.get(mode, "Approve")
            dec, created = self.store.create_decision(
                agent_codename=code,
                headline=spec["headline"],
                hud_lines=spec.get("hud_lines", []),
                full_detail=spec.get("full_detail", ""),
                priority=spec.get("priority", "NORMAL"),
                proposed_action_type=spec.get("proposed_action_type", "APPROVE_ACTION"),
                proposed_payload=spec.get("proposed_payload", {}),
                external_key=spec.get("external_key"),
                action_verb=verb,
                action_mode=mode,
                workspace_id=workspace_id,
            )
            if created:
                created_cards.append(dec)
                refreshed_agent = self.store.get_agent(code, workspace_id=workspace_id)
                tg_id = await self.telegram.send_decision_card(
                    dec, refreshed_agent, workspace=ws, delegate_target=delegate_target
                )
                if tg_id:
                    self.store.set_decision_telegram_id(dec["id"], tg_id)
                    dec["telegram_message_id"] = tg_id
                self.store.add_message(
                    agent_codename=code,
                    sender="AGENT",
                    content=f"New card #{dec['id']}: {dec['headline']}",
                    channel="TELEGRAM" if tg_id else "SWARM",
                    telegram_message_id=tg_id,
                    workspace_id=workspace_id,
                )

        # Only charge daily budget when new cards are actually surfaced (idle/quiet heartbeats cost 0)
        if created_cards:
            self.store.consume_budget(code, units=len(created_cards), workspace_id=workspace_id)

        summary = (
            f"Checked · {len(created_cards)} new card(s)"
            if created_cards
            else "Checked · all quiet (within guardrails)"
        )
        # Respect user PAUSE or BUDGET_EXCEEDED
        latest_row = self.store.get_agent(code, workspace_id=workspace_id)
        if latest_row and latest_row["status"] in ("PAUSED", "BUDGET_EXCEEDED"):
            self.store.record_heartbeat(code, f"{latest_row['status'].title()} · {summary}", workspace_id=workspace_id)
        else:
            new_status = "NEEDS_APPROVAL" if created_cards else "ACTIVE"
            self.store.set_agent_status(code, new_status, summary, workspace_id=workspace_id)
            self.store.record_heartbeat(code, summary, workspace_id=workspace_id)
        await self.bus.broadcast("hud_update", self.get_hud_snapshot(workspace_id), workspace_id=workspace_id)
        return {"ok": True, "agent": code, "created": created_cards, "summary": summary}

    async def toggle_agent(
        self, codename: str, status: Optional[str] = None, workspace_id: str = "default"
    ) -> Optional[Dict[str, Any]]:
        ag = self.store.get_agent(codename, workspace_id=workspace_id)
        if not ag:
            return None
        target = status.upper() if status else ("ACTIVE" if ag["status"] in ("PAUSED", "BUDGET_EXCEEDED") else "PAUSED")
        updated = self.store.set_agent_status(codename, target, f"Set to {target}", workspace_id=workspace_id)
        self.store.add_message(
            codename, "CEO_G2_VOICE", f"{ag['display_name']} set to {target.lower()}", channel="G2_HUD", workspace_id=workspace_id
        )
        ws = self.store.get_workspace(workspace_id)
        await self.telegram.send_employee_message(
            codename, f"Status changed to <b>{target}</b>.", agent=updated, workspace=ws
        )
        await self.bus.broadcast("hud_update", self.get_hud_snapshot(workspace_id), workspace_id=workspace_id)
        return updated

    async def _finalize_approval(
        self, decision_id: int, workspace_id: str, via: str, note: str
    ) -> Optional[Dict[str, Any]]:
        dec = self.store.get_decision(decision_id, workspace_id=workspace_id)
        if not dec:
            return None
        ag = self.store.get_agent(dec["agent_codename"], workspace_id=workspace_id)
        exec_summary = note or "Approved"
        artifact_spec = None
        if ag:
            plugin = self._get_plugin(ag)
            exec_summary, artifact_spec = await asyncio.to_thread(
                plugin.execute_with_artifact, dec, note, ag
            )

        if artifact_spec:
            self.store.create_artifact(
                agent_codename=dec["agent_codename"],
                kind=artifact_spec.get("kind", "SAVED_BRIEF"),
                title=artifact_spec.get("title", dec["headline"]),
                content=artifact_spec.get("content", dec.get("full_detail", "")),
                source_url=artifact_spec.get("source_url", ""),
                decision_id=decision_id,
                metadata=artifact_spec.get("metadata") or {},
                status=artifact_spec.get("status", "READY"),
                workspace_id=workspace_id,
            )

        resolved = self.store.resolve_decision(decision_id, "APPROVED", via, exec_summary)
        remaining = [
            d for d in self.store.list_decisions(status="PENDING", workspace_id=workspace_id)
            if d["agent_codename"] == dec["agent_codename"]
        ]
        if not remaining and ag:
            self.store.set_agent_status(dec["agent_codename"], "ACTIVE", workspace_id=workspace_id)

        self.store.add_message(
            agent_codename=dec["agent_codename"],
            sender=f"CEO_{via}",
            content=f"APPROVED #{decision_id}: {exec_summary}",
            channel="TELEGRAM" if via == "TELEGRAM" else "G2_HUD",
            workspace_id=workspace_id,
        )
        ws = self.store.get_workspace(workspace_id)
        await self.telegram.update_decision_card(resolved, ag, workspace=ws)

        # If Relay / telegram_triage in SEND mode, actually reply in Telegram
        mode = ((ag or {}).get("action_mode") or dec.get("action_mode") or "SAVE").upper()
        if ag and ag.get("agent_type") == "telegram_triage" and mode == "SEND":
            payload = dec.get("proposed_payload") or {}
            reply_to = payload.get("reply_to_message_id")
            chat_override = payload.get("chat_id") or None
            reply_text = note.strip() or payload.get("draft_reply") or exec_summary
            await self.telegram.send_employee_message(
                ag["codename"], reply_text, reply_to_message_id=reply_to, agent=ag, workspace=ws, chat_id_override=chat_override
            )

        await self.bus.broadcast("hud_update", self.get_hud_snapshot(workspace_id), workspace_id=workspace_id)
        return resolved

    async def _delayed_execute(self, decision_id: int, workspace_id: str, via: str, note: str):
        try:
            await asyncio.sleep(self.undo_delay_sec)
            dec = self.store.get_decision(decision_id, workspace_id=workspace_id)
            if dec and dec["status"] == "PENDING_UNDO":
                await self._finalize_approval(decision_id, workspace_id, via, note)
        except asyncio.CancelledError:
            pass
        finally:
            self._undo_tasks.pop(decision_id, None)

    async def resolve_decision(
        self,
        decision_id: int,
        action: str,
        via: str = "G2_GLASSES",
        note: str = "",
        workspace_id: Optional[str] = None,
        immediate: bool = False,
    ) -> Optional[Dict[str, Any]]:
        dec = self.store.get_decision(decision_id, workspace_id=workspace_id)
        if not dec:
            return None
        ws_id = dec.get("workspace_id", "default")
        norm_action = action.upper()
        if norm_action not in ("APPROVED", "REJECTED"):
            return None

        ag = self.store.get_agent(dec["agent_codename"], workspace_id=ws_id)
        dec_mode = (dec.get("action_mode") or "").upper()
        ag_mode = ((ag or {}).get("action_mode") or "").upper()
        mode = dec_mode if dec_mode in ("SEND", "WEBHOOK") else (ag_mode or dec_mode or "SAVE")

        # 5-second Undo grace window for external side effects (SEND / WEBHOOK) when triggered from glasses/web
        if (
            norm_action == "APPROVED"
            and mode in ("SEND", "WEBHOOK")
            and not immediate
            and self.undo_delay_sec > 0
        ):
            undo_until = (datetime.now() + timedelta(seconds=self.undo_delay_sec)).isoformat()
            pending_doc = self.store.mark_decision_pending_undo(decision_id, via, undo_until, note)
            ws = self.store.get_workspace(ws_id)
            await self.telegram.update_decision_card(pending_doc, ag, workspace=ws)
            task = asyncio.create_task(self._delayed_execute(decision_id, ws_id, via, note))
            self._undo_tasks[decision_id] = task
            await self.bus.broadcast("hud_update", self.get_hud_snapshot(ws_id), workspace_id=ws_id)
            return pending_doc

        if norm_action == "APPROVED":
            return await self._finalize_approval(decision_id, ws_id, via, note)

        # REJECTED / Dismissed
        exec_summary = note or "Dismissed"
        resolved = self.store.resolve_decision(decision_id, "REJECTED", via, exec_summary)
        remaining = [
            d for d in self.store.list_decisions(status="PENDING", workspace_id=ws_id)
            if d["agent_codename"] == dec["agent_codename"]
        ]
        if not remaining and ag:
            self.store.set_agent_status(dec["agent_codename"], "ACTIVE", workspace_id=ws_id)
        self.store.add_message(
            agent_codename=dec["agent_codename"],
            sender=f"CEO_{via}",
            content=f"DISMISSED #{decision_id}: {exec_summary}",
            channel="TELEGRAM" if via == "TELEGRAM" else "G2_HUD",
            workspace_id=ws_id,
        )
        ws = self.store.get_workspace(ws_id)
        await self.telegram.update_decision_card(resolved, ag, workspace=ws)
        await self.bus.broadcast("hud_update", self.get_hud_snapshot(ws_id), workspace_id=ws_id)
        return resolved

    async def undo_decision(
        self, decision_id: Optional[int] = None, workspace_id: str = "default", via: str = "G2_GLASSES"
    ) -> Optional[Dict[str, Any]]:
        """Cancels a pending 5s external action OR brings back the most recently dismissed card."""
        if decision_id is None:
            latest = self.store.get_latest_undoable_decision(workspace_id=workspace_id)
            if not latest:
                return None
            decision_id = latest["id"]
        else:
            latest = self.store.get_decision(decision_id, workspace_id=workspace_id)
            if not latest:
                return None

        ws_id = latest.get("workspace_id", workspace_id)
        pending_task = self._undo_tasks.pop(decision_id, None)
        if pending_task:
            pending_task.cancel()

        reopened = self.store.reopen_decision(decision_id, note=f"Undone via {via}")
        ag = self.store.get_agent(latest["agent_codename"], workspace_id=ws_id)
        ws = self.store.get_workspace(ws_id)
        if ag:
            self.store.set_agent_status(ag["codename"], "NEEDS_APPROVAL", workspace_id=ws_id)
        self.store.add_message(
            latest["agent_codename"], f"CEO_{via}", f"Undid action on #{decision_id}", channel="G2_HUD", workspace_id=ws_id
        )
        await self.telegram.update_decision_card(reopened, ag, workspace=ws)
        await self.bus.broadcast("hud_update", self.get_hud_snapshot(ws_id), workspace_id=ws_id)
        return reopened

    async def delegate_decision(
        self,
        decision_id: int,
        target_agent: str,
        via: str = "G2_GLASSES",
        instruction: str = "",
        workspace_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Cross-agent handoff: e.g. Intel brief -> Scout or Radar."""
        dec = self.store.get_decision(decision_id, workspace_id=workspace_id)
        if not dec:
            return None
        ws_id = dec.get("workspace_id", "default")
        target = target_agent.lower()
        target_row = self.store.get_agent(target, workspace_id=ws_id)
        if not target_row:
            return None

        note = f"Handed off from {dec['agent_codename'].upper()} → {target_row['display_name']}"
        if instruction:
            note += f": {instruction}"
        resolved = self.store.resolve_decision(decision_id, "DELEGATED", via, note)
        ws = self.store.get_workspace(ws_id)
        await self.telegram.update_decision_card(
            resolved, self.store.get_agent(dec["agent_codename"], workspace_id=ws_id), workspace=ws
        )

        directive = instruction or f"Follow up on: {dec['headline']}"
        res = await self._dispatch_directive_to_agent(target, directive, via=via, workspace_id=ws_id)
        self.store.add_message(
            target, f"CEO_{via}", f"Handoff from {dec['agent_codename']}: {directive}", channel="SWARM", workspace_id=ws_id
        )
        await self.bus.broadcast("hud_update", self.get_hud_snapshot(ws_id), workspace_id=ws_id)
        return {"delegated": resolved, "target_result": res}

    async def _dispatch_directive_to_agent(
        self, codename: str, text: str, via: str, workspace_id: str = "default"
    ) -> Dict[str, Any]:
        ag = self.store.get_agent(codename, workspace_id=workspace_id)
        if not ag:
            return {"agent": codename, "reply": f"Couldn't find helper '{codename}'."}
        if ag["status"] == "PAUSED":
            return {"agent": codename, "reply": f"{ag['display_name']} is paused. Say 'Resume {ag['display_name']}' first."}
        if not self.store.consume_budget(codename, units=1, workspace_id=workspace_id):
            return {"agent": codename, "reply": f"{ag['display_name']} reached today's daily limit."}

        plugin = self._get_plugin(ag)
        run_cfg = dict(ag.get("config") or {})
        run_cfg["_manual"] = True
        run_cfg["_instructions"] = ag.get("instructions") or ""
        out = await asyncio.to_thread(plugin.handle_directive, text, run_cfg)
        reply = out.get("reply", f"{ag['display_name']} handled your request.")

        ws = self.store.get_workspace(workspace_id)
        delegate_target = self._pick_delegate_target(codename, workspace_id)
        for spec in out.get("decisions", []):
            mode = spec.get("action_mode") or ag.get("action_mode") or "SAVE"
            verb = spec.get("action_verb") or ACTION_MODE_VERBS.get(mode, "Approve")
            dec, created = self.store.create_decision(
                agent_codename=codename,
                headline=spec["headline"],
                hud_lines=spec.get("hud_lines", []),
                full_detail=spec.get("full_detail", ""),
                priority=spec.get("priority", "HIGH"),
                proposed_action_type=spec.get("proposed_action_type", "APPROVE_ACTION"),
                proposed_payload=spec.get("proposed_payload", {}),
                external_key=spec.get("external_key"),
                action_verb=verb,
                action_mode=mode,
                workspace_id=workspace_id,
            )
            if created:
                tg_id = await self.telegram.send_decision_card(
                    dec, self.store.get_agent(codename, workspace_id=workspace_id), workspace=ws, delegate_target=delegate_target
                )
                if tg_id:
                    self.store.set_decision_telegram_id(dec["id"], tg_id)

        self.store.add_message(
            codename,
            "AGENT",
            reply,
            channel="TELEGRAM" if self._is_telegram_live(ws) else "SWARM",
            workspace_id=workspace_id,
        )
        await self.telegram.send_employee_message(
            codename, f"🎙 <i>You ({via}):</i> {text}\n\n{reply}", agent=ag, workspace=ws
        )
        return {"agent": codename, "reply": reply}

    async def set_focus_mode(
        self, workspace_id: str, enabled: bool, snooze_minutes: int = 0
    ) -> Dict[str, Any]:
        snooze_until = ""
        if enabled and snooze_minutes > 0:
            snooze_until = (datetime.now() + timedelta(minutes=snooze_minutes)).isoformat()
        ws = self.store.update_workspace(workspace_id, focus_mode=enabled, snooze_until=snooze_until)
        label = (
            f"Focus Mode ON ({snooze_minutes}m)" if (enabled and snooze_minutes)
            else ("Focus Mode ON — team paused quietly" if enabled else "Focus Mode OFF — team back on duty")
        )
        self.store.add_message("system", "CEO_WEB", label, channel="SWARM", workspace_id=workspace_id)
        await self.bus.broadcast("hud_update", self.get_hud_snapshot(workspace_id), workspace_id=workspace_id)
        return ws

    async def apply_starter_pack(
        self,
        workspace_id: str,
        pack_id: str,
        topics: Optional[List[str]] = None,
        assets: Optional[List[str]] = None,
        countries: Optional[List[str]] = None,
        reset_existing: bool = False,
    ) -> Optional[List[Dict[str, Any]]]:
        pack = get_starter_pack(pack_id)
        if not pack:
            return None
        self.store.ensure_workspace(workspace_id)
        if reset_existing:
            self.store.clear_workspace_agents(workspace_id)
        created: List[Dict[str, Any]] = []
        for spec in pack["agents"]:
            cfg = dict(spec.get("config") or {})
            if topics and spec["agent_type"] == "news_watcher":
                cfg["topics"] = [t.strip() for t in topics if t.strip()]
            if assets and spec["agent_type"] == "market_guardrail":
                cfg["assets"] = [a.strip() for a in assets if a.strip()]
            if countries and spec["agent_type"] in ("treetino_scout", "opportunity_radar"):
                cfg["countries"] = [c.strip().upper() for c in countries if c.strip()]
            existing = self.store.get_agent(spec["codename"], workspace_id=workspace_id)
            if existing and not reset_existing:
                created.append(existing)
                continue
            ag = self.store.create_agent(
                codename=spec["codename"],
                display_name=spec["display_name"],
                role=spec["role"],
                track=spec.get("track", "Custom"),
                agent_type=spec["agent_type"],
                instructions=spec.get("instructions", ""),
                action_mode=spec.get("action_mode", "SAVE"),
                heartbeat_sec=spec.get("heartbeat_sec", 900),
                daily_action_limit=spec.get("daily_action_limit", 10),
                status=spec.get("status", "ACTIVE"),
                keywords=spec.get("keywords", []),
                config=cfg,
                workspace_id=workspace_id,
            )
            created.append(ag)
        self.store.update_workspace(workspace_id, onboarded=True)
        await self.bus.broadcast("hud_update", self.get_hud_snapshot(workspace_id), workspace_id=workspace_id)
        return created

    async def update_device_status(
        self,
        workspace_id: str,
        is_wearing: Optional[bool] = None,
        is_in_case: Optional[bool] = None,
        battery_level: Optional[int] = None,
    ) -> Dict[str, Any]:
        prev = self.store.get_workspace(workspace_id)
        wearing = prev["glasses_wearing"]
        if is_in_case is True:
            wearing = False
        elif is_wearing is not None:
            wearing = bool(is_wearing)

        updates: Dict[str, Any] = {"glasses_wearing": wearing}
        if battery_level is not None:
            updates["glasses_battery"] = int(battery_level)
        ws = self.store.update_workspace(workspace_id, **updates)

        # Returning from glasses-off to glasses-on -> surface calm catch-up note
        if not prev["glasses_wearing"] and wearing:
            pending = self.store.list_decisions(status="PENDING", workspace_id=workspace_id)
            if pending:
                self._catchup_notes[workspace_id] = (
                    f"{len(pending)} item{'s' if len(pending) != 1 else ''} waited while your glasses were off"
                )
        elif not wearing:
            self._catchup_notes[workspace_id] = ""

        await self.bus.broadcast("hud_update", self.get_hud_snapshot(workspace_id), workspace_id=workspace_id)
        return ws

    async def handle_ceo_command(
        self,
        text: str,
        via: str = "G2_GLASSES",
        decision_id: Optional[int] = None,
        workspace_id: str = "default",
    ) -> Dict[str, Any]:
        """Routes a voice/text command from Even G2, Phone HQ, or Telegram across the workspace's live helpers."""
        agents = self.store.list_agents(workspace_id=workspace_id)
        log_agent = agents[0]["codename"] if agents else "relay"
        self.store.add_message(
            log_agent, f"CEO_{via}", text, channel="G2_HUD" if via == "G2_GLASSES" else "TELEGRAM", workspace_id=workspace_id
        )

        # Direct approval while viewing a card
        if decision_id and text.lower().strip().startswith(("approve", "yes", "send", "save", "ok")):
            resolved = await self.resolve_decision(decision_id, "APPROVED", via=via, note=text, workspace_id=workspace_id)
            return {"transcript": text, "results": [{"action": "APPROVED", "decision": resolved}]}

        parsed = parse_ceo_command(text, agents=agents, allow_llm=True)
        results = []
        ws = self.store.get_workspace(workspace_id)
        for item in parsed:
            act = item["action"]
            ag = item.get("agent") or ""
            if act == "FOCUS_ON":
                mins = int(item.get("snooze_minutes") or 0)
                await self.set_focus_mode(workspace_id, True, snooze_minutes=mins)
                msg = f"Focus Mode ON{f' for {mins} min' if mins else ''} — team paused quietly."
                results.append({"action": act, "agent": "system", "reply": msg})
            elif act == "FOCUS_OFF":
                await self.set_focus_mode(workspace_id, False)
                results.append({"action": act, "agent": "system", "reply": "Focus Mode OFF — team back on duty."})
            elif act == "UNDO_LAST":
                reopened = await self.undo_decision(workspace_id=workspace_id, via=via)
                msg = f"Undid action — restored '{reopened['headline']}'." if reopened else "Nothing recent to undo."
                results.append({"action": act, "agent": "system", "reply": msg})
            elif act == "HIRE_AGENT":
                proposals = propose_agents_from_goal(item["text"])
                hired_names: List[str] = []
                for p in proposals[:2]:
                    created = self.store.create_agent(
                        display_name=p["display_name"],
                        role=p["role"],
                        agent_type=p["agent_type"],
                        instructions=p.get("instructions") or item["text"],
                        action_mode=p.get("action_mode") or "SAVE",
                        heartbeat_sec=int(p.get("heartbeat_sec") or 900),
                        daily_action_limit=int(p.get("daily_action_limit") or 10),
                        keywords=p.get("keywords") or [],
                        config=p.get("config") or {},
                        workspace_id=workspace_id,
                    )
                    hired_names.append(created["display_name"])
                    await self.trigger_heartbeat(created["codename"], workspace_id=workspace_id, manual=True)
                self.store.update_workspace(workspace_id, onboarded=True)
                msg = f"Hired {', '.join(hired_names)} via {via} — live on your G2 lens." if hired_names else "Tell me what you want watched (e.g. Watch Bitcoin 5% or Watch my X @handle)."
                results.append({"action": act, "agent": "system", "reply": msg})
            elif act == "BRIEF_ALL":
                snap = self.get_hud_snapshot(workspace_id)
                msg = f"Team status: {snap['header']}"
                await self.telegram.send_employee_message(log_agent, msg, workspace=ws)
                results.append({"action": act, "agent": log_agent, "reply": msg})
            elif act == "PAUSE_AGENT":
                u = await self.toggle_agent(ag, "PAUSED", workspace_id=workspace_id)
                results.append({"action": act, "agent": ag, "reply": f"{u['display_name']} paused." if u else "Helper not found."})
            elif act == "RESUME_AGENT":
                u = await self.toggle_agent(ag, "ACTIVE", workspace_id=workspace_id)
                results.append({"action": act, "agent": ag, "reply": f"{u['display_name']} resumed." if u else "Helper not found."})
            elif act in ("APPROVE_TOP", "REJECT_TOP"):
                pending = self.store.list_decisions(status="PENDING", limit=1, workspace_id=workspace_id)
                if pending:
                    target_status = "APPROVED" if act == "APPROVE_TOP" else "REJECTED"
                    r = await self.resolve_decision(
                        pending[0]["id"], target_status, via=via, note=item["text"], workspace_id=workspace_id
                    )
                    results.append({"action": target_status, "agent": pending[0]["agent_codename"], "reply": (r or {}).get("resolution_note", target_status)})
                else:
                    results.append({"action": act, "agent": log_agent, "reply": "Nothing waiting in your queue."})
            else:
                res = await self._dispatch_directive_to_agent(ag, item["text"], via=via, workspace_id=workspace_id)
                results.append(res)

        await self.bus.broadcast("hud_update", self.get_hud_snapshot(workspace_id), workspace_id=workspace_id)
        return {"transcript": text, "results": results}

    # ---------- Telegram Event Handlers ----------

    def _workspace_for_chat(self, chat_id: str) -> str:
        if chat_id:
            ws = self.store.get_workspace_by_chat_id(chat_id)
            if ws:
                return ws["workspace_id"]
        return "default"

    async def _on_telegram_callback(self, data: str, callback_id: str, chat_id: str = "") -> str:
        ws_id = self._workspace_for_chat(chat_id)
        parts = data.split(":")
        if len(parts) == 3 and parts[0] == "dec":
            did = int(parts[1])
            act = parts[2]
            res = await self.resolve_decision(did, act, via="TELEGRAM", workspace_id=ws_id)
            return f"Done (#{did} {act.lower()})" if res else "Card not found"
        if len(parts) == 3 and parts[0] == "del":
            did = int(parts[1])
            target = parts[2]
            await self.delegate_decision(did, target, via="TELEGRAM", workspace_id=ws_id)
            return f"Handed off to {target}"
        if len(parts) == 2 and parts[0] == "pause":
            await self.toggle_agent(parts[1], "PAUSED", workspace_id=ws_id)
            return f"Paused {parts[1]}"
        if len(parts) == 2 and parts[0] == "undo":
            res = await self.undo_decision(int(parts[1]), workspace_id=ws_id, via="TELEGRAM")
            return "Undone — restored to queue" if res else "Already completed"
        return "Done"

    async def _on_telegram_voice(self, sender: str, ogg_bytes: bytes, tg_message_id: int, chat_id: str):
        ws_id = self._workspace_for_chat(chat_id)
        ws = self.store.get_workspace(ws_id)
        try:
            transcript = await asyncio.to_thread(transcribe_audio_bytes, ogg_bytes, "audio/ogg")
        except Exception as e:
            await self.telegram.send_employee_message(
                "relay", f"Couldn't transcribe voice note: {e}", reply_to_message_id=tg_message_id, workspace=ws, chat_id_override=chat_id
            )
            return
        res = await self.handle_ceo_command(transcript, via="TELEGRAM", workspace_id=ws_id)
        summary = " · ".join(r.get("reply", "") for r in res.get("results", []) if r.get("reply"))
        if summary:
            await self.telegram.send_employee_message(
                "relay", f"🎙 <i>“{transcript}”</i>\n{summary}", reply_to_message_id=tg_message_id, workspace=ws, chat_id_override=chat_id
            )

    async def _on_telegram_message(
        self, sender: str, text: str, tg_message_id: int, chat_id: str = "", forwarded_from: str = ""
    ):
        # 1. Handle 2-tap deep-link pairing: `/start pair_<CODE>`
        m = re.match(r"^/start\s+pair_([A-Za-z0-9]+)", (text or "").strip(), flags=re.IGNORECASE)
        if m and chat_id:
            code = m.group(1).upper()
            target_ws = self.store.get_workspace_by_pairing_code(code)
            if target_ws:
                updated = self.store.update_workspace(target_ws["workspace_id"], telegram_chat_id=chat_id)
                await self.telegram.send_employee_message(
                    "relay",
                    "<b>Connected to Heads-Up CEO.</b>\n\n"
                    "• Send any text or voice note here to instruct your team.\n"
                    "• Forward any VIP message here (or add this bot to a group) to get 1-tap reply drafts on your Even G2 glasses.",
                    workspace=updated,
                    chat_id_override=chat_id,
                )
                await self.bus.broadcast(
                    "hud_update", self.get_hud_snapshot(target_ws["workspace_id"]), workspace_id=target_ws["workspace_id"]
                )
                return
            await self.telegram.send_employee_message(
                "relay", "Pairing code not recognized — open Settings in Heads-Up CEO to grab a fresh link.", chat_id_override=chat_id
            )
            return

        ws_id = self._workspace_for_chat(chat_id)
        agents = self.store.list_agents(workspace_id=ws_id)
        agent_names = tuple(
            n for a in agents for n in (a["codename"].lower(), a["display_name"].lower()) if n
        )

        # 2. Commands (unless explicitly forwarded from someone else!)
        low = (text or "").strip().lower()
        is_cmd = (
            not forwarded_from
            and (
                low.startswith("/")
                or any(low.startswith(p) for p in ("pause", "resume", "mute", "unmute", "approve", "dismiss", "undo", "focus", "snooze", "status", "brief") + agent_names)
            )
        )
        if is_cmd:
            await self.handle_ceo_command(text, via="TELEGRAM", workspace_id=ws_id)
            return

        # 3. Forwarded message or group/chat message -> Relay triage card on G2 glasses!
        relay_row = next((a for a in agents if a.get("agent_type") == "telegram_triage"), None)
        relay_code = relay_row["codename"] if relay_row else "relay"
        relay_mode = relay_row["action_mode"] if relay_row else "SEND"
        relay_plugin: RelayAgent = self.plugins["relay"]  # type: ignore
        spec = relay_plugin.create_incoming_telegram_card(
            sender, text, tg_message_id, action_mode=relay_mode, forwarded_from=forwarded_from, chat_id=chat_id
        )
        dec, created = self.store.create_decision(
            agent_codename=relay_code,
            headline=spec["headline"],
            hud_lines=spec["hud_lines"],
            full_detail=spec["full_detail"],
            priority=spec["priority"],
            proposed_action_type=spec["proposed_action_type"],
            proposed_payload=spec["proposed_payload"],
            external_key=spec["external_key"],
            action_verb=spec.get("action_verb", "Send"),
            action_mode=spec.get("action_mode", relay_mode),
            workspace_id=ws_id,
        )
        if created:
            self.store.add_message(
                relay_code,
                "CEO_TELEGRAM",
                f"{forwarded_from or sender}: {text}",
                channel="TELEGRAM",
                telegram_message_id=tg_message_id,
                workspace_id=ws_id,
            )
            await self.bus.broadcast("hud_update", self.get_hud_snapshot(ws_id), workspace_id=ws_id)
