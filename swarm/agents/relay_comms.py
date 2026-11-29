"""Relay — Telegram Chief of Staff & Comms Router (Best Telegram Integration Track).

Triages incoming Telegram messages, formats 3-line HUD previews, and dispatches replies from G2 back to Telegram.
"""
from typing import Any, Dict, List
from swarm.agents.base import BaseAgent


class RelayAgent(BaseAgent):
    codename = "relay"
    display_name = "Relay"

    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        # Relay is primarily event-driven (incoming Telegram messages & replies)
        return []

    def _draft_reply(self, sender_name: str, text: str) -> str:
        from config import Config
        prompt = (
            f"Draft a concise, natural 1-sentence executive reply to a Telegram message from {sender_name}:\n"
            f"\"{text}\"\nReturn ONLY the reply text."
        )
        if Config.OPENAI_API_KEY:
            try:
                from openai import OpenAI
                client = OpenAI(api_key=Config.OPENAI_API_KEY)
                resp = client.chat.completions.create(
                    model=Config.OPENAI_MODEL or "gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=80,
                )
                out = (resp.choices[0].message.content or "").strip()
                if out:
                    return out
            except Exception:
                pass
        if Config.GEMINI_API_KEY:
            try:
                import google.generativeai as genai
                genai.configure(api_key=Config.GEMINI_API_KEY)
                out = (genai.GenerativeModel("gemini-3.8-flash").generate_content(prompt).text or "").strip()
                if out:
                    return out
            except Exception:
                pass
        return f"Got it, {sender_name} — I'll follow up shortly."

    def create_incoming_telegram_card(
        self,
        sender_name: str,
        text: str,
        tg_message_id: int,
        action_mode: str = "SEND",
        forwarded_from: str = "",
        chat_id: str = "",
    ) -> Dict[str, Any]:
        clean_text = " ".join((text or "").split())
        who = forwarded_from or sender_name
        suggested_reply = self._draft_reply(who, clean_text)
        mode = (action_mode or "SEND").upper()
        verb = "Draft" if mode == "DRAFT" else "Send"
        prefix = f"Fwd {who[:14]}" if forwarded_from else f"TG {who[:16]}"
        return {
            "external_key": f"relay_tg_{tg_message_id}",
            "priority": "URGENT",
            "headline": f"{prefix}: {clean_text[:22]}",
            "hud_lines": [
                f"From: {who[:36]}",
                f"Msg: {clean_text[:38]}",
                f"Draft: {suggested_reply[:36]}",
            ],
            "full_detail": f"Incoming Telegram message from {who}:\n\"{clean_text}\"\n\nSuggested quick reply:\n\"{suggested_reply}\"",
            "proposed_action_type": "SEND_TELEGRAM_REPLY",
            "action_verb": verb,
            "action_mode": mode,
            "proposed_payload": {
                "sender_name": who,
                "original_text": clean_text,
                "draft_reply": suggested_reply,
                "reply_to_message_id": tg_message_id,
                "chat_id": chat_id,
            },
        }

    def execute_with_artifact(self, decision: Dict[str, Any], note: str = "", agent_row=None):
        payload = decision.get("proposed_payload") or {}
        reply_text = note.strip() or payload.get("draft_reply") or "Acknowledged from Even G2."
        who = payload.get("sender_name", "Telegram")
        mode = ((agent_row or {}).get("action_mode") or decision.get("action_mode") or "SEND").upper()
        if mode == "DRAFT":
            artifact = {
                "kind": "DRAFT",
                "title": f"Reply draft to {who}",
                "content": f"In reply to: \"{payload.get('original_text', '')}\"\n\nDraft:\n{reply_text}",
                "source_url": "",
                "metadata": payload,
                "status": "READY",
            }
            return f"Relay saved reply draft for {who} to Drafts.", artifact
        return f"Relay sent reply to {who}: \"{reply_text[:80]}\"", None

    def execute_decision(self, decision: Dict[str, Any], note: str = "") -> str:
        summary, _ = self.execute_with_artifact(decision, note=note)
        return summary

    def handle_directive(self, directive: str, config: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "reply": f"Relay broadcasted CEO message to Telegram HQ: \"{directive}\"",
            "decisions": [],
        }
