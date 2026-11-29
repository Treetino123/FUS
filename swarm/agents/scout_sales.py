"""Scout — EU Tenders & B2B Sales Closer (AI Assistants & Work Track).

Reuses the live TED API v3 scanner, Treetino kW configurator, and bilingual offer generator.
"""
import logging
from typing import Any, Dict, List
from swarm.agents.base import BaseAgent
from tender_scanner import TenderScanner
from treetino_configurator import configure_treetino_solution, extract_requested_kw
from offer_generator import generate_treetino_bilingual_offer

logger = logging.getLogger("swarm.scout")


class ScoutAgent(BaseAgent):
    codename = "scout"
    display_name = "Scout"

    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        limit = int(config.get("limit", 4))
        tenders = TenderScanner().scan_eu_tenders(limit=limit)
        cards: List[Dict[str, Any]] = []
        for t in tenders[:limit]:
            country = t.get("country", "EU")
            sector = t.get("sector", "FVE")
            authority = (t.get("contracting_authority") or "EU Buyer")[:34]
            title = (t.get("title_cs") or t.get("title") or "EU Energy Tender")
            kw = extract_requested_kw(title, t.get("description") or "")
            cfg = configure_treetino_solution(kw or 50.0, country)
            headline = f"{country}/{sector}: {authority}"[:44]
            hud_lines = [
                f"Buyer: {authority[:36]}",
                f"Bid: {title[:38]}",
                f"Rec: {cfg['combo_short_cs'][:38]}",
            ]
            cards.append({
                "external_key": f"scout_{t.get('portal_lead_id')}",
                "priority": "URGENT" if country in ("CZ", "DE", "AT") else "HIGH",
                "headline": headline,
                "hud_lines": hud_lines,
                "full_detail": (
                    f"{title}\n"
                    f"Authority: {authority} ({country})\n"
                    f"Recommended: {cfg['summary_cs']}\n"
                    f"TED URL: {t.get('detail_url', '')}"
                ),
                "proposed_action_type": "DRAFT_TENDER_BID",
                "action_verb": "Draft",
                "action_mode": "DRAFT",
                "proposed_payload": {
                    "lead_id": t.get("id"),
                    "portal_lead_id": t.get("portal_lead_id"),
                    "country": country,
                    "sector": sector,
                    "title": title,
                    "authority": authority,
                    "requested_kw": kw or 50.0,
                    "detail_url": t.get("detail_url", ""),
                },
            })
        return cards

    def execute_with_artifact(self, decision: Dict[str, Any], note: str = "", agent_row=None):
        from datetime import datetime
        from config import Config
        from database import get_db_connection, mark_offer_sent, schedule_offer
        from mailer import Mailer

        payload = decision.get("proposed_payload") or {}
        offer = generate_treetino_bilingual_offer(
            client_name=payload.get("authority", "Procurement Team"),
            location=payload.get("country", "EU"),
            title=payload.get("title", decision.get("headline", "")),
            description=decision.get("full_detail", "") + (f"\nCEO Note: {note}" if note else ""),
            country=payload.get("country", "CZ"),
            sector=payload.get("sector", "FVE"),
            requested_kw=float(payload.get("requested_kw") or 50.0),
        )

        lead_id = payload.get("lead_id")
        sent_status = "saved to Drafts"
        if lead_id:
            schedule_offer(
                lead_id,
                offer["subject"],
                offer["body_text"],
                offer["body_html"],
                datetime.now(),
                subject_cs=offer["subject_cs"],
                body_cs=offer["body_cs"],
            )
            conn = get_db_connection()
            row = conn.execute("SELECT client_email FROM leads WHERE id = ?", (lead_id,)).fetchone()
            conn.close()
            if row and row["client_email"] and not Config.DRY_RUN:
                if Mailer().send_offer(row["client_email"], offer["subject"], offer["body_text"], offer["body_html"], lead_id):
                    mark_offer_sent(lead_id)
                    sent_status = f"sent to {row['client_email']}"
            elif Config.DRY_RUN:
                sent_status = "saved to Drafts (Safe Mode)"

        artifact = {
            "kind": "DRAFT",
            "title": offer["subject"][:140],
            "content": f"Subject: {offer['subject']}\n\n{offer['body_text']}\n\n--- Czech Summary ---\n{offer.get('body_cs', '')}",
            "source_url": payload.get("detail_url", ""),
            "metadata": {"country": payload.get("country", "EU"), "authority": payload.get("authority", "")},
            "status": "SENT" if sent_status.startswith("sent to ") else "READY",
        }
        summary = f"Scout drafted {payload.get('country', 'EU')} bid: \"{offer['subject'][:64]}\" ({sent_status})."
        return summary, artifact

    def execute_decision(self, decision: Dict[str, Any], note: str = "") -> str:
        summary, _ = self.execute_with_artifact(decision, note=note)
        return summary

    def handle_directive(self, directive: str, config: Dict[str, Any]) -> Dict[str, Any]:
        cards = self.heartbeat({"limit": 3})
        d_lower = directive.lower()
        # Filter if CEO asked for a specific country (e.g. German/DE or Czech/CZ)
        for code, kws in [("DE", ("german", "de ", "německ")), ("CZ", ("czech", "cz ", "česk")), ("NL", ("dutch", "nl ", "amsterdam"))]:
            if any(k in d_lower for k in kws):
                filtered = [c for c in cards if c["proposed_payload"].get("country") == code]
                if filtered:
                    cards = filtered
                break
        if cards:
            return {
                "reply": f"Scout scanned live TED API v3 and queued {len(cards)} EU tender card(s) to your HUD & Telegram.",
                "decisions": cards,
            }
        return {
            "reply": f"Scout noted directive '{directive}' — no new matching TED tenders found right now.",
            "decisions": [],
        }
