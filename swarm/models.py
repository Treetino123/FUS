"""Pydantic data models for the Heads-Up CEO Multi-Agent Swarm OS."""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AgentRecord(BaseModel):
    id: int
    codename: str
    display_name: str
    role: str
    track: str
    status: str = "ACTIVE"  # ACTIVE | PAUSED | WORKING | NEEDS_APPROVAL | BUDGET_EXCEEDED
    heartbeat_sec: int = 300
    daily_action_limit: int = 25
    actions_today: int = 0
    last_heartbeat_at: Optional[str] = None
    last_summary: str = ""
    config: Dict[str, Any] = Field(default_factory=dict)


class DecisionCard(BaseModel):
    id: int
    agent_codename: str
    agent_name: str = ""
    priority: str = "NORMAL"  # URGENT | HIGH | NORMAL
    headline: str             # <= 38 chars for 576x288 G2 HUD
    hud_lines: List[str] = Field(default_factory=list)  # 3 concise monochrome lines
    full_detail: str = ""
    proposed_action_type: str = "APPROVE_ACTION"
    proposed_payload: Dict[str, Any] = Field(default_factory=dict)
    status: str = "PENDING"   # PENDING | APPROVED | REJECTED | DELEGATED | EXECUTED
    telegram_message_id: Optional[int] = None
    resolved_via: str = ""    # G2_GLASSES | TELEGRAM | WEB_HQ
    resolution_note: str = ""
    created_at: str = ""
    resolved_at: Optional[str] = None


class SwarmMessage(BaseModel):
    id: int
    agent_codename: str
    sender: str               # AGENT | CEO_G2_VOICE | CEO_TELEGRAM | CEO_WEB
    content: str
    channel: str = "SWARM"    # SWARM | TELEGRAM | G2_HUD
    telegram_message_id: Optional[int] = None
    created_at: str = ""


class ResolveDecisionRequest(BaseModel):
    action: str               # APPROVED | REJECTED
    via: str = "G2_GLASSES"   # G2_GLASSES | TELEGRAM | WEB_HQ
    note: str = ""


class DelegateDecisionRequest(BaseModel):
    target_agent: str         # e.g. "scout"
    via: str = "G2_GLASSES"
    instruction: str = ""


class CommandRequest(BaseModel):
    text: str
    via: str = "G2_GLASSES"   # G2_GLASSES | TELEGRAM | WEB_HQ
    decision_id: Optional[int] = None
