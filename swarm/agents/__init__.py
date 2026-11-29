"""Swarm agent plugins & universal driver factory."""
from typing import Any, Dict

from swarm.agents.base import BaseAgent
from swarm.agents.custom import (
    MarketGuardrailAgent,
    NewsWatcherAgent,
    OpportunityRadarAgent,
    PageWatcherAgent,
    WalletWatcherAgent,
    WebhookBridgeAgent,
    XWatcherAgent,
)
from swarm.agents.pulse_defi import PulseAgent
from swarm.agents.relay_comms import RelayAgent
from swarm.agents.scout_sales import ScoutAgent
from swarm.agents.ticker_stocks import TickerAgent
from swarm.agents.wire_news import WireAgent

_TYPE_REGISTRY: Dict[str, BaseAgent] = {
    "treetino_scout": ScoutAgent(),
    "telegram_triage": RelayAgent(),
    "pulse_builtin": PulseAgent(),
    "ticker_builtin": TickerAgent(),
    "news_watcher": NewsWatcherAgent(),
    "market_guardrail": MarketGuardrailAgent(),
    "page_watcher": PageWatcherAgent(),
    "opportunity_radar": OpportunityRadarAgent(),
    "webhook_bridge": WebhookBridgeAgent(),
    "x_watcher": XWatcherAgent(),
    "wallet_watcher": WalletWatcherAgent(),
}


def resolve_plugin(agent_row: Dict[str, Any], custom_plugins: Dict[str, BaseAgent] | None = None) -> BaseAgent:
    """Resolves the right BaseAgent driver for any built-in or user-created helper."""
    codename = (agent_row.get("codename") or "").lower()
    if custom_plugins and codename in custom_plugins:
        return custom_plugins[codename]
    agent_type = (agent_row.get("agent_type") or "").lower()
    if agent_type in _TYPE_REGISTRY:
        return _TYPE_REGISTRY[agent_type]
    # Legacy fallback by codename
    if codename == "scout":
        return _TYPE_REGISTRY["treetino_scout"]
    if codename == "relay":
        return _TYPE_REGISTRY["telegram_triage"]
    if codename == "pulse":
        return _TYPE_REGISTRY["pulse_builtin"]
    if codename == "ticker":
        return _TYPE_REGISTRY["ticker_builtin"]
    return _TYPE_REGISTRY["news_watcher"]


__all__ = [
    "BaseAgent",
    "ScoutAgent",
    "PulseAgent",
    "TickerAgent",
    "WireAgent",
    "RelayAgent",
    "NewsWatcherAgent",
    "MarketGuardrailAgent",
    "PageWatcherAgent",
    "OpportunityRadarAgent",
    "WebhookBridgeAgent",
    "resolve_plugin",
]
