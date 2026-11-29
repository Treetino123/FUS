/**
 * Heads-Up CEO — Three Purposeful Rooms (100% aligned with /pitch)
 *
 * 1. Boardroom — Full-bleed live 3D AI Swarm Constellation + Contextual Glass Sheet + Floating J.A.R.V.I.S. Command Pill
 * 2. Desk      — Distraction-free Queue, Drafts & Briefs reader, and Paperclip Org & Daily Caps
 * 3. Optics    — Live 3D Even G2 Waveguide + R1 Ring + True 576x288 Hardware Simulator & Glasses-Off Handoff
 */
import { AgentRecord, ArtifactRecord, DecisionCard, HudSnapshot, UserProfile } from "./api";
import { USE_CASES } from "./connectors";
import { OpticsSceneState, SwarmSceneState } from "./scenes3d";

export type RoomId = "boardroom" | "desk" | "optics";
export type DeskTab = "queue" | "drafts" | "org";
export type DraftFilter = "ALL" | "DRAFT" | "SAVED_BRIEF";

export interface RoomContext {
  snap: HudSnapshot;
  user: UserProfile | null;
  room: RoomId;
  deskTab: DeskTab;
  draftFilter: DraftFilter;
  selectedAgentIdx: number; // -1 means show active Decision Card
  cardIdx: number;
  voiceRecording: boolean;
  statusNote: string;
  clock: string;
  g2SetupMode: boolean;
  g2SetupIdx: number;
  describeWatching: (a: AgentRecord) => string;
}

