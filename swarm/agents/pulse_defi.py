"""Pulse — Crypto & DeFi Sentinel (Crypto & DeFi Track).

Fetches live spot prices and 24h deltas from CoinGecko public API (no key required).
"""
import logging
from datetime import datetime
from typing import Any, Dict, List
import requests
from swarm.agents.base import BaseAgent

logger = logging.getLogger("swarm.pulse")

SYMBOL_MAP = {
    "bitcoin": "BTC",
    "ethereum": "ETH",
    "solana": "SOL",
    "mantle": "MNT",
}


class PulseAgent(BaseAgent):
    codename = "pulse"
    display_name = "Pulse"

    def _fetch_prices(self, coins: List[str]) -> Dict[str, Any]:
        ids = ",".join(coins)
        url = (
            f"https://api.coingecko.com/api/v3/simple/price"
            f"?ids={ids}&vs_currencies=usd&include_24hr_change=true"
        )
        resp = requests.get(url, timeout=8, headers={"Accept": "application/json"})
        resp.raise_for_status()
        return resp.json()

    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        coins = config.get("coins") or ["bitcoin", "ethereum", "solana", "mantle"]
        alert_pct = float(config.get("alert_pct", 3.0))
        try:
            data = self._fetch_prices(coins)
        except Exception as e:
            logger.warning("Pulse CoinGecko fetch failed: %s", e)
            return []

        hour_key = datetime.now().strftime("%Y%m%d%H")
        lines = []
        top_mover = None
        top_abs = -1.0

        for cid in coins:
            info = data.get(cid)
            if not info:
                continue
            sym = SYMBOL_MAP.get(cid, cid.upper()[:4])
            price = float(info.get("usd", 0.0))
            chg = float(info.get("usd_24h_change") or 0.0)
            sign = "+" if chg >= 0 else ""
            price_str = f"${price:,.0f}" if price >= 100 else f"${price:,.2f}"
            lines.append(f"{sym} {price_str} ({sign}{chg:.1f}%)")
            if abs(chg) > top_abs:
                top_abs = abs(chg)
                top_mover = (sym, price_str, chg)

        if not top_mover:
            return []

        sym, price_str, chg = top_mover
        is_manual = bool(config.get("_manual"))
        # Signal-only guardrail: suppress low-signal hourly noise unless manually triggered
        if abs(chg) < alert_pct and not is_manual:
            return []

        sign = "+" if chg >= 0 else ""
        priority = "URGENT" if abs(chg) >= alert_pct else "NORMAL"
        return [{
            "external_key": f"pulse_{sym}_{hour_key}" + ("_snap" if is_manual and abs(chg) < alert_pct else ""),
            "priority": priority,
            "headline": f"DeFi: {sym} {price_str} ({sign}{chg:.1f}%)",
            "hud_lines": [
                " | ".join(lines[:2]),
                " | ".join(lines[2:4]) if len(lines) > 2 else f"24h top move: {sym} {sign}{chg:.1f}%",
                f"Action: {'Hit ' + str(alert_pct) + '% guardrail' if abs(chg) >= alert_pct else 'Snapshot · calm'}",
            ],
            "full_detail": "Live Crypto & DeFi Desk Snapshot:\n" + "\n".join(f"• {l}" for l in lines),
            "proposed_action_type": "DEFI_REBALANCE_CHECK",
            "action_verb": "Save",
            "action_mode": "SAVE",
            "proposed_payload": {"top_mover": sym, "change_24h": round(chg, 2), "prices": data},
        }]

    def execute_with_artifact(self, decision: Dict[str, Any], note: str = "", agent_row=None):
        payload = decision.get("proposed_payload") or {}
        sym = payload.get("top_mover", "ETH")
        artifact = {
            "kind": "SAVED_BRIEF",
            "title": decision.get("headline", f"{sym} Crypto Alert"),
            "content": decision.get("full_detail", "") + (f"\n\nYour note: {note}" if note else ""),
            "source_url": "",
            "metadata": payload,
            "status": "READY",
        }
        return f"Pulse saved {sym} alert to your Saved tab.", artifact

    def execute_decision(self, decision: Dict[str, Any], note: str = "") -> str:
        summary, _ = self.execute_with_artifact(decision, note=note)
        return summary

    def handle_directive(self, directive: str, config: Dict[str, Any]) -> Dict[str, Any]:
        cfg = dict(config)
        cfg["_manual"] = True
        cards = self.heartbeat(cfg)
        if cards:
            return {
                "reply": f"Pulse live check: {cards[0]['headline']} — pushed to your HUD & Telegram.",
                "decisions": cards,
            }
        return {"reply": "Pulse could not reach CoinGecko API right now.", "decisions": []}
