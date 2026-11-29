import {
  AgentRecord,
  DecisionCard,
  HudSnapshot,
  StarterPack,
  UserProfile,
  WorkspaceInfoResponse,
  applyStarterPack,
  connectHudSocket,
  createAgent,
  delegateDecision,
  deleteAgent,
  deleteProfileAccount,
  evenSsoLogin,
  fetchAuthMe,
  fetchHudState,
  fetchTemplates,
  fetchWorkspaceInfo,
  loginAccount,
  logoutAccount,
  proposeAgents,
  reportDeviceStatus,
  resetProfileWorkspace,
  resolveDecision,
  saveCustomTelegram,
  sendTextCommand,
  sendVoicePcm,
  setWorkspaceId,
  signupAccount,
  syncActiveAgents,
  toggleAgent,
  toggleFocusMode,
  triggerHeartbeat,
  undoDecision,
  updateAgent,
  updateArtifact,
  updateProfile,
  updateWorkspace,
} from "./api";
import { G2AudioRecorder } from "./audio";
import { G2HardwareDriver, G2_MENU_IDS } from "./g2";
import { DeskTab, DraftFilter, RoomId, buildRoom3DStates, renderBoardroom, renderDesk, renderOptics } from "./rooms";
import { Live3DManager } from "./scenes3d";
import { USE_CASES, getUseCase, ConnectorId, ConnectorField } from "./connectors";

const g2 = new G2HardwareDriver();
const recorder = new G2AudioRecorder();
const live3d = new Live3DManager();

let socketHandle: { close: () => void } | null = null;
let snapshot: HudSnapshot | null = null;
let wsInfo: WorkspaceInfoResponse | null = null;
let starterPacks: StarterPack[] = [];
let currentUser: UserProfile | null = null;
let guestDemoMode = false;
let forceOnboarding = false;

let activeRoom: RoomId = "boardroom";
let activeDeskTab: DeskTab = "queue";
let activeDraftFilter: DraftFilter = "ALL";
let selectedAgentIdx = -1; // -1 = show active decision card in Boardroom sheet
let cardIndex = 0;
let voiceRecording = false;
let statusNote = "";
let g2SetupMode = false;
let g2SetupIdx = 0;

let selectedUseCaseId: ConnectorId | null = null;
let ucFormValues: Record<string, string> = {};
let ucCustomName = "";
let queuedCustomRoles: Array<{
  display_name: string;
  role: string;
  agent_type: string;
  instructions: string;
  action_mode: string;
  heartbeat_sec: number;
  daily_action_limit: number;
  keywords: string[];
  config: Record<string, any>;
  telegramCredentials?: { bot_token: string; chat_id: string };
}> = [];
let selectedAvatarColor = "#34d399";

