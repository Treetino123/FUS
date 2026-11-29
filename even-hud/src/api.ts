export interface UserProfile {
  user_id: string;
  email: string | null;
  full_name: string;
  role_title: string;
  bio_context: string;
  avatar_color: string;
  even_uid?: string | null;
  workspace_id: string;
  has_password: boolean;
  created_at: string;
  last_login_at: string;
}

export interface WorkspaceState {
  workspace_id: string;
  display_name: string;
  pairing_code: string;
  webhook_token: string;
  telegram_connected: boolean;
  focus_mode: boolean;
  snooze_until: string;
  quiet_start: string;
  quiet_end: string;
  glasses_wearing: boolean;
  glasses_battery: number;
  onboarded: boolean;
}

export interface AgentRecord {
  id: number;
  workspace_id: string;
  codename: string;
  display_name: string;
  role: string;
  track: string;
  agent_type: string;
  instructions: string;
  action_mode: "SAVE" | "DRAFT" | "SEND" | "WEBHOOK";
  keywords: string[];
  status: string;
  heartbeat_sec: number;
  daily_action_limit: number;
  actions_today: number;
  last_summary: string;
  config: Record<string, any>;
}

export interface DecisionCard {
  id: number;
  workspace_id: string;
  agent_codename: string;
  agent_name?: string;
  priority: string;
  headline: string;
  hud_lines: string[];
  full_detail: string;
  action_verb: string;
  action_mode: "SAVE" | "DRAFT" | "SEND" | "WEBHOOK";
  proposed_payload?: Record<string, any>;
  status: string;
  resolved_via: string;
  resolution_note: string;
  undo_until?: string;
  created_at?: string;
}

export interface ArtifactRecord {
  id: number;
  decision_id?: number;
  agent_codename: string;
  kind: "SAVED_BRIEF" | "DRAFT" | "WEBHOOK_LOG";
  title: string;
  content: string;
  source_url: string;
  metadata?: Record<string, any>;
  status: "READY" | "SENT" | "ARCHIVED";
  created_at: string;
}

export interface SwarmMessage {
  id: number;
  agent_codename: string;
  sender: string;
  content: string;
  channel: string;
  created_at: string;
}

export interface HudSnapshot {
  user?: UserProfile | null;
  workspace: WorkspaceState;
  header: string;
  telegram_live: boolean;
  catchup_note: string;
  agents: AgentRecord[];
  pending_undo: DecisionCard[];
  pending_decisions: DecisionCard[];
  all_decisions: DecisionCard[];
  artifacts: ArtifactRecord[];
  messages: SwarmMessage[];
}

export interface ProposedAgent {
  display_name: string;
  role: string;
  agent_type: string;
  instructions: string;
  action_mode: "SAVE" | "DRAFT" | "SEND" | "WEBHOOK";
  heartbeat_sec: number;
  daily_action_limit: number;
  keywords: string[];
  config: Record<string, any>;
  preview_card: {
    eyebrow: string;
    headline: string;
    context: string;
    action_verb: string;
  };
}

export interface StarterPack {
  id: string;
  name: string;
  tagline: string;
  best_for: string;
  agents: any[];
}

export interface RoleTemplate {
  agent_type: string;
  title: string;
  default_name: string;
  summary: string;
  default_action_mode: "SAVE" | "DRAFT" | "SEND" | "WEBHOOK";
  action_label: string;
  fields: string[];
}

export interface WorkspaceInfoResponse {
  workspace: WorkspaceState;
  telegram_bot_username: string;
  telegram_pair_url: string;
  platform_bot_ready: boolean;
}

let activeWorkspaceId = "default";

export function getWorkspaceId(): string {
  return activeWorkspaceId;
}

export function setWorkspaceId(id: string): void {
  activeWorkspaceId = (id || "default").trim() || "default";
}

function headers(extra?: Record<string, string>): Record<string, string> {
  return {
    "X-Workspace-Id": activeWorkspaceId,
    ...(extra || {}),
  };
}

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: "same-origin",
    ...init,
    headers: headers(init?.headers as Record<string, string> | undefined),
  });
  const text = await res.text();
  let data: any = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { detail: text };
  }
  if (!res.ok) {
    throw new Error(data.detail || `Something went wrong (HTTP ${res.status})`);
  }
  return data as T;
}

