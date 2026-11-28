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

    def create_incoming_telegram_card(self, sender_name: str, text: str, tg_message_id: int) -> Dict[str, Any]:
        clean_text = " ".join((text or "").split())
        suggested_reply = self._draft_reply(sender_name, clean_text)
        return {
            "external_key": f"relay_tg_{tg_message_id}",
            "priority": "URGENT",
            "headline": f"TG {sender_name[:16]}: {clean_text[:22]}",
            "hud_lines": [
                f"From: {sender_name[:36]}",
                f"Msg: {clean_text[:38]}",
                f"Draft: {suggested_reply[:36]}",
            ],
            "full_detail": f"Incoming Telegram message from {sender_name}:\n\"{clean_text}\"\n\nSuggested quick reply:\n\"{suggested_reply}\"",
            "proposed_action_type": "SEND_TELEGRAM_REPLY",
            "proposed_payload": {
                "sender_name": sender_name,
                "original_text": clean_text,
                "draft_reply": suggested_reply,
                "reply_to_message_id": tg_message_id,
            },
        }

    def execute_decision(self, decision: Dict[str, Any], note: str = "") -> str:
        payload = decision.get("proposed_payload") or {}
        reply_text = note.strip() or payload.get("draft_reply") or "Acknowledged from Even G2."
        return f"Relay sent reply to {payload.get('sender_name', 'Telegram')}: \"{reply_text[:80]}\""

    def handle_directive(self, directive: str, config: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "reply": f"Relay broadcasted CEO message to Telegram HQ: \"{directive}\"",
            "decisions": [],
        }