const esc = (s: unknown): string =>
  String(s ?? "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m] || m));

const clockStr = (): string => {
  const d = new Date();
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
};

function userInitials(name: string): string {
  const parts = (name || "U").trim().split(/\s+/);
  return ((parts[0]?.[0] || "") + (parts[1]?.[0] || "")).toUpperCase() || "U";
}

function showNotice(msg: string, isError = false): void {
  const el = document.getElementById("banner-info");
  const txt = document.getElementById("info-text");
  if (!el || !txt) return;
  txt.textContent = msg;
  el.classList.toggle("is-err", isError);
  el.classList.add("show");
}

function hideNotice(): void {
  document.getElementById("banner-info")?.classList.remove("show");
}

function showAuthError(msg: string): void {
  const el = document.getElementById("auth-error");
  const txt = document.getElementById("auth-error-text");
  if (txt) txt.textContent = msg;
  el?.classList.toggle("show", Boolean(msg));
}

function confirmAction(title: string, body: string, okLabel = "Confirm"): Promise<boolean> {
  const dlg = document.getElementById("dlg-confirm") as HTMLDialogElement | null;
  if (!dlg) return Promise.resolve(window.confirm(body));
  const t = document.getElementById("dlg-confirm-title");
  const b = document.getElementById("dlg-confirm-body");
  const ok = document.getElementById("btn-confirm-ok");
  if (t) t.textContent = title;
  if (b) b.textContent = body;
  if (ok) ok.textContent = okLabel;
  return new Promise((resolve) => {
    dlg.addEventListener("close", () => resolve(dlg.returnValue === "confirm"), { once: true });
    dlg.showModal();
  });
}

function describeWatching(a: AgentRecord): string {
  const cfg = a.config || {};
  if (a.agent_type === "market_guardrail" || a.agent_type === "pulse_builtin" || a.agent_type === "ticker_builtin") {
    const assets = (cfg.assets || []).join(", ") || "Bitcoin, Apple";
    return `Watching ${assets} (±${cfg.alert_pct ?? 4}% guardrail)`;
  }
  if (a.agent_type === "page_watcher") {
    return `Monitoring ${cfg.url || "configured URL"} for live diffs`;
  }
  if (a.agent_type === "opportunity_radar" || a.agent_type === "treetino_scout") {
    const cs = (cfg.countries || ["CZ", "DE", "AT"]).join(", ");
    const kws = (cfg.keywords || ["solar", "wind"]).join(", ");
    return `Scanning EU TED tenders in ${cs} (${kws})`;
  }
  if (a.agent_type === "telegram_triage") {
    return "Watching forwarded VIPs & group mentions on Telegram";
  }
  if (a.agent_type === "webhook_bridge") {
    return cfg.webhook_url ? `Triggers ${cfg.webhook_url}` : "Outbound webhook automation on tap";
  }
  const topics = (cfg.topics || []).join(", ");
  const feeds = (cfg.feeds || []).length ? `${cfg.feeds.length} custom feed(s)` : "";
  return `Watching ${[topics, feeds].filter(Boolean).join(" · ") || "configured topics"}`;
}

function seatSampleLens(seat: any): { who: string; head: string; ctx: string; gestures: string } {
  const name = seat.display_name || "Helper";
  const t = seat.agent_type || "news_watcher";
  if (t === "telegram_triage") {
    return {
      who: `${name} · 1/3`,
      head: "Client Anna: Move 2pm to 4pm?",
      ctx: "Draft: “4pm works — moving the invite now.”",
      gestures: "TAP SEND · 5S UNDO",
    };
  }
  if (t === "market_guardrail") {
    const first = seat.config?.assets?.[0] || "Bitcoin";
    const pct = seat.config?.alert_pct ?? 4;
    return {
      who: `${name} · GUARDRAIL`,
      head: `${first} moved +${pct + 1.2}%`,
      ctx: `Crossed your ±${pct}% threshold. Stays silent otherwise.`,
      gestures: "TAP SAVE BRIEF",
    };
  }
  if (t === "page_watcher") {
    return {
      who: `${name} · DIFF`,
      head: `${seat.config?.label || "Competitor"} page updated`,
      ctx: "Detected live pricing/copy change. Link ready in Desk.",
      gestures: "TAP SAVE BRIEF",
    };
  }
  if (t === "treetino_scout" || t === "opportunity_radar") {
    return {
      who: `${name} · EU TED`,
      head: "CZ/FVE: Municipal Solar · 420 kWp",
      ctx: "Live TED tender matched · Est. €610k · Bilingual bid ready.",
      gestures: "TAP DRAFT BID",
    };
  }
  return {
    who: `${name} · BRIEF`,
    head: `${seat.config?.topics?.[0] || "Industry"} update`,
    ctx: "Compressed into one glanceable brief with source link.",
    gestures: "TAP SAVE BRIEF",
  };
}

function currentCard(): DecisionCard | null {
  const list = snapshot?.pending_decisions || [];
  if (!list.length) return null;
  if (cardIndex >= list.length) cardIndex = 0;
  if (cardIndex < 0) cardIndex = list.length - 1;
  return list[cardIndex];
}

function activeUndoCard(): DecisionCard | null {
  return snapshot?.pending_undo?.[0] || null;
}

/* ============================================================================
   HARDWARE G2 SYNC
   ============================================================================ */
async function hireFromG2Setup(idx: number): Promise<void> {
  const safeIdx = ((idx % USE_CASES.length) + USE_CASES.length) % USE_CASES.length;
  const uc = USE_CASES[safeIdx];
  const zeroKeyDefaults: Record<string, Record<string, string>> = {
    x_watcher: { handles: "@evenrealities", keywords: "" },
    wallet_watcher: { chain: "ethereum", address: "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045", alert_usd: "250" },
    market_guardrail: { assets: "Bitcoin, Ethereum, NVDA", alert_pct: "4" },
    page_watcher: { url: "https://stripe.com/pricing", label: "Stripe Pricing" },
    telegram_triage: { tone: "concise" },
    webhook_bridge: { webhook_url: "", action_verb: "Trigger" },
  };
  const built = uc.buildPayload(zeroKeyDefaults[uc.id] || {}, uc.defaultName);
  statusNote = `Hiring ${built.display_name} from G2 + R1…`;
  renderApp();
  try {
    const created = await createAgent({
      display_name: built.display_name,
      role: built.role,
      agent_type: built.agent_type,
      instructions: built.instructions,
      action_mode: built.action_mode,
      heartbeat_sec: built.heartbeat_sec,
      daily_action_limit: built.daily_action_limit,
      keywords: built.keywords,
      config: built.config,
    });
    await updateWorkspace({ onboarded: true });
    await triggerHeartbeat(created.agent.codename);
    statusNote = `Hired ${built.display_name} via G2 + R1 — live.`;
    showNotice(`Hired ${built.display_name} hands-free from G2 + R1 Ring.`);
    await refreshState();
  } catch (err: any) {
    statusNote = "";
    showNotice(err?.message || "Could not hire from G2 setup.", true);
    renderApp();
  }
}

async function syncHardwareG2(): Promise<void> {
  if (!g2.bridge || !snapshot) return;
  const inSetup = g2SetupMode || snapshot.agents.length === 0;
  if (inSetup) {
    const idx = ((g2SetupIdx % USE_CASES.length) + USE_CASES.length) % USE_CASES.length;
    const uc = USE_CASES[idx];
    await g2.render({
      signature: `SETUP:${idx}:${voiceRecording ? 1 : 0}:${snapshot.agents.length}`,
      eyebrow: voiceRecording ? "VOICE · SPEAK ROLE" : `G2 SETUP · ${idx + 1}/${USE_CASES.length} · R1 RING`,
      clock: clockStr(),
      headline: voiceRecording ? "Listening…" : `Hire: ${uc.title}`,
      context: voiceRecording ? "Say e.g. 'Watch my X @handle' or 'Watch Bitcoin 5%'." : statusNote || uc.tagline,
      statusNote,
      actions: [`Hire ${uc.shortTitle}`, "Voice Hire", "Done"],
      focusMode: false,
    });
    return;
  }
  const focus = Boolean(snapshot.workspace?.focus_mode);
  const undo = activeUndoCard();
  const card = currentCard();

  const eyebrow = voiceRecording
    ? "VOICE · SPEAK NOW"
    : undo
      ? "SENDING · 2× UNDO"
      : card
        ? `${card.agent_name || card.agent_codename} · ${cardIndex + 1}/${snapshot.pending_decisions.length}`
        : focus
          ? "FOCUS MODE"
          : "HEADS-UP CEO";

  const headline = voiceRecording
    ? "Listening…"
    : undo
      ? undo.headline
      : card
        ? card.headline
        : focus
          ? "Lens silenced."
          : "All clear.";

  const context = voiceRecording
    ? "Release temple to send command."
    : undo
      ? "Double-tap to cancel before execution."
      : card
        ? (card.hud_lines || []).slice(0, 2).join(" · ") || card.full_detail.slice(0, 88)
        : "Quiet until an agent crosses a guardrail.";

  const actions = card
    ? [card.action_verb || "Approve", "Speak", "Dismiss"]
    : ["Check Team", "Speak", "Focus"];

  await g2.render({
    signature: `${voiceRecording ? "V" : "B"}:${undo?.id ?? card?.id ?? 0}:${focus ? 1 : 0}`,
    eyebrow,
    clock: clockStr(),
    headline,
    context,
    statusNote,
    actions,
    focusMode: focus,
  });
}

/* ============================================================================
   ONBOARDING RENDERER (PREPARED USE CASES + STRUCTURED CONNECTOR FORMS)
   ============================================================================ */
function renderConnectorFieldsHtml(
  fields: ConnectorField[],
  prefix: string,
  values: Record<string, string>
): string {
  return fields
    .map((f) => {
      const id = `${prefix}-${f.key}`;
      const val = values[f.key] !== undefined ? values[f.key] : (f.defaultValue || "");
      const cls = f.half ? "field half" : "field";
      const hintHtml = f.hint ? `<span class="hint">${esc(f.hint)}</span>` : "";
      if (f.type === "select" && f.options) {
        const opts = f.options
          .map((o) => `<option value="${esc(o.value)}" ${o.value === val ? "selected" : ""}>${esc(o.label)}</option>`)
          .join("");
        return `<div class="${cls}"><label for="${id}">${esc(f.label)}</label>${hintHtml}<select id="${id}" data-uc-field="${esc(f.key)}">${opts}</select></div>`;
      }
      if (f.type === "password") {
        return `<div class="${cls}"><label for="${id}">${esc(f.label)}</label>${hintHtml}<div class="pw-wrap"><input id="${id}" type="password" autocomplete="off" spellcheck="false" data-uc-field="${esc(f.key)}" value="${esc(val)}" placeholder="${esc(f.placeholder || "")}" /><button type="button" class="pw-toggle" data-pw-for="${id}">Show</button></div></div>`;
      }
      const req = f.required ? "required" : "";
      const step = f.type === "number" ? 'step="any"' : "";
      return `<div class="${cls}"><label for="${id}">${esc(f.label)}</label>${hintHtml}<input id="${id}" type="${f.type}" ${step} ${req} data-uc-field="${esc(f.key)}" value="${esc(val)}" placeholder="${esc(f.placeholder || "")}" /></div>`;
    })
    .join("");
}

function updateOnboardingPreview(): void {
  const setTxt = (id: string, val: string) => {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  };
  const uc = selectedUseCaseId ? getUseCase(selectedUseCaseId) : undefined;
  if (!uc) {
    setTxt("visor-right-label", "EVEN REALITIES G2 · STANDBY");
    setTxt("visor-right-who", `${queuedCustomRoles.length} roles queued`);
    setTxt("visor-right-prio", clockStr());
    setTxt("visor-right-head", "Boardroom standing by.");
    setTxt(
      "visor-right-ctx",
      queuedCustomRoles.length
        ? `${queuedCustomRoles.map((r) => r.display_name).join(", ")} ready to hire.`
        : "Select any connector on the left to configure and preview how it surfaces on your G2 lens."
    );
    setTxt("visor-right-gestures", "STANDBY · QUIET");
    setTxt(
      "preview-caption",
      "Nothing is active yet. Pick a connector (X, Crypto Wallet, Markets, Web Diff, Telegram, or Webhook) to enter your details and preview the G2 card live."
    );
    return;
  }
  const p = uc.buildPreview(ucFormValues);
  setTxt("visor-right-label", `LIVE G2 PREVIEW · ${uc.shortTitle.toUpperCase()}`);
  setTxt("visor-right-who", p.who);
  setTxt("visor-right-prio", clockStr());
  setTxt("visor-right-head", p.head);
  setTxt("visor-right-ctx", p.ctx);
  setTxt("visor-right-gestures", p.gestures);
  setTxt("preview-caption", `Preview updates live as you configure ${uc.title}. Nothing runs until you click Hire.`);
}

function renderOnboarding(): void {
  const gridEl = document.getElementById("uc-grid");
  const cfgHost = document.getElementById("uc-config-host");
  const chipsEl = document.getElementById("uc-queued-chips");
  const countEl = document.getElementById("onb-queued-count");
  const launchBtn = document.getElementById("btn-launch-org") as HTMLButtonElement | null;
  if (!gridEl || !cfgHost) return;

  if (countEl) {
    countEl.textContent = `${queuedCustomRoles.length} role${queuedCustomRoles.length === 1 ? "" : "s"} queued`;
  }
  if (chipsEl) {
    chipsEl.innerHTML = queuedCustomRoles
      .map(
        (r, i) => `
        <span class="queued-chip">
          <span>${esc(r.display_name)} · ${esc(r.role)}</span>
          <button type="button" data-remove-queued="${i}" aria-label="Remove ${esc(r.display_name)}">✕</button>
        </span>`
      )
      .join("");
  }
  if (launchBtn) {
    launchBtn.style.display = queuedCustomRoles.length > 0 ? "" : "none";
    launchBtn.textContent = `Hire ${queuedCustomRoles.length} queued role${queuedCustomRoles.length === 1 ? "" : "s"} →`;
  }

  gridEl.innerHTML = USE_CASES.map(
    (uc) => `
    <button type="button" class="uc-card ${selectedUseCaseId === uc.id ? "active" : ""}" data-usecase="${esc(uc.id)}">
      <div class="uc-card-top">
        <span class="uc-title">${esc(uc.shortTitle)}</span>
        <span class="uc-badge">${esc(uc.authBadge)}</span>
      </div>
      <div class="uc-desc">${esc(uc.tagline)}</div>
    </button>
  `
  ).join("");

  const activeUc = selectedUseCaseId ? getUseCase(selectedUseCaseId) : undefined;
  if (!activeUc) {
    cfgHost.innerHTML = "";
    updateOnboardingPreview();
    return;
  }

  cfgHost.innerHTML = `
    <form id="uc-config-form" class="uc-config-box" novalidate>
      <div class="uc-config-head">
        <div>
          <h2>Configure ${esc(activeUc.title)}</h2>
          <p>${esc(activeUc.tagline)}</p>
        </div>
        <button type="button" class="sm ghost" id="btn-uc-close" aria-label="Close configurator">✕</button>
      </div>
      <div class="uc-fields-grid">
        <div class="field">
          <label for="onb-uc-name">Employee name</label>
          <input id="onb-uc-name" type="text" maxlength="32" value="${esc(ucCustomName || activeUc.defaultName)}" placeholder="${esc(activeUc.defaultName)}" />
        </div>
        ${renderConnectorFieldsHtml(activeUc.fields, "onb-uc", ucFormValues)}
      </div>
      <div class="uc-security-note">${esc(activeUc.securityNote)}</div>
      <div class="uc-config-actions">
        <button type="button" class="sm" id="btn-uc-queue">+ Queue &amp; add another</button>
        <button type="submit" class="em-primary">Hire ${esc(ucCustomName || activeUc.defaultName)} &amp; enter boardroom →</button>
      </div>
    </form>
  `;
  updateOnboardingPreview();
}

/* ============================================================================
   SETTINGS MODAL SYNC
   ============================================================================ */
function syncSettingsModal(): void {
  if (!snapshot) return;
  const ws = snapshot.workspace;
  const dotTg = document.getElementById("dot-tg");
  const txtTg = document.getElementById("txt-tg");
  if (dotTg) {
    dotTg.classList.toggle("off", !snapshot.telegram_live);
  }
  if (txtTg) txtTg.textContent = snapshot.telegram_live ? "Live" : "Offline";

  const deeplinkArea = document.getElementById("tg-deeplink-area");
  if (deeplinkArea) {
    if (wsInfo?.platform_bot_ready && wsInfo.telegram_pair_url) {
      deeplinkArea.innerHTML = `
        <a class="btn sm em-primary" href="${esc(wsInfo.telegram_pair_url)}" target="_blank" rel="noopener">
          Connect @${esc(wsInfo.telegram_bot_username || "bot")} in 2 taps ↗
        </a>
        <span class="muted-xs mono">Code: ${esc(ws.pairing_code)}</span>
      `;
    } else {
      deeplinkArea.innerHTML = `<span class="muted-xs">Set TELEGRAM_BOT_TOKEN in .env (or use custom bot below) to enable 2-tap pairing.</span>`;
    }
  }

  const qs = document.getElementById("quiet-start") as HTMLInputElement | null;
  const qe = document.getElementById("quiet-end") as HTMLInputElement | null;
  if (qs && ws.quiet_start) qs.value = ws.quiet_start;
  if (qe && ws.quiet_end) qe.value = ws.quiet_end;

  const wh = document.getElementById("inbound-webhook-url") as HTMLInputElement | null;
  if (wh) wh.value = `${window.location.origin}/api/v2/webhooks/in/${ws.webhook_token || ""}`;

  const wsMeta = document.getElementById("ws-meta-copy");
  if (wsMeta) wsMeta.textContent = `Workspace ID: ${ws.workspace_id} · Isolated SQLite WAL tenant.`;
}

/* ============================================================================
   MAIN RENDER LOOP
   ============================================================================ */
function renderApp(): void {
  const isSignedIn = Boolean(currentUser);
  const showAuthGate = !isSignedIn && !guestDemoMode;

  document.getElementById("auth-screen")?.classList.toggle("show", showAuthGate);

  const roomNav = document.getElementById("room-nav");
  const mobileNav = document.getElementById("mobile-nav");
  const roomHost = document.getElementById("room-host");
  const onbEl = document.getElementById("onboarding");
  const focusPill = document.getElementById("btn-focus-pill");
  const connPill = document.getElementById("btn-conn-pill");
  const settingsBtn = document.getElementById("btn-open-settings");
  const profilePill = document.getElementById("btn-profile-pill");
  const signinBtn = document.getElementById("btn-header-signin");

  if (showAuthGate) {
    live3d.stop();
    roomNav?.classList.remove("show");
    mobileNav?.classList.remove("show");
    roomHost?.classList.remove("show");
    onbEl?.classList.remove("show");
    if (focusPill) focusPill.style.display = "none";
    if (connPill) connPill.style.display = "none";
    if (settingsBtn) settingsBtn.style.display = "none";
    if (profilePill) profilePill.style.display = "none";
    if (signinBtn) signinBtn.style.display = "none";
    return;
  }

  // Profile / Sign-in header controls
  if (isSignedIn && currentUser) {
    if (profilePill) profilePill.style.display = "";
    if (signinBtn) signinBtn.style.display = "none";
    const av = document.getElementById("hdr-avatar");
    const un = document.getElementById("hdr-username");
    if (av) {
      av.textContent = userInitials(currentUser.full_name);
      av.style.background = "rgba(52, 211, 153, 0.14)";
      av.style.color = "#5ef2a0";
      av.style.border = "1px solid rgba(52, 211, 153, 0.32)";
    }
    if (un) un.textContent = currentUser.full_name;
  } else {
    if (profilePill) profilePill.style.display = "none";
    if (signinBtn) signinBtn.style.display = "";
  }

  const snap = snapshot;
  if (!snap) return;

  // 5-second Undo floating pill
  const undo = activeUndoCard();
  const undoBanner = document.getElementById("banner-undo");
  const undoText = document.getElementById("undo-text");
  if (undoBanner && undoText) {
    undoBanner.classList.toggle("show", Boolean(undo));
    if (undo) {
      const secs = undo.undo_until
        ? Math.max(0, Math.ceil((new Date(undo.undo_until).getTime() - Date.now()) / 1000))
        : 5;
      undoText.textContent = `${undo.action_verb || "Executing"} “${undo.headline}” in ${secs}s…`;
    }
  }

  const needsOnboarding = !g2SetupMode && (forceOnboarding || (snap.agents.length === 0 && !snap.workspace.onboarded));

  roomNav?.classList.toggle("show", !needsOnboarding);
  mobileNav?.classList.toggle("show", !needsOnboarding);
  onbEl?.classList.toggle("show", needsOnboarding);
  roomHost?.classList.toggle("show", !needsOnboarding);

  if (focusPill) {
    focusPill.style.display = needsOnboarding ? "none" : "";
    focusPill.textContent = snap.workspace.focus_mode ? "Focus · On" : "Focus · Off";
    focusPill.classList.toggle("focus-on", Boolean(snap.workspace.focus_mode));
  }
  if (connPill) {
    connPill.style.display = needsOnboarding ? "none" : "";
    const cd = document.getElementById("conn-dot");
    const ct = document.getElementById("conn-txt");
    if (g2.bridge) {
      if (cd) {
        cd.classList.toggle("off", !g2.isWearing);
        cd.classList.toggle("warn", !g2.isWearing);
      }
      if (ct) ct.textContent = g2.isWearing ? "G2 Live" : "G2 In Case";
    } else {
      if (cd) cd.classList.toggle("off", !snap.telegram_live);
      if (ct) ct.textContent = snap.telegram_live ? "Telegram Live" : "Telegram";
    }
  }
  if (settingsBtn) settingsBtn.style.display = needsOnboarding ? "none" : "";

  // Update active nav indicators
  document.querySelectorAll<HTMLButtonElement>("[data-room]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.room === activeRoom);
  });
  document.getElementById("desk-dot")?.classList.toggle("show", (snap.pending_decisions || []).length > 0);

  if (needsOnboarding) {
    live3d.stop();
    renderOnboarding();
    syncHardwareG2().catch(() => {});
    return;
  }

  if (selectedAgentIdx >= snap.agents.length) selectedAgentIdx = -1;

  const roomCtx = {
    snap,
    user: currentUser,
    room: activeRoom,
    deskTab: activeDeskTab,
    draftFilter: activeDraftFilter,
    selectedAgentIdx,
    cardIdx: cardIndex,
    voiceRecording,
    statusNote,
    clock: clockStr(),
    g2SetupMode,
    g2SetupIdx,
    describeWatching,
  };

  if (roomHost) {
    if (activeRoom === "boardroom") {
      roomHost.innerHTML = renderBoardroom(roomCtx);
    } else if (activeRoom === "desk") {
      roomHost.innerHTML = renderDesk(roomCtx);
    } else {
      roomHost.innerHTML = renderOptics(roomCtx);
    }
  }

  const states3d = buildRoom3DStates(roomCtx);
  live3d.update(
    activeRoom === "boardroom" ? states3d.swarm : null,
    activeRoom === "optics" ? states3d.optics : null,
    (idx) => {
      selectedAgentIdx = idx;
      renderApp();
    }
  );

  syncSettingsModal();
  syncHardwareG2().catch(() => {});
}