export const fetchAuthMe = () =>
  apiJson<{ authenticated: boolean; user: UserProfile | null; workspace?: WorkspaceState }>("/api/v2/auth/me");

export const signupAccount = (payload: {
  full_name: string;
  email: string;
  password: string;
  role_title?: string;
  bio_context?: string;
}) =>
  apiJson<{ ok: boolean; user: UserProfile; token: string; hud: HudSnapshot }>("/api/v2/auth/signup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

export const loginAccount = (payload: { email: string; password: string }) =>
  apiJson<{ ok: boolean; user: UserProfile; token: string; hud: HudSnapshot }>("/api/v2/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

export const evenSsoLogin = (payload: { even_uid: string; full_name: string }) =>
  apiJson<{ ok: boolean; user: UserProfile; token: string; hud: HudSnapshot }>("/api/v2/auth/even-sso", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

export const logoutAccount = () => apiJson<{ ok: boolean }>("/api/v2/auth/logout", { method: "POST" });

export const updateProfile = (patch: {
  full_name?: string;
  role_title?: string;
  bio_context?: string;
  avatar_color?: string;
  current_password?: string;
  new_password?: string;
}) =>
  apiJson<{ ok: boolean; user: UserProfile }>("/api/v2/profile", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });

export const resetProfileWorkspace = () =>
  apiJson<{ ok: boolean; workspace: WorkspaceState; hud: HudSnapshot }>("/api/v2/profile/reset", { method: "POST" });

export const deleteProfileAccount = () => apiJson<{ ok: boolean }>("/api/v2/profile", { method: "DELETE" });

export const fetchHudState = () => apiJson<HudSnapshot>("/api/v2/hud/state");
export const fetchWorkspaceInfo = () => apiJson<WorkspaceInfoResponse>("/api/v2/workspace");
export const fetchTemplates = () =>
  apiJson<{ starter_packs: StarterPack[]; role_templates: RoleTemplate[] }>("/api/v2/templates");

export const updateWorkspace = (patch: Partial<{ display_name: string; focus_mode: boolean; snooze_minutes: number; quiet_start: string; quiet_end: string; onboarded: boolean }>) =>
  apiJson<{ ok: boolean; workspace: WorkspaceState }>("/api/v2/workspace", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });

export const reportDeviceStatus = (status: { is_wearing?: boolean; is_in_case?: boolean; battery_level?: number; connect_type?: string }) =>
  apiJson<{ ok: boolean }>("/api/v2/workspace/device", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(status),
  });

export const toggleFocusMode = (enabled?: boolean, snoozeMinutes = 0) => {
  const params = new URLSearchParams();
  if (enabled !== undefined) params.set("enabled", String(enabled));
  if (snoozeMinutes > 0) params.set("snooze_minutes", String(snoozeMinutes));
  return apiJson<{ ok: boolean; focus_mode: boolean }>(`/api/v2/workspace/focus?${params.toString()}`, {
    method: "POST",
  });
};

export const proposeAgents = (goal: string) =>
  apiJson<{ ok: boolean; proposals: ProposedAgent[] }>("/api/v2/agents/propose", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ goal }),
  });

export const applyStarterPack = (payload: {
  pack_id: string;
  topics?: string[];
  assets?: string[];
  countries?: string[];
  reset_existing?: boolean;
}) =>
  apiJson<{ ok: boolean; agents: AgentRecord[]; hud: HudSnapshot }>("/api/v2/onboarding/apply-pack", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

export const createAgent = (payload: {
  display_name: string;
  role: string;
  agent_type: string;
  instructions?: string;
  action_mode?: string;
  heartbeat_sec?: number;
  daily_action_limit?: number;
  keywords?: string[];
  config?: Record<string, any>;
}) =>
  apiJson<{ ok: boolean; agent: AgentRecord }>("/api/v2/agents", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

export const updateAgent = (codename: string, patch: Record<string, any>) =>
  apiJson<{ ok: boolean; agent: AgentRecord }>(`/api/v2/agents/${encodeURIComponent(codename)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });

export const deleteAgent = (codename: string) =>
  apiJson<{ ok: boolean }>(`/api/v2/agents/${encodeURIComponent(codename)}`, { method: "DELETE" });

export const toggleAgent = (codename: string) =>
  apiJson<{ ok: boolean; agent: AgentRecord }>(`/api/v2/agents/${encodeURIComponent(codename)}/toggle`, {
    method: "POST",
  });

export const triggerHeartbeat = (codename: string) =>
  apiJson<{ ok: boolean; created: DecisionCard[]; summary?: string }>(
    `/api/v2/agents/${encodeURIComponent(codename)}/heartbeat`,
    { method: "POST" }
  );

export const resolveDecision = (
  id: number,
  action: "APPROVED" | "REJECTED",
  via: "G2_GLASSES" | "WEB_HQ" = "G2_GLASSES",
  note = ""
) =>
  apiJson<{ ok: boolean; decision: DecisionCard }>(`/api/v2/decisions/${id}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, via, note }),
  });

