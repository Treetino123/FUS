"""Pydantic data models for the Heads-Up CEO Multi-Agent Swarm OS."""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class WorkspaceRecord(BaseModel):
    workspace_id: str
    display_name: str = "My Team"
    pairing_code: str = ""
    webhook_token: str = ""
    telegram_chat_id: str = ""
    telegram_connected: bool = False
    focus_mode: bool = False
    snooze_until: str = ""
    quiet_start: str = "22:00"
    quiet_end: str = "07:30"
    glasses_wearing: bool = True
    glasses_battery: int = -1
    onboarded: bool = False
    created_at: str = ""


class AgentRecord(BaseModel):
    id: int
    workspace_id: str = "default"
    codename: str
    display_name: str
    role: str
    track: str = "Custom"
    agent_type: str = "builtin"
    instructions: str = ""
    action_mode: str = "SAVE"  # SAVE | DRAFT | SEND | WEBHOOK
    keywords: List[str] = Field(default_factory=list)
    status: str = "ACTIVE"  # ACTIVE | PAUSED | WORKING | NEEDS_APPROVAL | BUDGET_EXCEEDED
    heartbeat_sec: int = 300
    daily_action_limit: int = 25
    actions_today: int = 0
    last_heartbeat_at: Optional[str] = None
    last_summary: str = ""
    config: Dict[str, Any] = Field(default_factory=dict)


class DecisionCard(BaseModel):
    id: int
    workspace_id: str = "default"
    agent_codename: str
    agent_name: str = ""
    priority: str = "NORMAL"  # URGENT | HIGH | NORMAL
    headline: str             # <= 48 chars for 576x288 G2 HUD
    hud_lines: List[str] = Field(default_factory=list)  # 3 concise monochrome lines
    full_detail: str = ""
    proposed_action_type: str = "APPROVE_ACTION"
    action_verb: str = "Approve"
    action_mode: str = "SAVE"
    proposed_payload: Dict[str, Any] = Field(default_factory=dict)
    status: str = "PENDING"   # PENDING | PENDING_UNDO | APPROVED | REJECTED | DELEGATED
    telegram_message_id: Optional[int] = None
    resolved_via: str = ""    # G2_GLASSES | TELEGRAM | WEB_HQ
    resolution_note: str = ""
    undo_until: str = ""
    created_at: str = ""
    resolved_at: Optional[str] = None


class ArtifactRecord(BaseModel):
    id: int
    workspace_id: str = "default"
    decision_id: Optional[int] = None
    agent_codename: str
    kind: str = "SAVED_BRIEF"  # SAVED_BRIEF | DRAFT | WEBHOOK_LOG
    title: str
    content: str
    source_url: str = ""
    metadata: Dict[str, Any] = Field(default_factory=dict)
    status: str = "READY"  # READY | SENT | ARCHIVED
    created_at: str = ""


class SwarmMessage(BaseModel):
    id: int
    workspace_id: str = "default"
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
    immediate: bool = False


class DelegateDecisionRequest(BaseModel):
    target_agent: str
    via: str = "G2_GLASSES"
    instruction: str = ""


class CommandRequest(BaseModel):
    text: str
    via: str = "G2_GLASSES"
    decision_id: Optional[int] = None


class CreateAgentRequest(BaseModel):
    display_name: str
    codename: Optional[str] = None
    role: str = "Personal Helper"
    agent_type: str = "news_watcher"
    instructions: str = ""
    action_mode: str = "SAVE"  # SAVE | DRAFT | SEND | WEBHOOK
    heartbeat_sec: int = 900
    daily_action_limit: int = 10
    status: str = "ACTIVE"
    keywords: List[str] = Field(default_factory=list)
    config: Dict[str, Any] = Field(default_factory=dict)


class UpdateAgentRequest(BaseModel):
    display_name: Optional[str] = None
    role: Optional[str] = None
    instructions: Optional[str] = None
    action_mode: Optional[str] = None
    heartbeat_sec: Optional[int] = None
    daily_action_limit: Optional[int] = None
    status: Optional[str] = None
    keywords: Optional[List[str]] = None
    config: Optional[Dict[str, Any]] = None


class ProposeAgentsRequest(BaseModel):
    goal: str


class ApplyPackRequest(BaseModel):
    pack_id: str
    topics: Optional[List[str]] = None
    assets: Optional[List[str]] = None
    countries: Optional[List[str]] = None
    reset_existing: bool = False


class UpdateWorkspaceRequest(BaseModel):
    display_name: Optional[str] = None
    focus_mode: Optional[bool] = None
    snooze_minutes: Optional[int] = None
    quiet_start: Optional[str] = None
    quiet_end: Optional[str] = None
    onboarded: Optional[bool] = None


class DeviceStatusRequest(BaseModel):
    is_wearing: Optional[bool] = None
    is_in_case: Optional[bool] = None
    battery_level: Optional[int] = None
    connect_type: Optional[str] = None


class CustomTelegramRequest(BaseModel):
    bot_token: str = ""
    chat_id: str = ""


class UpdateArtifactRequest(BaseModel):
    status: Optional[str] = None  # READY | SENT | ARCHIVED
    content: Optional[str] = None


class InboundWebhookRequest(BaseModel):
    headline: str
    detail: str = ""
    context: str = ""
    source: str = "Automation"
    priority: str = "HIGH"
    action_verb: str = "Save"
    url: str = ""


class SignupRequest(BaseModel):
    full_name: str
    email: str
    password: str
    role_title: str = ""
    bio_context: str = ""


class LoginRequest(BaseModel):
    email: str
    password: str


class EvenSsoRequest(BaseModel):
    even_uid: str
    full_name: str = "Even User"


class UpdateProfileRequest(BaseModel):
    full_name: Optional[str] = None
    role_title: Optional[str] = None
    bio_context: Optional[str] = None
    avatar_color: Optional[str] = None
    current_password: Optional[str] = None
    new_password: Optional[str] = None