/* ============================================================================
   DATA & WEBSOCKET LIFECYCLE
   ============================================================================ */
async function refreshState(): Promise<void> {
  try {
    snapshot = await fetchHudState();
    renderApp();
  } catch (err: any) {
    showNotice(err?.message || "Failed to refresh state.", true);
  }
}

function connectSocket(): void {
  socketHandle?.close();
  socketHandle = connectHudSocket(
    (snap) => {
      snapshot = snap;
      renderApp();
    },
    () => {}
  );
}

/* ============================================================================
   VOICE CAPTURE (16kHz PCM on G2 + Browser Mic Fallback)
   ============================================================================ */
async function startVoice(): Promise<void> {
  if (voiceRecording) return;
  voiceRecording = true;
  recorder.reset();
  statusNote = "Listening…";
  renderApp();
  try {
    const startedOnG2 = await g2.startGlassesMic();
    if (!startedOnG2) {
      await recorder.startBrowserMic();
    }
  } catch (err: any) {
    voiceRecording = false;
    statusNote = "";
    showNotice(err?.message || "Microphone permission denied.", true);
    renderApp();
  }
}

async function finishVoice(): Promise<void> {
  if (!voiceRecording) return;
  voiceRecording = false;
  statusNote = "Routing voice…";
  renderApp();
  try {
    await g2.stopGlassesMic();
    await recorder.stopBrowserMic();
    if (recorder.byteLength === 0) {
      statusNote = "";
      showNotice("No audio captured. Hold slightly longer to speak.", true);
      renderApp();
      return;
    }
    const wav = recorder.toWavBlob(16000);
    const card = currentCard();
    const res = await sendVoicePcm(wav, card?.id);
    statusNote = res.message || res.transcript || "Done.";
    showNotice(res.transcript ? `Heard: “${res.transcript}” — ${res.message || "Done."}` : res.message || "Done.");
    await refreshState();
  } catch (err: any) {
    statusNote = "";
    showNotice(err?.message || "Voice command failed.", true);
    renderApp();
  }
}

