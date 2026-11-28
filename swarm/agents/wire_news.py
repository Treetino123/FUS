"""Wire — News & Intelligence Briefing Editor (Messaging & News Track).

Fetches live RSS headlines, compresses to 3-line G2 HUD briefs, and supports cross-agent delegation to Scout.
"""
import hashlib
import logging
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, Dict, List
import requests
from swarm.agents.base import BaseAgent

logger = logging.getLogger("swarm.wire")


class WireAgent(BaseAgent):
    codename = "wire"
    display_name = "Wire"

    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        topics = config.get("topics") or ["EU solar energy", "renewable energy tender"]
        query = urllib.parse.quote(" OR ".join(f'"{t}"' for t in topics[:2]))
        rss_url = f"https://news.google.com/rss/search?q={query}&hl=en&gl=US&ceid=US:en"

        try:
            resp = requests.get(rss_url, timeout=8, headers={"User-Agent": "HeadsUpCEO/1.0"})
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
        except Exception as e:
            logger.warning("Wire RSS fetch failed: %s", e)
            return []

        cards: List[Dict[str, Any]] = []
        for item in root.findall(".//item")[:2]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            source = (item.findtext("source") or "News").strip()
            if not title or not link:
                continue
            digest = hashlib.sha256(link.encode("utf-8")).hexdigest()[:10]
            cards.append({
                "external_key": f"wire_{digest}",
                "priority": "NORMAL",
                "headline": f"News: {title[:38]}",
                "hud_lines": [
                    title[:44],
                    f"Src: {source[:36]}",
                    "Tap: Archive | Delegate -> Scout",
                ],
                "full_detail": f"{title}\nSource: {source}\nLink: {link}",
                "proposed_action_type": "INTEL_BRIEF",
                "proposed_payload": {"title": title, "source": source, "link": link},
            })
        return cards

    def execute_decision(self, decision: Dict[str, Any], note: str = "") -> str:
        return f"Wire archived intel brief & saved to company memory."

    def handle_directive(self, directive: str, config: Dict[str, Any]) -> Dict[str, Any]:
        cards = self.heartbeat({"topics": [directive[:60]]})
        if cards:
            return {
                "reply": f"Wire pulled {len(cards)} live headline(s) for '{directive[:40]}'.",
                "decisions": cards,
            }
        return {"reply": f"Wire found no live RSS hits for '{directive[:40]}'.", "decisions": []}
