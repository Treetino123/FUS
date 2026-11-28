"""Paperclip-Style Swarm Runtime: Heartbeats, Budgets, Cross-Agent Handoffs & Realtime EventBus."""
import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Set
from fastapi import WebSocket

from swarm.store import SwarmStore
from swarm.agents import (
    BaseAgent,
    ScoutAgent,
    PulseAgent,
    TickerAgent,
    WireAgent,
    RelayAgent,
)
from swarm.telegram_bridge import TelegramSwarmBridge
from swarm.router import parse_ceo_command

logger = logging.getLogger("swarm.runtime")


class EventBus:
    """Broadcasts live state changes to all connected Even G2 HUDs and Web HQ clients."""

    def __init__(self):
        self._clients: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._clients.add(ws)

    def disconnect(self, ws: WebSocket):
        self._clients.discard(ws)

    async def broadcast(self, event_type: str, payload: Dict[str, Any]):
        dead = []
        message = {"type": event_type, "payload": payload, "ts": datetime.now().isoformat()}
        for ws in list(self._clients):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._clients.discard(ws)


class SwarmRuntime:
    def __init__(self, store: Optional[SwarmStore] = None, telegram: Optional[TelegramSwarmBridge] = None):
        self.store = store or SwarmStore()
        self.telegram = telegram or TelegramSwarmBridge()
        self.bus = EventBus()
        self.plugins: Dict[str, BaseAgent] = {
            "scout": ScoutAgent(),
            "relay": RelayAgent(),
            "pulse": PulseAgent(),
            "ticker": TickerAgent(),
            "wire": WireAgent(),
        }
        self._bg_tasks: List[asyncio.Task] = []

    def get_hud_snapshot(self) -> Dict[str, Any]:
        agents = self.store.list_agents()
        pending = self.store.list_decisions(status="PENDING", limit=15)
        recent = self.store.list_decisions(limit=25)
        messages = self.store.list_messages(limit=25)
        active_count = sum(1 for a in agents if a["status"] in ("ACTIVE", "WORKING", "NEEDS_APPROVAL"))
        return {
            "header": f"{active_count}/{len(agents)} on duty · {len(pending)} waiting · Telegram {'on' if self.telegram.configured else 'offline'}",
            "telegram_live": self.telegram.configured,
            "agents": agents,
            "pending_decisions": pending,
            "all_decisions": recent,
            "messages": messages,
        }

    async def start_background_loops(self):
        self._bg_tasks.append(asyncio.create_task(self._heartbeat_loop()))
        self._bg_tasks.append(
            asyncio.create_task(
                self.telegram.poll_loop(
                    on_callback=self._on_telegram_callback,
                    on_text_message=self._on_telegram_message,
                )
            )
        )

    async def stop_background_loops(self):
        self.telegram.stop()
        for t in self._bg_tasks:
            t.cancel()
        self._bg_tasks.clear()

    async def _heartbeat_loop(self):
        last_run: Dict[str, float] = {}
        while True:
            try:
                now_ts = asyncio.get_event_loop().time()
                for ag in self.store.list_agents():
                    code = ag["codename"]
                    if ag["status"] != "ACTIVE":
                        continue
                    interval = max(30, int(ag.get("heartbeat_sec", 300)))
                    if now_ts - last_run.get(code, 0.0) >= interval:
                        last_run[code] = now_ts
                        await self.trigger_heartbeat(code)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning("Heartbeat loop error: %s", e)
            await asyncio.sleep(15)

    async def trigger_heartbeat(self, codename: str) -> Dict[str, Any]:
        code = codename.lower()
        agent_row = self.store.get_agent(code)
        plugin = self.plugins.get(code)
        if not agent_row or not plugin:
            return {"ok": False, "error": f"Unknown agent '{codename}'"}
        if agent_row["status"] == "PAUSED":
            return {"ok": False, "error": f"Agent '{codename}' is PAUSED"}
        if not self.store.consume_budget(code, units=1):
            await self.bus.broadcast("hud_update", self.get_hud_snapshot())
            return {"ok": False, "error": f"Agent '{codename}' exceeded daily action budget"}

        self.store.set_agent_status(code, "WORKING")
        try:
            cards = await asyncio.to_thread(plugin.heartbeat, agent_row.get("config", {}))
        except Exception as e:
            logger.warning("Heartbeat failed for %s: %s", code, e)
            self.store.set_agent_status(code, "ACTIVE", f"Error: {e}")
            return {"ok": False, "error": str(e)}

        created_cards = []
        for spec in cards:
            dec, created = self.store.create_decision(
                agent_codename=code,
                headline=spec["headline"],
                hud_lines=spec.get("hud_lines", []),
                full_detail=spec.get("full_detail", ""),
                priority=spec.get("priority", "NORMAL"),
                proposed_action_type=spec.get("proposed_action_type", "APPROVE_ACTION"),
                proposed_payload=spec.get("proposed_payload", {}),
                external_key=spec.get("external_key"),
            )
            if created:
                created_cards.append(dec)
                refreshed_agent = self.store.get_agent(code)
                tg_id = await self.telegram.send_decision_card(dec, refreshed_agent)
                if tg_id:
                    self.store.set_decision_telegram_id(dec["id"], tg_id)
                    dec["telegram_message_id"] = tg_id
                self.store.add_message(
                    agent_codename=code,
                    sender="AGENT",
                    content=f"New Decision #{dec['id']}: {dec['headline']}",
                    channel="TELEGRAM" if tg_id else "SWARM",
                    telegram_message_id=tg_id,
                )

        summary = f"Heartbeat OK · {len(created_cards)} new card(s)"
        new_status = "NEEDS_APPROVAL" if created_cards else "ACTIVE"
        self.store.set_agent_status(code, new_status, summary)
        self.store.record_heartbeat(code, summary)
        await self.bus.broadcast("hud_update", self.get_hud_snapshot())
        return {"ok": True, "agent": code, "created": created_cards}

    async def toggle_agent(self, codename: str, status: Optional[str] = None) -> Optional[Dict[str, Any]]:
        ag = self.store.get_agent(codename)
        if not ag:
            return None
        target = status.upper() if status else ("ACTIVE" if ag["status"] in ("PAUSED", "BUDGET_EXCEEDED") else "PAUSED")
        updated = self.store.set_agent_status(codename, target, f"Set to {target} by CEO")
        self.store.add_message(codename, "CEO_G2_VOICE", f"Agent {codename} set to {target}", channel="G2_HUD")
        await self.telegram.send_employee_message(codename, f"Status changed to <b>{target}</b>.")
        await self.bus.broadcast("hud_update", self.get_hud_snapshot())
        return updated

    async def resolve_decision(
        self, decision_id: int, action: str, via: str = "G2_GLASSES", note: str = ""
    ) -> Optional[Dict[str, Any]]:
        dec = self.store.get_decision(decision_id)
        if not dec:
            return None

        norm_action = action.upper()
        if norm_action not in ("APPROVED", "REJECTED"):
            return None

        exec_summary = note
        if norm_action == "APPROVED":
            plugin = self.plugins.get(dec["agent_codename"])
            if plugin:
                exec_summary = await asyncio.to_thread(plugin.execute_decision, dec, note)
        else:
            exec_summary = note or "Dismissed by CEO"

        resolved = self.store.resolve_decision(decision_id, norm_action, via, exec_summary)
        # Reset agent status back to ACTIVE if no pending decisions remain
        remaining = [d for d in self.store.list_decisions(status="PENDING") if d["agent_codename"] == dec["agent_codename"]]
        if not remaining:
            self.store.set_agent_status(dec["agent_codename"], "ACTIVE")

        self.store.add_message(
            agent_codename=dec["agent_codename"],
            sender=f"CEO_{via}",
            content=f"{norm_action} #{decision_id}: {exec_summary}",
            channel="TELEGRAM" if via == "TELEGRAM" else "G2_HUD",
        )
        ag = self.store.get_agent(dec["agent_codename"])
        await self.telegram.update_decision_card(resolved, ag)
        if norm_action == "APPROVED" and dec["agent_codename"] == "relay":
            reply_to = (dec.get("proposed_payload") or {}).get("reply_to_message_id")
            await self.telegram.send_employee_message("relay", exec_summary, reply_to_message_id=reply_to)
        await self.bus.broadcast("hud_update", self.get_hud_snapshot())
        return resolved

    async def delegate_decision(
        self, decision_id: int, target_agent: str, via: str = "G2_GLASSES", instruction: str = ""
    ) -> Optional[Dict[str, Any]]:
        """Paperclip cross-agent handoff: e.g. Wire news brief -> Scout EU tender scan."""
        dec = self.store.get_decision(decision_id)
        target = target_agent.lower()
        if not dec or target not in self.plugins:
            return None

        note = f"Delegated from {dec['agent_codename'].upper()} → {target.upper()}"
        if instruction:
            note += f": {instruction}"
        resolved = self.store.resolve_decision(decision_id, "DELEGATED", via, note)
        await self.telegram.update_decision_card(resolved, self.store.get_agent(dec["agent_codename"]))

        directive = instruction or f"Follow up on: {dec['headline']}"
        res = await self._dispatch_directive_to_agent(target, directive, via=via)
        self.store.add_message(target, f"CEO_{via}", f"Handoff from {dec['agent_codename']}: {directive}", channel="SWARM")
        await self.bus.broadcast("hud_update", self.get_hud_snapshot())
        return {"delegated": resolved, "target_result": res}

    async def _dispatch_directive_to_agent(self, codename: str, text: str, via: str) -> Dict[str, Any]:
        plugin = self.plugins.get(codename)
        ag = self.store.get_agent(codename)
        if not plugin or not ag:
            return {"agent": codename, "reply": f"Unknown agent {codename}"}
        if not self.store.consume_budget(codename, units=1):
            return {"agent": codename, "reply": f"{codename} hit daily action budget limit."}

        out = await asyncio.to_thread(plugin.handle_directive, text, ag.get("config", {}))
        reply = out.get("reply", f"{codename} processed command.")
        for spec in out.get("decisions", []):
            dec, created = self.store.create_decision(
                agent_codename=codename,
                headline=spec["headline"],
                hud_lines=spec.get("hud_lines", []),
                full_detail=spec.get("full_detail", ""),
                priority=spec.get("priority", "HIGH"),
                proposed_action_type=spec.get("proposed_action_type", "APPROVE_ACTION"),
                proposed_payload=spec.get("proposed_payload", {}),
                external_key=spec.get("external_key"),
            )
            if created:
                tg_id = await self.telegram.send_decision_card(dec, self.store.get_agent(codename))
                if tg_id:
                    self.store.set_decision_telegram_id(dec["id"], tg_id)

        self.store.add_message(codename, "AGENT", reply, channel="TELEGRAM" if self.telegram.configured else "SWARM")
        await self.telegram.send_employee_message(codename, f"🎙 <i>CEO ({via}):</i> {text}\n\n{reply}")
        return {"agent": codename, "reply": reply}

    async def handle_ceo_command(
        self, text: str, via: str = "G2_GLASSES", decision_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Routes a CEO voice/text command from G2 glasses or Telegram to one or more employees."""
        self.store.add_message("relay", f"CEO_{via}", text, channel="G2_HUD" if via == "G2_GLASSES" else "TELEGRAM")

        # If CEO spoke while viewing a specific decision card and gave a reply/approval
        if decision_id and text.lower().startswith(("approve", "yes", "send", "ok")):
            resolved = await self.resolve_decision(decision_id, "APPROVED", via=via, note=text)
            return {"transcript": text, "results": [{"action": "APPROVED", "decision": resolved}]}

        parsed = parse_ceo_command(text)
        results = []
        for item in parsed:
            act = item["action"]
            ag = item["agent"]
            if act == "BRIEF_ALL":
                snap = self.get_hud_snapshot()
                msg = f"Swarm Brief: {snap['header']}"
                await self.telegram.send_employee_message("relay", msg)
                results.append({"action": act, "agent": "relay", "reply": msg})
            elif act == "PAUSE_AGENT":
                u = await self.toggle_agent(ag, "PAUSED")
                results.append({"action": act, "agent": ag, "reply": f"{ag} paused." if u else "Not found"})
            elif act == "RESUME_AGENT":
                u = await self.toggle_agent(ag, "ACTIVE")
                results.append({"action": act, "agent": ag, "reply": f"{ag} resumed." if u else "Not found"})
            elif act in ("APPROVE_TOP", "REJECT_TOP"):
                pending = self.store.list_decisions(status="PENDING", limit=1)
                if pending:
                    target_status = "APPROVED" if act == "APPROVE_TOP" else "REJECTED"
                    r = await self.resolve_decision(pending[0]["id"], target_status, via=via, note=item["text"])
                    results.append({"action": target_status, "agent": pending[0]["agent_codename"], "reply": r["resolution_note"]})
                else:
                    results.append({"action": act, "agent": "relay", "reply": "No pending decisions in queue."})
            else:
                res = await self._dispatch_directive_to_agent(ag, item["text"], via=via)
                results.append(res)

        await self.bus.broadcast("hud_update", self.get_hud_snapshot())
        return {"transcript": text, "results": results}

    async def _on_telegram_callback(self, data: str, callback_id: str) -> str:
        parts = data.split(":")
        if len(parts) == 3 and parts[0] == "dec":
            did = int(parts[1])
            act = parts[2]
            res = await self.resolve_decision(did, act, via="TELEGRAM")
            return f"Decision #{did} {act}" if res else "Decision not found"
        if len(parts) == 3 and parts[0] == "del":
            did = int(parts[1])
            target = parts[2]
            await self.delegate_decision(did, target, via="TELEGRAM")
            return f"Delegated #{did} to {target}"
        if len(parts) == 2 and parts[0] == "pause":
            await self.toggle_agent(parts[1], "PAUSED")
            return f"Paused {parts[1]}"
        return "Done"

    async def _on_telegram_message(self, sender: str, text: str, tg_message_id: int):
        # Slash commands or directives go straight to CEO router; other messages become Relay cards on G2
        if text.startswith("/") or any(text.lower().startswith(p) for p in ("scout", "pulse", "ticker", "wire", "pause", "resume", "approve")):
            await self.handle_ceo_command(text, via="TELEGRAM")
            return
        relay: RelayAgent = self.plugins["relay"]  # type: ignore
        spec = relay.create_incoming_telegram_card(sender, text, tg_message_id)
        dec, created = self.store.create_decision(
            agent_codename="relay",
            headline=spec["headline"],
            hud_lines=spec["hud_lines"],
            full_detail=spec["full_detail"],
            priority=spec["priority"],
            proposed_action_type=spec["proposed_action_type"],
            proposed_payload=spec["proposed_payload"],
            external_key=spec["external_key"],
        )
        if created:
            self.store.add_message("relay", "CEO_TELEGRAM", f"{sender}: {text}", channel="TELEGRAM", telegram_message_id=tg_message_id)
            await self.bus.broadcast("hud_update", self.get_hud_snapshot())