/* ============================================================================
   HARDWARE GESTURE CALLBACKS
   ============================================================================ */
async function onG2Tap(): Promise<void> {
  if (g2SetupMode || (snapshot && snapshot.agents.length === 0)) {
    await hireFromG2Setup(g2SetupIdx);
    return;
  }
  const card = currentCard();
  if (!card) {
    await syncActiveAgents();
    await refreshState();
    return;
  }
  const res = await resolveDecision(card.id, "APPROVED", "G2_GLASSES");
  statusNote = res.decision.status === "PENDING_UNDO" ? "Sending in 5s · 2× Undo" : res.decision.resolution_note || "Approved.";
  await refreshState();
}

async function onG2DoubleTap(): Promise<void> {
  if (voiceRecording) {
    voiceRecording = false;
    await g2.stopGlassesMic();
    statusNote = "Cancelled.";
    renderApp();
    return;
  }
  if (g2SetupMode) {
    g2SetupMode = false;
    statusNote = "G2 setup complete.";
    renderApp();
    return;
  }
  const undo = activeUndoCard();
  if (undo) {
    await undoDecision(undo.id, "G2_GLASSES");
    statusNote = "Undone.";
    await refreshState();
    return;
  }
  const card = currentCard();
  if (card) {
    await resolveDecision(card.id, "REJECTED", "G2_GLASSES");
    statusNote = "Dismissed.";
    await refreshState();
  }
}

async function onG2Switch(delta: number): Promise<void> {
  if (g2SetupMode || (snapshot && snapshot.agents.length === 0)) {
    g2SetupIdx = (g2SetupIdx + delta + USE_CASES.length) % USE_CASES.length;
    statusNote = "";
    renderApp();
    return;
  }
  const total = snapshot?.pending_decisions?.length || 0;
  if (!total) return;
  cardIndex = (cardIndex + delta + total) % total;
  renderApp();
}

async function onG2Menu(itemId: number): Promise<void> {
  if (itemId === G2_MENU_IDS.FOCUS_MODE) await toggleFocusMode();
  else if (itemId === G2_MENU_IDS.CHECK_TEAM) await syncActiveAgents();
  else if (itemId === G2_MENU_IDS.UNDO_LAST) await undoDecision(undefined, "G2_GLASSES");
  else if (itemId === G2_MENU_IDS.SNOOZE_1H) await toggleFocusMode(true, 60);
  await refreshState();
}

/* ============================================================================
   MODAL HELPERS (HIRE, EDIT, PROFILE, SETTINGS)
   ============================================================================ */
function updateHireDynamicFields(prefillValues?: Record<string, string>): void {
  const typeEl = document.getElementById("hire-type") as HTMLSelectElement | null;
  const connHost = document.getElementById("hire-connector-fields");
  const watchLabel = document.getElementById("hire-watch-label");
  const watchHint = document.getElementById("hire-watch-hint");
  const watchInp = document.getElementById("hire-watch") as HTMLInputElement | null;
  const dynField = document.getElementById("hire-dynamic-field");
  const threshField = document.getElementById("hire-threshold-field");
  const modeSel = document.getElementById("hire-mode") as HTMLSelectElement | null;
  const limitInp = document.getElementById("hire-limit") as HTMLInputElement | null;
  const nameInp = document.getElementById("hire-name") as HTMLInputElement | null;
  if (!typeEl) return;

  const t = typeEl.value;
  const uc = getUseCase(t);

  if (uc && connHost) {
    connHost.style.display = "grid";
    connHost.innerHTML =
      renderConnectorFieldsHtml(uc.fields, "hire-uc", prefillValues || {}) +
      `<div class="field"><div class="uc-security-note" style="margin-top:0;">${esc(uc.securityNote)}</div></div>`;
    if (dynField) dynField.style.display = "none";
    if (threshField) threshField.style.display = "none";
    if (modeSel) modeSel.value = uc.defaultMode;
    if (limitInp) limitInp.value = String(uc.defaultLimit);
    if (nameInp && !nameInp.value.trim()) nameInp.placeholder = uc.defaultName;
    return;
  }

  if (connHost) {
    connHost.style.display = "none";
    connHost.innerHTML = "";
  }
  if (dynField) dynField.style.display = "";
  if (threshField) threshField.style.display = "none";

  if (t === "opportunity_radar" || t === "treetino_scout") {
    if (watchLabel) watchLabel.textContent = "EU countries & keywords";
    if (watchHint) watchHint.textContent = "Comma-separated countries (CZ, DE, AT, NL, PL)";
    if (watchInp) watchInp.placeholder = "CZ, DE, AT";
    if (modeSel) modeSel.value = "DRAFT";
  } else {
    if (watchLabel) watchLabel.textContent = "Topics or RSS URLs";
    if (watchHint) watchHint.textContent = "Comma-separated";
    if (watchInp) watchInp.placeholder = "AI wearables, Stripe billing";
    if (modeSel) modeSel.value = "SAVE";
  }
}

function openHireModal(): void {
  const dlg = document.getElementById("dlg-hire") as HTMLDialogElement | null;
  (document.getElementById("hire-form") as HTMLFormElement | null)?.reset();
  (document.getElementById("hire-goal-form") as HTMLFormElement | null)?.reset();
  updateHireDynamicFields();
  dlg?.showModal();
}

function openEditModal(codename: string): void {
  const ag = snapshot?.agents.find((a) => a.codename === codename);
  if (!ag) return;
  const dlg = document.getElementById("dlg-edit") as HTMLDialogElement | null;
  (document.getElementById("edit-codename") as HTMLInputElement).value = ag.codename;
  (document.getElementById("edit-name") as HTMLInputElement).value = ag.display_name;
  (document.getElementById("edit-role") as HTMLInputElement).value = ag.role;
  (document.getElementById("edit-mode") as HTMLSelectElement).value = ag.action_mode;
  (document.getElementById("edit-limit") as HTMLInputElement).value = String(ag.daily_action_limit);
  const editHb = document.getElementById("edit-heartbeat") as HTMLSelectElement | null;
  if (editHb) {
    const allowed = [300, 900, 1800, 3600];
    const nearest = allowed.reduce((a, b) => (Math.abs(b - ag.heartbeat_sec) < Math.abs(a - ag.heartbeat_sec) ? b : a), 900);
    editHb.value = String(nearest);
  }

  const cfg = ag.config || {};
  const watchEl = document.getElementById("edit-watch") as HTMLInputElement;
  const threshField = document.getElementById("edit-threshold-field");
  const threshInp = document.getElementById("edit-threshold") as HTMLInputElement;

  if (ag.agent_type === "market_guardrail") {
    watchEl.value = (cfg.assets || []).join(", ");
    if (threshField) threshField.style.display = "";
    threshInp.value = String(cfg.alert_pct ?? 4);
  } else if (ag.agent_type === "page_watcher") {
    watchEl.value = cfg.url || "";
    if (threshField) threshField.style.display = "none";
  } else if (ag.agent_type === "webhook_bridge") {
    watchEl.value = cfg.webhook_url || "";
    if (threshField) threshField.style.display = "none";
  } else if (ag.agent_type === "opportunity_radar" || ag.agent_type === "treetino_scout") {
    watchEl.value = (cfg.countries || ["CZ", "DE", "AT"]).join(", ");
    if (threshField) threshField.style.display = "none";
  } else {
    watchEl.value = [...(cfg.topics || []), ...(cfg.feeds || [])].join(", ");
    if (threshField) threshField.style.display = "none";
  }

  dlg?.showModal();
}

