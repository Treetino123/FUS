export interface AgentRecord {
  id: number;
  codename: string;
  display_name: string;
  role: string;
  track: string;
  status: string;
  daily_action_limit: number;
  actions_today: number;
  last_summary: string;
}

export interface DecisionCard {
  id: number;
  agent_codename: string;
  priority: string;
  headline: string;
  hud_lines: string[];
  full_detail: string;
  status: string;
  resolved_via: string;
  resolution_note: string;
}

export interface HudSnapshot {
  header: string;
  telegram_live: boolean;
  agents: AgentRecord[];
  pending_decisions: DecisionCard[];
  all_decisions: DecisionCard[];
}

export async function fetchHudState(): Promise<HudSnapshot> {
  const res = await fetch("/api/v2/hud/state");
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function resolveDecision(
  id: number,
  action: "APPROVED" | "REJECTED",
  note = ""
): Promise<void> {
  await fetch(`/api/v2/decisions/${id}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, via: "G2_GLASSES", note }),
  });
}

export async function delegateDecision(id: number, targetAgent: string): Promise<void> {
  await fetch(`/api/v2/decisions/${id}/delegate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target_agent: targetAgent, via: "G2_GLASSES" }),
  });
}

export async function toggleAgent(codename: string): Promise<void> {
  await fetch(`/api/v2/agents/${codename}/toggle`, { method: "POST" });
}

export async function triggerHeartbeat(codename: string): Promise<void> {
  await fetch(`/api/v2/agents/${codename}/heartbeat`, { method: "POST" });
}

export async function sendTextCommand(text: string, decisionId?: number): Promise<{ transcript?: string; results?: any[] }> {
  const res = await fetch("/api/v2/command", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, via: "G2_GLASSES", decision_id: decisionId ?? null }),
  });
  return res.json();
}

export async function sendVoicePcm(
  wavBlob: Blob,
  decisionId?: number
): Promise<{ transcript?: string; results?: any[]; detail?: string }> {
  const fd = new FormData();
  fd.append("audio", wavBlob, "g2_command.wav");
  fd.append("via", "G2_GLASSES");
  if (decisionId !== undefined) {
    fd.append("decision_id", String(decisionId));
  }
  const res = await fetch("/api/v2/voice", { method: "POST", body: fd });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

export async function syncActiveAgents(): Promise<void> {
  await fetch("/api/v2/sync", { method: "POST" });
}

export function connectHudSocket(onUpdate: (snap: HudSnapshot) => void): WebSocket {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${window.location.host}/ws/hud`);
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
  return ws;
}
