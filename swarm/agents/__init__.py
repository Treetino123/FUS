"""Swarm agent plugins covering all 5 Even Realities Hackathon tracks."""
from swarm.agents.base import BaseAgent
from swarm.agents.scout_sales import ScoutAgent
from swarm.agents.pulse_defi import PulseAgent
from swarm.agents.ticker_stocks import TickerAgent
from swarm.agents.wire_news import WireAgent
from swarm.agents.relay_comms import RelayAgent

__all__ = [
    "BaseAgent",
    "ScoutAgent",
    "PulseAgent",
    "TickerAgent",
    "WireAgent",
    "RelayAgent",
]