function openProfileModal(): void {
  if (!currentUser) return;
  const dlg = document.getElementById("dlg-profile") as HTMLDialogElement | null;
  (document.getElementById("prof-name") as HTMLInputElement).value = currentUser.full_name || "";
  (document.getElementById("prof-role") as HTMLInputElement).value = currentUser.role_title || "";
  (document.getElementById("prof-bio") as HTMLTextAreaElement).value = currentUser.bio_context || "";
  selectedAvatarColor = currentUser.avatar_color || "#34d399";
  document.querySelectorAll<HTMLButtonElement>("#profile-swatches .swatch").forEach((b) => {
    b.classList.toggle("active", b.dataset.color === selectedAvatarColor);
  });
  dlg?.showModal();
}

/* ============================================================================
   EVENT WIRING
   ============================================================================ */
function bindEvents(): void {
  // Header & Mobile Room Navigation
  document.getElementById("btn-brand-home")?.addEventListener("click", () => {
    activeRoom = "boardroom";
    selectedAgentIdx = -1;
    renderApp();
  });

  document.querySelectorAll<HTMLButtonElement>("[data-room]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeRoom = (btn.dataset.room as RoomId) || "boardroom";
      renderApp();
    });
  });

  // Global Cmd/Ctrl+K -> Focus Boardroom Command Pill
  window.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      const inp = document.getElementById("boardroom-cmd-input") as HTMLInputElement | null;
      if (inp) {
        e.preventDefault();
        inp.focus();
      }
    }
  });

  // Header Pills
  document.getElementById("btn-focus-pill")?.addEventListener("click", async () => {
    await toggleFocusMode();
    await refreshState();
  });
  document.getElementById("btn-conn-pill")?.addEventListener("click", () => {
    (document.getElementById("dlg-settings") as HTMLDialogElement | null)?.showModal();
  });
  document.getElementById("btn-open-settings")?.addEventListener("click", () => {
    (document.getElementById("dlg-settings") as HTMLDialogElement | null)?.showModal();
  });
  document.getElementById("btn-close-settings")?.addEventListener("click", () => {
    (document.getElementById("dlg-settings") as HTMLDialogElement | null)?.close();
  });
  document.getElementById("btn-profile-pill")?.addEventListener("click", openProfileModal);
  document.getElementById("btn-header-signin")?.addEventListener("click", () => {
    guestDemoMode = false;
    renderApp();
  });

  // Floating Banners
  document.getElementById("btn-banner-close")?.addEventListener("click", hideNotice);
  document.getElementById("btn-banner-undo")?.addEventListener("click", async () => {
    const undo = activeUndoCard();
    try {
      await undoDecision(undo?.id, "WEB_HQ");
      showNotice("Cancelled before execution.");
      await refreshState();
    } catch {
      showNotice("Already completed.", true);
    }
  });

  // Auth Screen
  const tabSu = document.getElementById("tab-auth-signup");
  const tabLi = document.getElementById("tab-auth-login");
  const suForm = document.getElementById("signup-form") as HTMLFormElement | null;
  const liForm = document.getElementById("login-form") as HTMLFormElement | null;

  tabSu?.addEventListener("click", () => {
    tabSu.classList.add("active");
    tabLi?.classList.remove("active");
    if (suForm) suForm.style.display = "";
    if (liForm) liForm.style.display = "none";
    showAuthError("");
  });
  tabLi?.addEventListener("click", () => {
    tabLi.classList.add("active");
    tabSu?.classList.remove("active");
    if (suForm) suForm.style.display = "none";
    if (liForm) liForm.style.display = "";
    showAuthError("");
  });

  document.addEventListener("click", (e) => {
    const btn = (e.target as HTMLElement).closest<HTMLButtonElement>(".pw-toggle[data-pw-for]");
    if (!btn) return;
    const inp = document.getElementById(btn.dataset.pwFor || "") as HTMLInputElement | null;
    if (!inp) return;
    const show = inp.type === "password";
    inp.type = show ? "text" : "password";
    btn.textContent = show ? "Hide" : "Show";
  });

  suForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    showAuthError("");
    if (!suForm.checkValidity()) {
      suForm.reportValidity();
      return;
    }
    try {
      const res = await signupAccount({
        full_name: (document.getElementById("su-name") as HTMLInputElement).value.trim(),
        email: (document.getElementById("su-email") as HTMLInputElement).value.trim(),
        password: (document.getElementById("su-password") as HTMLInputElement).value,
        role_title: (document.getElementById("su-role") as HTMLInputElement).value.trim(),
      });
      currentUser = res.user;
      guestDemoMode = false;
      setWorkspaceId(res.user.workspace_id);
      wsInfo = await fetchWorkspaceInfo();
      snapshot = res.hud;
      connectSocket();
      renderApp();
    } catch (err: any) {
      showAuthError(err?.message || "Could not create profile.");
    }
  });

  liForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    showAuthError("");
    if (!liForm.checkValidity()) {
      liForm.reportValidity();
      return;
    }
    try {
      const res = await loginAccount({
        email: (document.getElementById("li-email") as HTMLInputElement).value.trim(),
        password: (document.getElementById("li-password") as HTMLInputElement).value,
      });
      currentUser = res.user;
      guestDemoMode = false;
      setWorkspaceId(res.user.workspace_id);
      wsInfo = await fetchWorkspaceInfo();
      snapshot = res.hud;
      connectSocket();
      renderApp();
    } catch (err: any) {
      showAuthError(err?.message || "Incorrect email or password.");
    }
  });

  document.getElementById("btn-guest-demo")?.addEventListener("click", async () => {
    guestDemoMode = true;
    setWorkspaceId("default");
    wsInfo = await fetchWorkspaceInfo();
    snapshot = await fetchHudState();
    connectSocket();
    renderApp();
  });

  // Onboarding Controls (Prepared Use Cases & Structured Configurator)
  const commitQueuedRoles = async (roles: typeof queuedCustomRoles) => {
    for (const r of roles) {
      if (r.telegramCredentials) {
        try {
          await saveCustomTelegram(r.telegramCredentials.bot_token, r.telegramCredentials.chat_id);
        } catch (err: any) {
          showNotice(`Telegram bot note: ${err?.message || "check token in Settings"}`, true);
        }
      }
      await createAgent({
        display_name: r.display_name,
        role: r.role,
        agent_type: r.agent_type,
        instructions: r.instructions,
        action_mode: r.action_mode,
        heartbeat_sec: r.heartbeat_sec,
        daily_action_limit: r.daily_action_limit,
        keywords: r.keywords,
        config: r.config,
      });
    }
    await updateWorkspace({ onboarded: true });
    queuedCustomRoles = [];
    selectedUseCaseId = null;
    ucFormValues = {};
    ucCustomName = "";
    forceOnboarding = false;
    await syncActiveAgents();
    await refreshState();
  };

  document.getElementById("uc-grid")?.addEventListener("click", (e) => {
    const card = (e.target as HTMLElement).closest<HTMLButtonElement>("[data-usecase]");
    if (!card?.dataset.usecase) return;
    const id = card.dataset.usecase as ConnectorId;
    if (selectedUseCaseId === id) {
      selectedUseCaseId = null;
      ucFormValues = {};
      ucCustomName = "";
    } else {
      selectedUseCaseId = id;
      const uc = getUseCase(id);
      ucFormValues = {};
      ucCustomName = uc?.defaultName || "";
      for (const f of uc?.fields || []) {
        if (f.defaultValue !== undefined) ucFormValues[f.key] = f.defaultValue;
      }
    }
    renderOnboarding();
  });

  document.getElementById("uc-queued-chips")?.addEventListener("click", (e) => {
    const btn = (e.target as HTMLElement).closest<HTMLButtonElement>("[data-remove-queued]");
    if (!btn) return;
    const idx = Number(btn.dataset.removeQueued);
    if (!Number.isNaN(idx)) {
      queuedCustomRoles.splice(idx, 1);
      renderOnboarding();
    }
  });

  const ucConfigHost = document.getElementById("uc-config-host");
  ucConfigHost?.addEventListener("input", (e) => {
    const el = e.target as HTMLInputElement | HTMLSelectElement;
    if (el.id === "onb-uc-name") {
      ucCustomName = el.value;
      return;
    }
    const key = el.dataset.ucField;
    if (key) {
      ucFormValues[key] = el.value;
      updateOnboardingPreview();
    }
  });
  ucConfigHost?.addEventListener("change", (e) => {
    const el = e.target as HTMLInputElement | HTMLSelectElement;
    const key = el.dataset.ucField;
    if (key) {
      ucFormValues[key] = el.value;
      updateOnboardingPreview();
    }
  });
  ucConfigHost?.addEventListener("click", (e) => {
    const target = e.target as HTMLElement;
    if (target.closest("#btn-uc-close")) {
      selectedUseCaseId = null;
      ucFormValues = {};
      ucCustomName = "";
      renderOnboarding();
      return;
    }
    if (target.closest("#btn-uc-queue")) {
      const form = document.getElementById("uc-config-form") as HTMLFormElement | null;
      if (form && !form.checkValidity()) {
        form.reportValidity();
        return;
      }
      const uc = selectedUseCaseId ? getUseCase(selectedUseCaseId) : undefined;
      if (!uc) return;
      const payload = uc.buildPayload(ucFormValues, ucCustomName || uc.defaultName);
      queuedCustomRoles.push(payload);
      selectedUseCaseId = null;
      ucFormValues = {};
      ucCustomName = "";
      renderOnboarding();
      showNotice(`Queued ${payload.display_name}. Add another connector or click Hire queued roles.`);
    }
  });
  ucConfigHost?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target as HTMLFormElement;
    if (!form.checkValidity()) {
      form.reportValidity();
      return;
    }
    const uc = selectedUseCaseId ? getUseCase(selectedUseCaseId) : undefined;
    if (!uc) return;
    try {
      const payload = uc.buildPayload(ucFormValues, ucCustomName || uc.defaultName);
      const allRoles = [...queuedCustomRoles, payload];
      await commitQueuedRoles(allRoles);
      showNotice(`Hired ${allRoles.length} role${allRoles.length === 1 ? "" : "s"} — heartbeats active.`);
    } catch (err: any) {
      showNotice(err?.message || "Could not hire role.", true);
    }
  });

  document.getElementById("btn-launch-org")?.addEventListener("click", async () => {
    if (!queuedCustomRoles.length) return;
    try {
      const count = queuedCustomRoles.length;
      await commitQueuedRoles([...queuedCustomRoles]);
      showNotice(`Hired ${count} role${count === 1 ? "" : "s"} — heartbeats active.`);
    } catch (err: any) {
      showNotice(err?.message || "Could not launch company.", true);
    }
  });

  document.getElementById("btn-g2-only-demo")?.addEventListener("click", () => {
    forceOnboarding = false;
    activeRoom = "optics";
    g2SetupMode = true;
    g2SetupIdx = 0;
    statusNote = "Hands-free G2 + R1 Ring setup active — scroll R1, tap to hire, or hold Speak.";
    renderApp();
  });

  document.getElementById("btn-start-empty")?.addEventListener("click", async () => {
    try {
      await updateWorkspace({ onboarded: true });
      forceOnboarding = false;
      await refreshState();
      showNotice("Started with an empty boardroom. Hire your first employee anytime.");
    } catch (err: any) {
      showNotice(err?.message || "Could not start empty workspace.", true);
    }
  });

  document.getElementById("goal-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const inp = document.getElementById("goal-input") as HTMLInputElement;
    const goal = inp.value.trim();
    if (!goal) return;
    try {
      const res = await proposeAgents(goal);
      const p = (res.proposals || [])[0];
      if (!p) {
        showNotice("Pick a connector above or describe what you want watched.", true);
        return;
      }
      const matchedUc = getUseCase(p.agent_type);
      if (matchedUc) {
        selectedUseCaseId = matchedUc.id;
        ucCustomName = p.display_name || matchedUc.defaultName;
        const cfg = p.config || {};
        ucFormValues = {};
        if (matchedUc.id === "x_watcher") {
          ucFormValues.handles = (cfg.handles || []).map((h: string) => `@${String(h).replace(/^@/, "")}`).join(", ");
          ucFormValues.keywords = (cfg.keywords || []).join(", ");
        } else if (matchedUc.id === "wallet_watcher") {
          ucFormValues.chain = cfg.chain || "ethereum";
          ucFormValues.address = cfg.address || "";
          ucFormValues.alert_usd = String(cfg.alert_usd || 250);
        } else if (matchedUc.id === "market_guardrail") {
          ucFormValues.assets = (cfg.assets || []).join(", ");
          ucFormValues.alert_pct = String(cfg.alert_pct || 4);
        } else if (matchedUc.id === "page_watcher") {
          ucFormValues.url = cfg.url || "";
          ucFormValues.label = cfg.label || "";
        } else if (matchedUc.id === "telegram_triage") {
          ucFormValues.tone = cfg.tone || "concise";
        } else if (matchedUc.id === "webhook_bridge") {
          ucFormValues.webhook_url = cfg.webhook_url || "";
          ucFormValues.action_verb = cfg.action_verb || "Trigger";
        }
        renderOnboarding();
        showNotice(`Configured ${matchedUc.title} — add your credentials or details, then click Hire.`);
      } else {
        queuedCustomRoles.push({
          display_name: p.display_name,
          role: p.role,
          agent_type: p.agent_type,
          instructions: p.instructions || goal,
          action_mode: p.action_mode || "SAVE",
          heartbeat_sec: p.heartbeat_sec || 900,
          daily_action_limit: p.daily_action_limit || 8,
          keywords: p.keywords || [],
          config: p.config || {},
        });
        renderOnboarding();
        showNotice(`Queued ${p.display_name} (${p.role}). Click Hire queued roles to launch.`);
      }
    } catch (err: any) {
      showNotice(err?.message || "Could not auto-configure role.", true);
    }
  });

  // Delegated Room Actions (Boardroom · Desk · Optics)
  const roomHost = document.getElementById("room-host");
  roomHost?.addEventListener("click", async (e) => {
    const target = e.target as HTMLElement;

    const goRoom = target.closest<HTMLElement>("[data-go-room]");
    if (goRoom?.dataset.goRoom) {
      activeRoom = goRoom.dataset.goRoom as RoomId;
      if (goRoom.dataset.deskTab) activeDeskTab = goRoom.dataset.deskTab as DeskTab;
      renderApp();
      return;
    }

    const actEl = target.closest<HTMLElement>("[data-act]");
    if (!actEl?.dataset.act) return;
    const act = actEl.dataset.act;

    if (act === "clear-agent") {
      selectedAgentIdx = -1;
      renderApp();
    } else if (act === "select-agent") {
      selectedAgentIdx = Number(actEl.dataset.idx ?? -1);
      renderApp();
    } else if (act === "cycle") {
      await onG2Switch(Number(actEl.dataset.delta || 1));
    } else if (act === "g2-setup-cycle") {
      g2SetupIdx = (g2SetupIdx + Number(actEl.dataset.delta || 1) + USE_CASES.length) % USE_CASES.length;
      statusNote = "";
      renderApp();
    } else if (act === "g2-setup-hire") {
      await hireFromG2Setup(g2SetupIdx);
    } else if (act === "g2-setup-done") {
      g2SetupMode = false;
      statusNote = "";
      if (snapshot && !snapshot.workspace.onboarded) {
        await updateWorkspace({ onboarded: true });
        await refreshState();
      } else {
        renderApp();
      }
      showNotice("Exited G2 hands-free setup — live lens active.");
    } else if (act === "toggle-g2-setup") {
      g2SetupMode = !g2SetupMode;
      statusNote = g2SetupMode ? "G2 + R1 Ring setup active — scroll, tap to hire, or hold Speak." : "";
      renderApp();
    } else if (act === "desk-tab") {
      activeDeskTab = (actEl.dataset.val as DeskTab) || "queue";
      renderApp();
    } else if (act === "draft-filter") {
      activeDraftFilter = (actEl.dataset.val as DraftFilter) || "ALL";
      renderApp();
    } else if (act === "open-hire") {
      openHireModal();
    } else if (act === "edit-agent" && actEl.dataset.code) {
      openEditModal(actEl.dataset.code);
    } else if (act === "toggle-agent" && actEl.dataset.code) {
      await toggleAgent(actEl.dataset.code);
      await refreshState();
    } else if (act === "heartbeat" && actEl.dataset.code) {
      showNotice(`Checking ${actEl.dataset.code}…`);
      const res = await triggerHeartbeat(actEl.dataset.code);
      showNotice(res.summary || `Checked ${actEl.dataset.code}.`);
      await refreshState();
    } else if (act === "sync-all") {
      showNotice("Running active heartbeats…");
      await syncActiveAgents();
      showNotice("All active staff checked.");
      await refreshState();
    } else if (act === "resolve" && actEl.dataset.id) {
      const res = await resolveDecision(
        Number(actEl.dataset.id),
        (actEl.dataset.res as "APPROVED" | "REJECTED") || "APPROVED",
        activeRoom === "optics" ? "G2_GLASSES" : "WEB_HQ"
      );
      showNotice(
        res.decision.status === "PENDING_UNDO"
          ? "Queued — 5 seconds to Undo."
          : res.decision.resolution_note || "Done."
      );
      await refreshState();
    } else if (act === "delegate" && actEl.dataset.id && actEl.dataset.target) {
      await delegateDecision(Number(actEl.dataset.id), actEl.dataset.target, "WEB_HQ");
      showNotice(`Handed off to ${actEl.dataset.target}.`);
      await refreshState();
    } else if (act === "undo-last") {
      try {
        await undoDecision(undefined, "WEB_HQ");
        showNotice("Restored last decision.");
        await refreshState();
      } catch {
        showNotice("Nothing recent to undo.");
      }
    } else if (act === "toggle-focus") {
      await toggleFocusMode();
      await refreshState();
    } else if (act === "snooze-1h") {
      await toggleFocusMode(true, 60);
      showNotice("Snoozed for 1 hour.");
      await refreshState();
    } else if (act === "voice-toggle") {
      if (voiceRecording) await finishVoice();
      else await startVoice();
    } else if (act === "toggle-wearing") {
      const nextWearing = snapshot?.workspace?.glasses_wearing === false;
      await reportDeviceStatus({ is_wearing: nextWearing, is_in_case: !nextWearing, connect_type: "connected" });
      showNotice(
        nextWearing
          ? "Glasses back on — resuming lens."
          : snapshot?.telegram_live
            ? "Glasses in case — routing to Telegram."
            : "Glasses in case — lens paused (connect Telegram to mirror)."
      );
      await refreshState();
    } else if (act === "copy-artifact" && actEl.dataset.id) {
      const art = snapshot?.artifacts.find((a) => a.id === Number(actEl.dataset.id));
      if (art) {
        await navigator.clipboard.writeText(art.content);
        showNotice("Copied to clipboard.");
      }
    } else if (act === "artifact-status" && actEl.dataset.id && actEl.dataset.status) {
      await updateArtifact(Number(actEl.dataset.id), { status: actEl.dataset.status });
      await refreshState();
    }
  });

  roomHost?.addEventListener("submit", async (e) => {
    const form = (e.target as HTMLElement).closest<HTMLFormElement>("#boardroom-cmd-form");
    if (!form) return;
    e.preventDefault();
    const inp = document.getElementById("boardroom-cmd-input") as HTMLInputElement | null;
    const text = (inp?.value || "").trim();
    if (!text) return;
    if (inp) inp.value = "";
    try {
      const res = await sendTextCommand(text, "WEB_HQ", currentCard()?.id);
      const replies = (res.results || []).map((r: any) => r.reply || r.message).filter(Boolean);
      const summary = replies.length ? replies.join(" · ") : res.transcript || "Command executed.";
      showNotice(summary);
      await refreshState();
    } catch (err: any) {
      showNotice(err?.message || "Command failed.", true);
    }
  });

  // Settings Modal Handlers
  document.getElementById("btn-settings-focus")?.addEventListener("click", async () => {
    await toggleFocusMode();
    await refreshState();
  });
  document.getElementById("btn-snooze-1h")?.addEventListener("click", async () => {
    await toggleFocusMode(true, 60);
    showNotice("Snoozed for 1 hour.");
    await refreshState();
  });
  document.getElementById("quiet-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    await updateWorkspace({
      quiet_start: (document.getElementById("quiet-start") as HTMLInputElement).value,
      quiet_end: (document.getElementById("quiet-end") as HTMLInputElement).value,
    });
    showNotice("Quiet hours saved.");
    await refreshState();
  });
  document.getElementById("custom-tg-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const tok = (document.getElementById("tg-bot-token") as HTMLInputElement).value.trim();
    const cid = (document.getElementById("tg-chat-id") as HTMLInputElement).value.trim();
    if (!tok || !cid) return;
    try {
      await saveCustomTelegram(tok, cid);
      wsInfo = await fetchWorkspaceInfo();
      showNotice("Custom Telegram bot connected.");
      await refreshState();
    } catch (err: any) {
      showNotice(err?.message || "Failed to connect bot.", true);
    }
  });
  document.getElementById("btn-copy-webhook")?.addEventListener("click", async () => {
    const val = (document.getElementById("inbound-webhook-url") as HTMLInputElement).value;
    await navigator.clipboard.writeText(val);
    showNotice("Webhook URL copied.");
  });
  document.getElementById("btn-reopen-onboard")?.addEventListener("click", () => {
    (document.getElementById("dlg-settings") as HTMLDialogElement | null)?.close();
    forceOnboarding = true;
    renderApp();
  });
  document.getElementById("btn-reset-workspace-settings")?.addEventListener("click", async () => {
    const ok = await confirmAction("Start fresh?", "This clears your current employees, queue, and drafts.", "Reset workspace");
    if (!ok) return;
    (document.getElementById("dlg-settings") as HTMLDialogElement | null)?.close();
    const res = await resetProfileWorkspace();
    snapshot = res.hud;
    forceOnboarding = true;
    renderApp();
  });

  // Hire Modal
  document.getElementById("hire-type")?.addEventListener("change", () => updateHireDynamicFields());
  document.getElementById("btn-close-hire")?.addEventListener("click", () => (document.getElementById("dlg-hire") as HTMLDialogElement).close());
  document.getElementById("btn-cancel-hire")?.addEventListener("click", () => (document.getElementById("dlg-hire") as HTMLDialogElement).close());

  document.getElementById("hire-goal-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const goal = (document.getElementById("hire-goal-input") as HTMLInputElement).value.trim();
    if (!goal) return;
    try {
      const res = await proposeAgents(goal);
      const p = res.proposals?.[0];
      if (!p) return;
      (document.getElementById("hire-name") as HTMLInputElement).value = p.display_name;
      (document.getElementById("hire-type") as HTMLSelectElement).value = p.agent_type;
      const cfg = p.config || {};
      const prefill: Record<string, string> = {};
      if (p.agent_type === "x_watcher") {
        prefill.handles = (cfg.handles || []).map((h: string) => `@${String(h).replace(/^@/, "")}`).join(", ");
        prefill.keywords = (cfg.keywords || []).join(", ");
      } else if (p.agent_type === "wallet_watcher") {
        prefill.chain = cfg.chain || "ethereum";
        prefill.address = cfg.address || "";
        prefill.alert_usd = String(cfg.alert_usd || 250);
      } else if (p.agent_type === "market_guardrail") {
        prefill.assets = (cfg.assets || []).join(", ");
        prefill.alert_pct = String(cfg.alert_pct || 4);
      } else if (p.agent_type === "page_watcher") {
        prefill.url = cfg.url || "";
        prefill.label = cfg.label || "";
      } else if (p.agent_type === "telegram_triage") {
        prefill.tone = cfg.tone || "concise";
      } else if (p.agent_type === "webhook_bridge") {
        prefill.webhook_url = cfg.webhook_url || "";
        prefill.action_verb = cfg.action_verb || "Trigger";
      }
      updateHireDynamicFields(prefill);
      (document.getElementById("hire-mode") as HTMLSelectElement).value = p.action_mode;
      (document.getElementById("hire-limit") as HTMLInputElement).value = String(p.daily_action_limit);
      const watchVal = cfg.url || cfg.webhook_url || (cfg.assets || cfg.topics || cfg.countries || []).join(", ");
      const watchInp = document.getElementById("hire-watch") as HTMLInputElement | null;
      if (watchInp) watchInp.value = watchVal;
      showNotice(`Drafted ${p.display_name} (${p.role}) — add optional credentials below.`);
    } catch (err: any) {
      showNotice(err?.message || "Could not auto-fill.", true);
    }
  });

  document.getElementById("hire-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.currentTarget as HTMLFormElement;
    if (!form.checkValidity()) {
      form.reportValidity();
      return;
    }
    const name = (document.getElementById("hire-name") as HTMLInputElement).value.trim();
    const agent_type = (document.getElementById("hire-type") as HTMLSelectElement).value;
    const mode = (document.getElementById("hire-mode") as HTMLSelectElement).value;
    const heartbeat_sec = Number((document.getElementById("hire-heartbeat") as HTMLSelectElement)?.value || 900);
    const daily_action_limit = Number((document.getElementById("hire-limit") as HTMLInputElement).value || 8);

    const uc = getUseCase(agent_type);
    let payload: any;
    let tgCreds: { bot_token: string; chat_id: string } | undefined;

    if (uc) {
      const vals: Record<string, string> = {};
      for (const f of uc.fields) {
        const el = document.getElementById(`hire-uc-${f.key}`) as HTMLInputElement | HTMLSelectElement | null;
        if (el) vals[f.key] = el.value;
      }
      const built = uc.buildPayload(vals, name || uc.defaultName);
      tgCreds = built.telegramCredentials;
      payload = {
        display_name: built.display_name,
        role: built.role,
        agent_type: built.agent_type,
        instructions: built.instructions,
        action_mode: mode || built.action_mode,
        heartbeat_sec,
        daily_action_limit,
        keywords: built.keywords,
        config: built.config,
      };
    } else {
      const rawWatch = (document.getElementById("hire-watch") as HTMLInputElement).value.trim();
      const items = rawWatch.split(",").map((s) => s.trim()).filter(Boolean);
      const config: Record<string, any> = {};
      if (agent_type === "opportunity_radar" || agent_type === "treetino_scout") {
        config.countries = items.length ? items.map((s) => s.toUpperCase()) : ["CZ", "DE", "AT"];
      } else {
        config.topics = items.filter((s) => !s.startsWith("http"));
        config.feeds = items.filter((s) => s.startsWith("http"));
      }
      payload = {
        display_name: name,
        role: agent_type === "opportunity_radar" ? "EU Tender Radar" : "News & Feed Watcher",
        agent_type,
        action_mode: mode,
        heartbeat_sec,
        daily_action_limit,
        config,
      };
    }

    try {
      if (tgCreds) {
        try {
          await saveCustomTelegram(tgCreds.bot_token, tgCreds.chat_id);
        } catch (err: any) {
          showNotice(`Telegram bot note: ${err?.message || "check token in Settings"}`, true);
        }
      }
      const created = await createAgent(payload);
      (document.getElementById("dlg-hire") as HTMLDialogElement).close();
      await triggerHeartbeat(created.agent.codename);
      await refreshState();
      showNotice(`Hired ${payload.display_name} — first heartbeat complete.`);
    } catch (err: any) {
      showNotice(err?.message || "Failed to hire employee.", true);
    }
  });

  // Edit Modal
  document.getElementById("btn-close-edit")?.addEventListener("click", () => (document.getElementById("dlg-edit") as HTMLDialogElement).close());
  document.getElementById("btn-cancel-edit")?.addEventListener("click", () => (document.getElementById("dlg-edit") as HTMLDialogElement).close());

  document.getElementById("edit-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const codename = (document.getElementById("edit-codename") as HTMLInputElement).value;
    const ag = snapshot?.agents.find((a) => a.codename === codename);
    if (!ag) return;
    const rawWatch = (document.getElementById("edit-watch") as HTMLInputElement).value.trim();
    const items = rawWatch.split(",").map((s) => s.trim()).filter(Boolean);
    const config = { ...(ag.config || {}) };
    if (ag.agent_type === "market_guardrail") {
      config.assets = items;
      config.alert_pct = Number((document.getElementById("edit-threshold") as HTMLInputElement).value || 4);
    } else if (ag.agent_type === "page_watcher") {
      config.url = rawWatch;
    } else if (ag.agent_type === "webhook_bridge") {
      config.webhook_url = rawWatch;
    } else if (ag.agent_type === "opportunity_radar" || ag.agent_type === "treetino_scout") {
      config.countries = items.map((s) => s.toUpperCase());
    } else if (ag.agent_type === "news_watcher") {
      config.topics = items.filter((s) => !s.startsWith("http"));
      config.feeds = items.filter((s) => s.startsWith("http"));
    }
    await updateAgent(codename, {
      display_name: (document.getElementById("edit-name") as HTMLInputElement).value.trim(),
      role: (document.getElementById("edit-role") as HTMLInputElement).value.trim(),
      action_mode: (document.getElementById("edit-mode") as HTMLSelectElement).value,
      heartbeat_sec: Number((document.getElementById("edit-heartbeat") as HTMLSelectElement)?.value || ag.heartbeat_sec || 900),
      daily_action_limit: Number((document.getElementById("edit-limit") as HTMLInputElement).value || 10),
      config,
    });
    (document.getElementById("dlg-edit") as HTMLDialogElement).close();
    await refreshState();
    showNotice("Employee updated.");
  });

  document.getElementById("btn-retire-helper")?.addEventListener("click", async () => {
    const codename = (document.getElementById("edit-codename") as HTMLInputElement).value;
    const ok = await confirmAction("Retire employee?", `Remove ${codename} from your active company?`, "Retire");
    if (!ok) return;
    await deleteAgent(codename);
    (document.getElementById("dlg-edit") as HTMLDialogElement).close();
    selectedAgentIdx = -1;
    await refreshState();
    showNotice("Employee retired.");
  });

  // Profile Modal
  document.getElementById("btn-close-profile")?.addEventListener("click", () => (document.getElementById("dlg-profile") as HTMLDialogElement).close());
  document.getElementById("profile-swatches")?.addEventListener("click", (e) => {
    const btn = (e.target as HTMLElement).closest<HTMLButtonElement>(".swatch");
    if (!btn?.dataset.color) return;
    selectedAvatarColor = btn.dataset.color;
    document.querySelectorAll<HTMLButtonElement>("#profile-swatches .swatch").forEach((b) => {
      b.classList.toggle("active", b.dataset.color === selectedAvatarColor);
    });
  });

  document.getElementById("profile-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await updateProfile({
      full_name: (document.getElementById("prof-name") as HTMLInputElement).value.trim(),
      role_title: (document.getElementById("prof-role") as HTMLInputElement).value.trim(),
      bio_context: (document.getElementById("prof-bio") as HTMLTextAreaElement).value.trim(),
      avatar_color: selectedAvatarColor,
    });
    currentUser = res.user;
    (document.getElementById("dlg-profile") as HTMLDialogElement).close();
    renderApp();
    showNotice("Profile updated.");
  });

  document.getElementById("btn-profile-logout")?.addEventListener("click", async () => {
    await logoutAccount();
    currentUser = null;
    guestDemoMode = false;
    socketHandle?.close();
    (document.getElementById("dlg-profile") as HTMLDialogElement).close();
    renderApp();
  });

  document.getElementById("btn-profile-delete")?.addEventListener("click", async () => {
    const ok = await confirmAction("Delete account?", "This permanently deletes your profile and private workspace.", "Delete");
    if (!ok) return;
    await deleteProfileAccount();
    currentUser = null;
    guestDemoMode = false;
    socketHandle?.close();
    (document.getElementById("dlg-profile") as HTMLDialogElement).close();
    renderApp();
  });
}

