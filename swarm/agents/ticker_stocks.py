"""Ticker — Equities & Energy Markets Analyst (Exchanges & Stocks Track).

Fetches live stock quotes from Stooq's free CSV endpoint (no API key required).
"""
import csv
import io
import logging
from datetime import datetime
from typing import Any, Dict, List
import requests
from swarm.agents.base import BaseAgent

logger = logging.getLogger("swarm.ticker")


class TickerAgent(BaseAgent):
    codename = "ticker"
    display_name = "Ticker"

    def _fetch_quote(self, symbol: str) -> Dict[str, Any]:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1d&interval=1d"
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
        resp.raise_for_status()
        meta = resp.json()["chart"]["result"][0]["meta"]
        price = float(meta["regularMarketPrice"])
        prev = float(meta.get("chartPreviousClose") or price)
        pct = ((price - prev) / prev * 100.0) if prev else 0.0
        return {"symbol": symbol.upper(), "close": price, "pct": pct}

    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        symbols = config.get("symbols") or ["ENPH", "FSLR", "TSLA", "SPY"]
        quotes = []
        for s in symbols[:4]:
            try:
                q = self._fetch_quote(s)
                if q:
                    quotes.append(q)
            except Exception as e:
                logger.warning("Ticker fetch failed for %s: %s", s, e)

        if not quotes:
            return []

        quotes.sort(key=lambda x: abs(x["pct"]), reverse=True)
        top = quotes[0]
        alert_pct = float(config.get("alert_pct", 2.5))
        is_manual = bool(config.get("_manual"))
        if abs(top["pct"]) < alert_pct and not is_manual:
            return []

        sign = "+" if top["pct"] >= 0 else ""
        formatted = [f"{q['symbol']} ${q['close']:.2f} ({'+' if q['pct'] >= 0 else ''}{q['pct']:.1f}%)" for q in quotes]
        hour_key = datetime.now().strftime("%Y%m%d%H")

        return [{
            "external_key": f"ticker_{top['symbol']}_{hour_key}" + ("_snap" if is_manual and abs(top["pct"]) < alert_pct else ""),
            "priority": "HIGH" if abs(top["pct"]) >= alert_pct else "NORMAL",
            "headline": f"Stocks: {top['symbol']} ${top['close']:.2f} ({sign}{top['pct']:.1f}%)",
            "hud_lines": [
                " | ".join(formatted[:2]),
                " | ".join(formatted[2:4]) if len(formatted) > 2 else "CleanTech & Macro Watch",
                "Tap to save market brief",
            ],
            "full_detail": "Live Equities & Clean-Energy Snapshot:\n" + "\n".join(f"• {f}" for f in formatted),
            "proposed_action_type": "MARKET_BRIEF_ACK",
            "action_verb": "Save",
            "action_mode": "SAVE",
            "proposed_payload": {"quotes": quotes},
        }]

    def execute_with_artifact(self, decision: Dict[str, Any], note: str = "", agent_row=None):
        artifact = {
            "kind": "SAVED_BRIEF",
            "title": decision.get("headline", "Stocks Alert"),
            "content": decision.get("full_detail", "") + (f"\n\nYour note: {note}" if note else ""),
            "source_url": "",
            "metadata": decision.get("proposed_payload") or {},
            "status": "READY",
        }
        return f"Ticker saved market brief ({decision.get('headline', '')}).", artifact

    def execute_decision(self, decision: Dict[str, Any], note: str = "") -> str:
        summary, _ = self.execute_with_artifact(decision, note=note)
        return summary

    def handle_directive(self, directive: str, config: Dict[str, Any]) -> Dict[str, Any]:
        cfg = dict(config)
        cfg["_manual"] = True
        cards = self.heartbeat(cfg)
        if cards:
            return {
                "reply": f"Ticker live quotes: {cards[0]['headline']}.",
                "decisions": cards,
            }
        return {"reply": "Ticker could not fetch live equity quotes right now.", "decisions": []}