export const undoDecision = (id?: number, via: "G2_GLASSES" | "WEB_HQ" = "G2_GLASSES") => {
  const url = id !== undefined ? `/api/v2/decisions/${id}/undo?via=${via}` : `/api/v2/decisions/undo-last?via=${via}`;
  return apiJson<{ ok: boolean; decision: DecisionCard }>(url, { method: "POST" });
};

export const delegateDecision = (id: number, targetAgent: string, via: "G2_GLASSES" | "WEB_HQ" = "WEB_HQ") =>
  apiJson<{ ok: boolean }>(`/api/v2/decisions/${id}/delegate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target_agent: targetAgent, via }),
  });

export const updateArtifact = (id: number, patch: { status?: string; content?: string }) =>
  apiJson<{ ok: boolean; artifact: ArtifactRecord }>(`/api/v2/artifacts/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });

export const saveCustomTelegram = (bot_token: string, chat_id: string) =>
  apiJson<{ ok: boolean; bot_username: string; telegram_connected: boolean }>("/api/v2/telegram/custom-token", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ bot_token, chat_id }),
  });

export const sendTextCommand = (text: string, via: "G2_GLASSES" | "WEB_HQ" = "WEB_HQ", decisionId?: number) =>
  apiJson<{ transcript?: string; results?: any[] }>("/api/v2/command", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, via, decision_id: decisionId ?? null }),
  });

export async function sendVoicePcm(
  wavBlob: Blob,
  decisionId?: number
): Promise<{ ok: boolean; transcript?: string; message?: string; results?: any[] }> {
  const fd = new FormData();
  fd.append("audio", wavBlob, "g2_command.wav");
  fd.append("via", "G2_GLASSES");
  if (decisionId !== undefined) {
    fd.append("decision_id", String(decisionId));
  }
  const res = await fetch(`/api/v2/voice?workspace=${encodeURIComponent(activeWorkspaceId)}`, {
    method: "POST",
    headers: headers(),
    body: fd,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || `Voice error (${res.status})`);
  return data;
}

export const syncActiveAgents = () =>
  apiJson<{ ok: boolean; hud: HudSnapshot }>("/api/v2/sync", { method: "POST" });

export function connectHudSocket(
  onUpdate: (snap: HudSnapshot) => void,
  onConnectionChange?: (connected: boolean) => void
): { close: () => void } {
  let ws: WebSocket | null = null;
  let closed = false;
  let retryTimer: number | null = null;

  const open = () => {
    if (closed) return;
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${window.location.host}/ws/hud?workspace=${encodeURIComponent(activeWorkspaceId)}`);
    ws.onopen = () => onConnectionChange?.(true);
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === "hud_update" && msg.payload) {
          onUpdate(msg.payload);
        }
      } catch {
        // ignore malformed frames
      }
    };
    ws.onclose = () => {
      onConnectionChange?.(false);
      if (!closed) {
        retryTimer = window.setTimeout(open, 2500);
      }
    };
    ws.onerror = () => {
      try {
        ws?.close();
      } catch {
        // ignore
      }
    };
  };

  open();
  return {
    close: () => {
      closed = true;
      if (retryTimer !== null) window.clearTimeout(retryTimer);
      try {
        ws?.close();
      } catch {
        // ignore
      }
    },
  };
}
