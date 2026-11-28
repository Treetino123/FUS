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
        sign = "+" if top["pct"] >= 0 else ""
        formatted = [f"{q['symbol']} ${q['close']:.2f} ({'+' if q['pct'] >= 0 else ''}{q['pct']:.1f}%)" for q in quotes]
        hour_key = datetime.now().strftime("%Y%m%d%H")

        return [{
            "external_key": f"ticker_{top['symbol']}_{hour_key}",
            "priority": "HIGH" if abs(top["pct"]) >= 2.5 else "NORMAL",
            "headline": f"Stocks: {top['symbol']} ${top['close']:.2f} ({sign}{top['pct']:.1f}%)",
            "hud_lines": [
                " | ".join(formatted[:2]),
                " | ".join(formatted[2:4]) if len(formatted) > 2 else "CleanTech & Macro Watch",
                "Tap: Ack or Delegate to Scout",
            ],
            "full_detail": "Live Equities & Clean-Energy Snapshot:\n" + "\n".join(f"• {f}" for f in formatted),
            "proposed_action_type": "MARKET_BRIEF_ACK",
            "proposed_payload": {"quotes": quotes},
        }]

    def execute_decision(self, decision: Dict[str, Any], note: str = "") -> str:
        return f"Ticker acknowledged market alert ({decision.get('headline', '')})."

    def handle_directive(self, directive: str, config: Dict[str, Any]) -> Dict[str, Any]:
        cards = self.heartbeat(config)
        if cards:
            return {
                "reply": f"Ticker live quotes: {cards[0]['headline']}.",
                "decisions": cards,
            }
        return {"reply": "Ticker could not fetch live equity quotes right now.", "decisions": []}