/* ============================================================================
   BOOT
   ============================================================================ */
async function boot(): Promise<void> {
  bindEvents();
  await g2.detect();
  g2.bind({
    onTap: onG2Tap,
    onDoubleTap: onG2DoubleTap,
    onSwitchCard: onG2Switch,
    onLongPressStart: startVoice,
    onLongPressRelease: finishVoice,
    onMenuAction: onG2Menu,
    onAudioPcm: (pcm) => recorder.pushPcm(pcm),
    onDeviceChange: (st) => {
      if (!currentUser && !guestDemoMode) return;
      reportDeviceStatus({
        is_wearing: st.isWearing,
        is_in_case: st.isInCase,
        battery_level: st.batteryLevel,
        connect_type: st.connectType,
      }).catch(() => {});
      renderApp();
    },
    onLaunchSource: () => renderApp(),
  });

  const params = new URLSearchParams(window.location.search);
  try {
    starterPacks = (await fetchTemplates()).starter_packs || [];
  } catch {
    // ignore
  }

  try {
    const me = await fetchAuthMe();
    if (me.authenticated && me.user) {
      currentUser = me.user;
      setWorkspaceId(me.user.workspace_id);
      if (params.get("setup") === "1") forceOnboarding = true;
      wsInfo = await fetchWorkspaceInfo();
      snapshot = await fetchHudState();
      connectSocket();
      renderApp();
    } else if (g2.bridge) {
      const resolved = await g2.resolveUserWorkspace();
      if (resolved) {
        const sso = await evenSsoLogin({
          even_uid: resolved.workspaceId.replace(/^even_/, ""),
          full_name: resolved.displayName.replace(/'s Team$/, ""),
        });
        currentUser = sso.user;
        setWorkspaceId(sso.user.workspace_id);
        wsInfo = await fetchWorkspaceInfo();
        snapshot = sso.hud;
        connectSocket();
        renderApp();
      }
    } else if (params.get("demo") === "1" || params.get("workspace")) {
      guestDemoMode = true;
      setWorkspaceId(params.get("workspace") || "default");
      wsInfo = await fetchWorkspaceInfo();
      snapshot = await fetchHudState();
      connectSocket();
      renderApp();
    } else {
      renderApp();
    }
  } catch (err: any) {
    showNotice(err?.message || "Hub starting up…", true);
    renderApp();
  }

  // Keep 5-second Undo countdown ticking live
  window.setInterval(() => {
    if ((currentUser || guestDemoMode) && activeUndoCard()) {
      renderApp();
    }
  }, 1000);
}

boot().catch(console.error);