const esc = (s: unknown): string =>
  String(s ?? "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m] || m));

function formatHeartbeat(sec: number): string {
  if (!sec || sec < 60) return `${sec || 60}s`;
  if (sec < 3600) return `${Math.round(sec / 60)}m`;
  return `${Math.round(sec / 3600)}h`;
}

function getActiveCard(ctx: RoomContext): { card: DecisionCard | null; index: number; total: number } {
  const pending = ctx.snap.pending_decisions || [];
  if (!pending.length) return { card: null, index: 0, total: 0 };
  const idx = ((ctx.cardIdx % pending.length) + pending.length) % pending.length;
  return { card: pending[idx] || pending[0], index: idx, total: pending.length };
}

function computeRealTelemetry(snap: HudSnapshot) {
  const agents = snap.agents || [];
  const activeStaff = agents.filter((a) => a.status !== "PAUSED" && a.status !== "BUDGET_EXCEEDED").length;
  const totalStaff = agents.length;
  const waiting = (snap.pending_decisions || []).length;
  const usedToday = agents.reduce((acc, a) => acc + Number(a.actions_today || 0), 0);
  const totalCap = agents.reduce((acc, a) => acc + Number(a.daily_action_limit || 0), 0);
  const draftsCount = (snap.artifacts || []).length;
  return { activeStaff, totalStaff, waiting, usedToday, totalCap, draftsCount };
}

/** Build live data objects for the two 3D wireframe canvases */
export function buildRoom3DStates(ctx: RoomContext): {
  swarm: SwarmSceneState;
  optics: OpticsSceneState;
} {
  const agents = ctx.snap.agents || [];
  const pending = ctx.snap.pending_decisions || [];
  const pendingByAgent = new Set(pending.map((p) => (p.agent_codename || "").toLowerCase()));
  const focusMode = Boolean(ctx.snap.workspace?.focus_mode);
  const { card } = getActiveCard(ctx);

  const nodes = agents.map((ag, i) => {
    const code = (ag.codename || "").toLowerCase();
    const paused = ag.status === "PAUSED";
    return {
      index: i,
      codename: code,
      name: ag.display_name || ag.codename || "Agent",
      role: ag.role || "",
      active: !paused && pendingByAgent.has(code),
      paused,
      focused: i === ctx.selectedAgentIdx,
      budgetLabel: `${ag.actions_today || 0}/${ag.daily_action_limit || 10} today`,
    };
  });

  const hubSubtitle = focusMode
    ? "FOCUS MODE · SILENCED"
    : pending.length
      ? `${pending.length} WAITING · 5S UNDO`
      : "QUIET · HEARTBEATS RUNNING";

  return {
    swarm: {
      nodes,
      pendingCount: pending.length,
      focusMode,
      hubSubtitle,
    },
    optics: {
      eyebrow: card ? `${card.agent_name || card.agent_codename} · ${ctx.cardIdx + 1}/${pending.length}` : "STANDBY",
      headline: card ? card.headline : "All clear.",
      actionLabel: card ? card.action_verb || "Approve" : "Speak",
      wearing: ctx.snap.workspace?.glasses_wearing !== false,
      focusMode,
    },
  };
}

/* ============================================================================
   ROOM 1: BOARDROOM — Full-Bleed Live 3D Swarm + Contextual Sheet + Command Pill
   ============================================================================ */
export function renderBoardroom(ctx: RoomContext): string {
  const snap = ctx.snap;
  const agents = snap.agents || [];
  const t = computeRealTelemetry(snap);
  const focusMode = Boolean(snap.workspace?.focus_mode);
  const glassesOff = snap.workspace?.glasses_wearing === false;
  const { card, index, total } = getActiveCard(ctx);
  const selectedAgent =
    ctx.selectedAgentIdx >= 0 && ctx.selectedAgentIdx < agents.length ? agents[ctx.selectedAgentIdx] : null;

  // Contextual Right Glass Sheet: either Employee Dossier (when a 3D node is clicked) OR Active Decision Card
  let sheetHtml = "";

  if (selectedAgent) {
    const paused = selectedAgent.status === "PAUSED";
    const pct = Math.min(
      100,
      Math.round(((selectedAgent.actions_today || 0) / Math.max(1, selectedAgent.daily_action_limit || 1)) * 100)
    );
    const agentDrafts = (snap.artifacts || []).filter((a) => a.agent_codename === selectedAgent.codename).length;
    const agentPending = (snap.pending_decisions || []).filter((d) => d.agent_codename === selectedAgent.codename).length;

    sheetHtml = `
      <div class="sheet-top mono">
        <span class="sheet-status"><span class="em-dot ${paused ? "off" : ""}"></span>${paused ? "PAUSED" : esc(selectedAgent.action_mode)}</span>
        <button type="button" class="link-btn" data-act="clear-agent">← Queue (${t.waiting})</button>
      </div>
      <div class="sheet-body">
        <div class="sheet-kicker mono">EMPLOYEE DOSSIER · EVERY ${formatHeartbeat(selectedAgent.heartbeat_sec)}</div>
        <h2 class="sheet-title">${esc(selectedAgent.display_name)}</h2>
        <p class="sheet-sub">${esc(selectedAgent.role)}</p>
        <div class="sheet-box">${esc(ctx.describeWatching(selectedAgent))}</div>

        <div class="sheet-metrics">
          <div>
            <span class="m-lbl">Today</span>
            <strong class="m-val mono">${selectedAgent.actions_today || 0}/${selectedAgent.daily_action_limit}</strong>
          </div>
          <div>
            <span class="m-lbl">Waiting</span>
            <strong class="m-val mono ${agentPending > 0 ? "em-text" : ""}">${agentPending}</strong>
          </div>
          <div>
            <span class="m-lbl">Saved</span>
            <strong class="m-val mono">${agentDrafts}</strong>
          </div>
        </div>
        <div class="budget-bar"><div class="budget-fill ${pct >= 100 ? "is-danger" : ""}" style="width:${pct}%"></div></div>
      </div>
      <div class="sheet-foot">
        <button type="button" class="sm em-primary" style="flex:1;" data-act="heartbeat" data-code="${esc(selectedAgent.codename)}">Check now</button>
        <button type="button" class="sm" data-act="toggle-agent" data-code="${esc(selectedAgent.codename)}">${paused ? "Resume" : "Pause"}</button>
        <button type="button" class="sm ghost" data-act="edit-agent" data-code="${esc(selectedAgent.codename)}">Edit</button>
      </div>
    `;
  } else if (card) {
    const handoffPriority: Record<string, number> = {
      treetino_scout: 0,
      opportunity_radar: 1,
      telegram_triage: 2,
      webhook_bridge: 3,
      news_watcher: 4,
      market_guardrail: 5,
      page_watcher: 6,
    };
    const otherAgents = agents
      .filter((a) => a.codename !== card.agent_codename && a.status !== "PAUSED")
      .sort((a, b) => (handoffPriority[a.agent_type] ?? 5) - (handoffPriority[b.agent_type] ?? 5));
    const handoffTarget = otherAgents[0];
    const modeNote =
      card.action_mode === "SEND" || card.action_mode === "WEBHOOK"
        ? "5-second Undo buffer after tap"
        : card.action_mode === "DRAFT"
          ? "Prepares editable draft in Desk"
          : "Saves brief & source link to Desk";

    sheetHtml = `
      <div class="sheet-top mono">
        <span class="sheet-status"><span class="em-dot ${card.priority === "URGENT" ? "warn" : ""}"></span>${esc(card.agent_name || card.agent_codename)} · ${index + 1}/${total}</span>
        <div class="sheet-step">
          ${total > 1 ? `<button type="button" class="step-btn" data-act="cycle" data-delta="-1" aria-label="Previous card">‹</button><button type="button" class="step-btn" data-act="cycle" data-delta="1" aria-label="Next card">›</button>` : ""}
          <span>${esc(ctx.clock)}</span>
        </div>
      </div>
      <div class="sheet-body">
        <div class="sheet-kicker mono">${esc(card.action_mode)}${card.priority === "URGENT" ? " · URGENT" : ""}</div>
        <h2 class="sheet-title">${esc(card.headline)}</h2>
        <div class="sheet-lines">
          ${(card.hud_lines || []).map((l) => `<p>${esc(l)}</p>`).join("") || `<p>${esc(card.full_detail.slice(0, 140))}</p>`}
        </div>
        <div class="sheet-note mono">${esc(modeNote)}</div>
      </div>
      <div class="sheet-foot-col">
        <div class="sheet-foot">
          <button type="button" class="sm em-primary" style="flex:1;" data-act="resolve" data-id="${card.id}" data-res="APPROVED">${esc(card.action_verb || "Approve")}</button>
          <button type="button" class="sm" data-act="resolve" data-id="${card.id}" data-res="REJECTED">Dismiss</button>
        </div>
        <div class="sheet-foot-sub">
          ${handoffTarget ? `<button type="button" class="link-btn" data-act="delegate" data-id="${card.id}" data-target="${esc(handoffTarget.codename)}">Hand off → ${esc(handoffTarget.display_name)}</button>` : `<span></span>`}
          <button type="button" class="link-btn em-text" data-go-room="desk" data-desk-tab="queue">Full queue →</button>
        </div>
      </div>
    `;
  } else {
    sheetHtml = `
      <div class="sheet-top mono">
        <span class="sheet-status"><span class="em-dot ${focusMode ? "warn" : ""}"></span>${focusMode ? "FOCUS · SILENCED" : "STANDBY"}</span>
        <span>${esc(ctx.clock)}</span>
      </div>
      <div class="sheet-body">
        <div class="sheet-kicker mono">ZERO INTERRUPTIONS</div>
        <h2 class="sheet-title">All clear.</h2>
        <p class="sheet-sub">Your ${t.activeStaff} active employees are watching quietly in the background. Click any 3D node to inspect a role.</p>
      </div>
      <div class="sheet-foot">
        <button type="button" class="sm em-primary" style="flex:1;" data-act="sync-all">Check team now</button>
        <button type="button" class="sm" data-act="open-hire">+ Hire</button>
      </div>
    `;
  }

  // Quick agent chip strip on mobile / narrow screens where 3D labels are compact
  const agentChips = agents
    .map(
      (ag, i) =>
        `<button type="button" class="mini-chip ${i === ctx.selectedAgentIdx ? "active" : ""} ${ag.status === "PAUSED" ? "paused" : ""}" data-act="select-agent" data-idx="${i}">${esc(ag.display_name)}</button>`
    )
    .join("");

  return `
    <div class="boardroom">
      <!-- Full-bleed live 3D AI Swarm Constellation -->
      <div class="boardroom-stage">
        <canvas id="live-swarm-3d" aria-label="Interactive 3D AI Swarm Constellation"></canvas>
      </div>

      <!-- Top-left real backend telemetry hairline (ZERO fabricated metrics) -->
      <div class="boardroom-telemetry">
        <div class="tel-row">
          <div class="tel-item"><span class="mono">STAFF</span><strong>${t.activeStaff}<small>/${t.totalStaff}</small></strong></div>
          <div class="tel-item"><span class="mono">WAITING</span><strong class="${t.waiting > 0 ? "em-text" : ""}">${t.waiting}</strong></div>
          <div class="tel-item"><span class="mono">DAILY CAP</span><strong>${t.usedToday}<small>/${t.totalCap}</small></strong></div>
          <div class="tel-item"><span class="mono">TELEGRAM</span><strong class="${snap.telegram_live ? "em-text" : ""}">${snap.telegram_live ? "Live" : "Offline"}</strong></div>
        </div>
        ${
          snap.catchup_note
            ? `<div class="tel-notice"><span>${esc(snap.catchup_note)}</span></div>`
            : glassesOff
              ? `<div class="tel-notice"><span>Glasses off · routing alerts to Telegram</span></div>`
              : ""
        }
        <div class="boardroom-chips">${agentChips}<button type="button" class="mini-chip" data-act="open-hire">+ Hire</button></div>
      </div>

      <!-- Floating Right Contextual Glass Sheet -->
      <aside class="context-sheet" aria-label="Active focus">
        ${sheetHtml}
      </aside>

      <!-- Bottom Floating J.A.R.V.I.S. Command Pill -->
      <div class="command-dock">
        <form class="command-pill" id="boardroom-cmd-form">
          <button type="button" class="mic-btn ${ctx.voiceRecording ? "is-rec" : ""}" data-act="voice-toggle" aria-label="Speak command" title="Speak command">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/>
              <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
              <line x1="12" y1="19" x2="12" y2="22"/>
            </svg>
          </button>
          <input id="boardroom-cmd-input" autocomplete="off" placeholder="${ctx.voiceRecording ? "Listening… click mic to send" : "Command your company — “Mute Markets”, “Check EU tenders”, or “Undo”"}" />
          <span class="kbd mono">⌘K</span>
          <button type="submit" class="sm em-primary">Send</button>
        </form>
      </div>
    </div>
  `;
}

/* ============================================================================
   ROOM 2: DESK — Distraction-Free Reading, Drafts & Paperclip Org Governance
   ============================================================================ */
export function renderDesk(ctx: RoomContext): string {
  const snap = ctx.snap;
  const agents = snap.agents || [];
  const pending = snap.pending_decisions || [];
  const resolved = (snap.all_decisions || []).filter((d) => d.status !== "PENDING" && d.status !== "PENDING_UNDO").slice(0, 12);
  const artifacts = snap.artifacts || [];
  const t = computeRealTelemetry(snap);
  const focusMode = Boolean(snap.workspace?.focus_mode);

  let bodyHtml = "";

  if (ctx.deskTab === "queue") {
    const handoffPriority: Record<string, number> = {
      treetino_scout: 0,
      opportunity_radar: 1,
      telegram_triage: 2,
      webhook_bridge: 3,
      news_watcher: 4,
      market_guardrail: 5,
      page_watcher: 6,
    };
    const pendingHtml = pending.length
      ? pending
          .map((d) => {
            const others = agents
              .filter((a) => a.codename !== d.agent_codename && a.status !== "PAUSED")
              .sort((a, b) => (handoffPriority[a.agent_type] ?? 5) - (handoffPriority[b.agent_type] ?? 5));
            const handoff = others[0];
            const rawDetail = d.full_detail || (d.hud_lines || []).join(" · ");
            const linkMatch = rawDetail.match(/(?:^|\n)Link:\s*(https?:\/\/\S+)/i);
            const payloadLink = String((d.proposed_payload as any)?.link || (d.proposed_payload as any)?.detail_url || (d.proposed_payload as any)?.url || "");
            const sourceUrl = payloadLink || (linkMatch ? linkMatch[1] : "");
            const cleanDetail = rawDetail.replace(/\n?Link:\s*https?:\/\/\S+/gi, "").trim();
            return `
              <article class="desk-card">
                <div class="desk-card-top">
                  <div class="desk-tags">
                    <span class="tag">${esc(d.agent_name || d.agent_codename)}</span>
                    <span class="tag ${d.action_mode === "SEND" || d.action_mode === "WEBHOOK" ? "is-warn" : "is-em"}">${esc(d.action_mode)}</span>
                    ${d.priority === "URGENT" ? `<span class="tag is-danger">URGENT</span>` : ""}
                  </div>
                  <span class="mono muted-xs">${esc((d.created_at || "").slice(11, 16) || "Now")}</span>
                </div>
                <h3>${esc(d.headline)}</h3>
                <p class="desk-detail">${esc(cleanDetail)}</p>
                <div class="desk-acts">
                  <button type="button" class="sm em-primary" data-act="resolve" data-id="${d.id}" data-res="APPROVED">${esc(d.action_verb || "Approve")}</button>
                  <button type="button" class="sm" data-act="resolve" data-id="${d.id}" data-res="REJECTED">Dismiss</button>
                  ${sourceUrl ? `<a class="btn sm ghost" href="${esc(sourceUrl)}" target="_blank" rel="noopener">Open source ↗</a>` : ""}
                  ${handoff ? `<button type="button" class="sm ghost" data-act="delegate" data-id="${d.id}" data-target="${esc(handoff.codename)}">Hand off → ${esc(handoff.display_name)}</button>` : ""}
                </div>
              </article>
            `;
          })
          .join("")
      : `<div class="desk-empty">Queue is clear. Your AI staff is running quietly on heartbeats.</div>`;

    const historyHtml = resolved.length
      ? `
        <div class="desk-section-label mono">RECENT DECISIONS</div>
        <div class="desk-list">
          ${resolved
            .map(
              (d) => `
              <div class="desk-hist-row">
                <div>
                  <strong>${esc(d.headline)}</strong>
                  <span>${esc(d.agent_name || d.agent_codename)}${d.resolution_note ? ` · ${esc(d.resolution_note)}` : ""}</span>
                </div>
                <span class="mono muted-xs">${esc(d.status)} · ${esc(d.resolved_via || "HQ")}</span>
              </div>
            `
            )
            .join("")}
        </div>
      `
      : "";

    bodyHtml = `
      <div class="desk-toolbar">
        <p class="desk-lead">${pending.length ? `${pending.length} decision${pending.length === 1 ? "" : "s"} waiting for CEO sign-off.` : "All caught up."}</p>
        <div style="display:flex; gap:8px;">
          <button type="button" class="sm" data-act="undo-last">Undo last</button>
          <button type="button" class="sm em-primary" data-act="sync-all">Check team now</button>
        </div>
      </div>
      <div class="desk-list">${pendingHtml}</div>
      ${historyHtml}
    `;
  } else if (ctx.deskTab === "drafts") {
    const filtered = artifacts.filter((a: ArtifactRecord) =>
      ctx.draftFilter === "ALL" ? true : a.kind === ctx.draftFilter
    );

    const cardsHtml = filtered.length
      ? filtered
          .map(
            (a) => `
            <article class="desk-card">
              <div class="desk-card-top">
                <div class="desk-tags">
                  <span class="tag is-em">${a.kind === "DRAFT" ? "DRAFT" : a.kind === "WEBHOOK_LOG" ? "WEBHOOK" : "SAVED"}</span>
                  <span class="tag">${esc(a.agent_codename)}</span>
                  <span class="tag">${esc(a.status)}</span>
                </div>
                <span class="mono muted-xs">${esc((a.created_at || "").slice(0, 16).replace("T", " "))}</span>
              </div>
              <h3>${esc(a.title)}</h3>
              <pre class="desk-artifact">${esc(a.content)}</pre>
              <div class="desk-acts">
                <button type="button" class="sm" data-act="copy-artifact" data-id="${a.id}">Copy</button>
                ${a.source_url ? `<a class="btn sm" href="${esc(a.source_url)}" target="_blank" rel="noopener">Open source ↗</a>` : ""}
                ${a.kind === "DRAFT" && a.status !== "SENT" ? `<button type="button" class="sm em-primary" data-act="artifact-status" data-id="${a.id}" data-status="SENT">Mark sent</button>` : ""}
                ${a.status !== "ARCHIVED" ? `<button type="button" class="sm ghost" data-act="artifact-status" data-id="${a.id}" data-status="ARCHIVED">Archive</button>` : ""}
              </div>
            </article>
          `
          )
          .join("")
      : `<div class="desk-empty">No saved briefs or drafts yet. Approve a card on your glasses or Queue to generate artifacts here.</div>`;

    bodyHtml = `
      <div class="desk-toolbar">
        <div class="seg-group">
          <button type="button" class="seg-btn ${ctx.draftFilter === "ALL" ? "active" : ""}" data-act="draft-filter" data-val="ALL">All (${artifacts.length})</button>
          <button type="button" class="seg-btn ${ctx.draftFilter === "DRAFT" ? "active" : ""}" data-act="draft-filter" data-val="DRAFT">Drafts</button>
          <button type="button" class="seg-btn ${ctx.draftFilter === "SAVED_BRIEF" ? "active" : ""}" data-act="draft-filter" data-val="SAVED_BRIEF">Saved briefs</button>
        </div>
      </div>
      <div class="desk-list">${cardsHtml}</div>
    `;
  } else {
    // Org & Caps (Paperclip Governance)
    const globalPct = Math.min(100, Math.round((t.usedToday / Math.max(1, t.totalCap)) * 100));
    const gridHtml = agents.length
      ? agents
          .map((ag) => {
            const paused = ag.status === "PAUSED";
            const capped = ag.status === "BUDGET_EXCEEDED";
            const pct = Math.min(100, Math.round(((ag.actions_today || 0) / Math.max(1, ag.daily_action_limit || 1)) * 100));
            return `
              <article class="org-card ${paused ? "is-paused" : ""}">
                <div class="desk-card-top">
                  <span class="sheet-status mono"><span class="em-dot ${paused ? "off" : capped ? "warn" : ""}"></span>${paused ? "PAUSED" : capped ? "CAPPED" : esc(ag.action_mode)}</span>
                  <span class="mono muted-xs">${ag.actions_today || 0}/${ag.daily_action_limit} · ${formatHeartbeat(ag.heartbeat_sec)}</span>
                </div>
                <h3>${esc(ag.display_name)}</h3>
                <p class="org-role">${esc(ag.role)}</p>
                <p class="org-watch">${esc(ctx.describeWatching(ag))}</p>
                <div class="budget-bar" style="margin-top:auto;"><div class="budget-fill ${pct >= 100 ? "is-danger" : ""}" style="width:${pct}%"></div></div>
                <div class="desk-acts" style="margin-top:10px;">
                  <button type="button" class="sm" data-act="heartbeat" data-code="${esc(ag.codename)}">Check now</button>
                  <button type="button" class="sm" data-act="toggle-agent" data-code="${esc(ag.codename)}">${paused ? "Resume" : "Pause"}</button>
                  <button type="button" class="sm ghost" data-act="edit-agent" data-code="${esc(ag.codename)}">Edit</button>
                </div>
              </article>
            `;
          })
          .join("")
      : `<div class="desk-empty">No employees hired yet. Click <strong>+ Hire employee</strong> to add your first watcher.</div>`;

    bodyHtml = `
      <div class="org-apex-bar">
        <div>
          <span class="mono em-text" style="font-size:11px; letter-spacing:0.08em;">EXECUTIVE GOVERNANCE · ${esc(ctx.user?.full_name || "CEO")}</span>
          <h2 style="margin-top:4px;">${t.usedToday} of ${t.totalCap} daily actions used (${globalPct}%)</h2>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <button type="button" class="sm ${focusMode ? "warn-btn" : ""}" data-act="toggle-focus">${focusMode ? "End Focus Mode" : "Silence All (Focus)"}</button>
          <button type="button" class="sm" data-act="snooze-1h">Snooze 1h</button>
          <button type="button" class="sm em-primary" data-act="open-hire">+ Hire employee</button>
        </div>
      </div>
      <div class="org-grid">${gridHtml}</div>
    `;
  }

  return `
    <div class="desk-shell">
      <div class="desk-header">
        <div class="desk-tabs" role="tablist" aria-label="Desk sections">
          <button type="button" role="tab" class="desk-tab ${ctx.deskTab === "queue" ? "active" : ""}" data-act="desk-tab" data-val="queue">Queue <span class="tab-cnt mono">${pending.length}</span></button>
          <button type="button" role="tab" class="desk-tab ${ctx.deskTab === "drafts" ? "active" : ""}" data-act="desk-tab" data-val="drafts">Drafts &amp; Briefs <span class="tab-cnt mono">${artifacts.length}</span></button>
          <button type="button" role="tab" class="desk-tab ${ctx.deskTab === "org" ? "active" : ""}" data-act="desk-tab" data-val="org">Org &amp; Caps <span class="tab-cnt mono">${agents.length}</span></button>
        </div>
      </div>
      ${bodyHtml}
    </div>
  `;
}

/* ============================================================================
   ROOM 3: OPTICS — Live 3D Even G2 Waveguide + True 576×288 Hardware Twin
   ============================================================================ */
export function renderOptics(ctx: RoomContext): string {
  const snap = ctx.snap;
  const focusMode = Boolean(snap.workspace?.focus_mode);
  const wearing = snap.workspace?.glasses_wearing !== false;
  const undo = snap.pending_undo?.[0] || null;
  const { card, index, total } = getActiveCard(ctx);
  const inSetup = ctx.g2SetupMode;
  const setupIdx = ((ctx.g2SetupIdx % USE_CASES.length) + USE_CASES.length) % USE_CASES.length;
  const setupUc = USE_CASES[setupIdx];

  const eyebrow = inSetup
    ? `G2 SETUP · ${setupIdx + 1}/${USE_CASES.length} · R1 RING`
    : undo
      ? "SENDING · 2× UNDO"
      : card
        ? `${card.agent_name || card.agent_codename} · ${index + 1}/${total}`
        : focusMode
          ? "FOCUS MODE"
          : "STANDBY";
  const headline = ctx.voiceRecording
    ? "Listening…"
    : inSetup
      ? `Hire: ${setupUc.title}`
      : undo
        ? undo.headline
        : card
          ? card.headline
          : focusMode
            ? "Lens silenced."
            : "All clear.";
  const context = ctx.voiceRecording
    ? inSetup
      ? "Speak any role (e.g. 'Watch my X @handle' or 'Watch Bitcoin 5%')."
      : "Release temple or click Speak to route command."
    : inSetup
      ? ctx.statusNote || `${setupUc.tagline} (${setupUc.authBadge})`
      : undo
        ? "5s Undo window active — double-tap (2×) to cancel before firing."
        : ctx.statusNote
          ? ctx.statusNote
          : card
            ? (card.hud_lines || []).slice(0, 2).join(" · ") || card.full_detail.slice(0, 88)
            : "Quiet until an agent crosses a threshold.";
  const primaryVerb = inSetup
    ? `Hire ${setupUc.shortTitle}`
    : undo
      ? "Undo now"
      : card
        ? card.action_verb || "Approve"
        : "Check team";

  return `
    <div class="optics-grid">
      <div class="optics-left">
        <div class="optics-3d-frame">
          <div class="optics-bar mono">
            <span>EVEN REALITIES G2 · LIVE 3D WAVEGUIDE &amp; R1 RING</span>
            <span class="${focusMode ? "warn-text" : "em-text"}">${inSetup ? "HANDS-FREE G2 SETUP · NO WEB UI" : focusMode ? "SILENCED" : wearing ? "WEARING · SDK 0.0.16" : "IN CASE → TELEGRAM"}</span>
          </div>
          <div class="optics-canvas-wrap">
            <canvas id="live-optics-3d" aria-label="Live 3D Even Realities G2 Waveguide"></canvas>
          </div>
        </div>

        <div class="optics-pipeline">
          <div class="pipe-step"><span class="mono">01</span><strong>R1 Scroll</strong><small>Browse connectors</small></div>
          <div class="pipe-step"><span class="mono">02</span><strong>1-Tap Hire</strong><small>Zero web UI needed</small></div>
          <div class="pipe-step"><span class="mono">03</span><strong>Voice Hire</strong><small>16kHz self-voice PCM</small></div>
          <div class="pipe-step"><span class="mono">04</span><strong>5s Undo Gate</strong><small>G2 ↔ Telegram synced</small></div>
        </div>
      </div>

      <aside class="optics-right">
        <div class="optics-label mono">
          <span>${inSetup ? "G2 + R1 HANDS-FREE SETUP · NO WEB UI" : "OPTICAL LENS · 576 × 288"}</span>
          <span>${snap.agents.length} HIRED</span>
        </div>

        <div class="g2-optical ${!wearing ? "is-off" : ""}">
          <div class="g2-optical-top mono">
            <span class="who">${esc(eyebrow)}</span>
            <span>${esc(ctx.clock)}</span>
          </div>
          <div class="g2-optical-main">
            <div class="g2-optical-head">${esc(headline)}</div>
            <div class="g2-optical-ctx">${esc(context)}</div>
          </div>
          <div class="g2-optical-foot mono">
            <span>${inSetup ? `SCROLL R1 · TAP ${esc(primaryVerb.toUpperCase())}` : `TAP ${esc(primaryVerb.toUpperCase())}`}</span>
            <span>${inSetup ? "HOLD VOICE · 2× DONE" : "HOLD SPEAK · 2× UNDO"}</span>
          </div>
        </div>

        <div class="optics-deck">
          <div class="optics-label mono" style="margin-bottom:8px;"><span>${inSetup ? "R1 RING + TEMPLE · HANDS-FREE SETUP CONTROLS" : "TEMPLE / R1 GESTURES"}</span></div>
          <div class="temple-row">
            <button type="button" class="sm" data-act="${inSetup ? "g2-setup-cycle" : "cycle"}" data-delta="-1" aria-label="Scroll R1 previous">←</button>
            <button type="button" class="sm ${undo ? "warn-btn" : "em-primary"}" data-act="${inSetup ? "g2-setup-hire" : undo ? "undo-last" : card ? "resolve" : "sync-all"}" ${!inSetup && !undo && card ? `data-id="${card.id}" data-res="APPROVED"` : ""}>Tap · ${esc(primaryVerb)}</button>
            <button type="button" class="sm ${ctx.voiceRecording ? "warn-btn" : ""}" data-act="voice-toggle">${ctx.voiceRecording ? "Send voice" : "Hold · Speak"}</button>
            <button type="button" class="sm ${undo ? "warn-btn" : ""}" data-act="${inSetup ? "g2-setup-done" : undo ? "undo-last" : card ? "resolve" : "undo-last"}" ${!inSetup && !undo && card ? `data-id="${card.id}" data-res="REJECTED"` : ""}>${inSetup ? "2× Done" : "2×"}</button>
            <button type="button" class="sm" data-act="${inSetup ? "g2-setup-cycle" : "cycle"}" data-delta="1" aria-label="Scroll R1 next">→</button>
          </div>
        </div>

        <div class="optics-deck">
          <div class="optics-label mono" style="margin-bottom:8px;"><span>NATIVE G2 OS MENU &amp; HARDWARE STATE</span></div>
          <div class="os-menu-grid">
            <button type="button" class="sm ${inSetup ? "em-primary" : ""}" data-act="toggle-g2-setup">${inSetup ? "Exit G2 Setup" : "G2-Only Setup"}</button>
            <button type="button" class="sm ${focusMode ? "warn-btn" : ""}" data-act="toggle-focus">${focusMode ? "End Focus" : "Focus Mode"}</button>
            <button type="button" class="sm" data-act="sync-all">Check Team</button>
            <button type="button" class="sm" data-act="undo-last">Undo Last</button>
          </div>
          <div class="handoff-row">
            <span>Simulate glasses-off Telegram handoff</span>
            <button type="button" class="sm ${!wearing ? "warn-btn" : ""}" data-act="toggle-wearing">${wearing ? "Put in case" : "Put back on"}</button>
          </div>
        </div>
      </aside>
    </div>
  `;
}
