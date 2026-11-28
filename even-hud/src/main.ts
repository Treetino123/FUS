import {
  AudioInputSource,
  CreateStartUpPageContainer,
  EvenAppBridge,
  EvenHubEvent,
  ListContainerProperty,
  ListItemContainerProperty,
  OsEventTypeList,
  RebuildPageContainer,
  TextContainerProperty,
  waitForEvenAppBridge,
} from "@evenrealities/even_hub_sdk";
import {
  DecisionCard,
  HudSnapshot,
  connectHudSocket,
  fetchHudState,
  resolveDecision,
  sendVoicePcm,
} from "./api";
import { G2AudioRecorder } from "./audio";

/**
 * Even Realities G2 CEO HUD:
 * Pure 1-second glanceable executive brief.
 * - Top bar: employee + queue index + live time
 * - Center: clean headline + 1-line recommendation
 * - Bottom rule: quiet gesture legend (Tap = Approve, Hold = Speak, 2x = Dismiss, Swipe = Next)
 */

type Mode = "BRIEF" | "VOICE";

let bridge: EvenAppBridge | null = null;
let startupRendered = false;
let mode: Mode = "BRIEF";
let cardIndex = 0;
let voiceRecording = false;
let statusNote = "";
let snapshot: HudSnapshot = {
  header: "Connecting…",
  telegram_live: false,
  agents: [],
  pending_decisions: [],
  all_decisions: [],
};

const recorder = new G2AudioRecorder();

function cap(s: string): string {
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : "";
}

function clockStr(): string {
  const d = new Date();
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function currentCard(): DecisionCard | null {
  const list = snapshot.pending_decisions;
  if (!list.length) return null;
  if (cardIndex >= list.length) cardIndex = 0;
  if (cardIndex < 0) cardIndex = list.length - 1;
  return list[cardIndex];
}

function cleanHeadline(card: DecisionCard): string {
  return card.headline
    .replace(/^(CZ|DE|AT|FR|PL|NL|SK)\/(FVE|VTE):\s*/i, "")
    .replace(/^TG\s+/i, "")
    .replace(/^News:\s*/i, "")
    .trim();
}

function cleanContext(card: DecisionCard): string {
  const lines = card.hud_lines || [];
  if (card.agent_codename === "scout") {
    const rec = lines.find((l) => l.startsWith("Rec:"));
    return rec ? `Draft bid · ${rec.replace(/^Rec:\s*/, "")}` : (lines[0] || "New EU tender ready for review");
  }
  if (card.agent_codename === "relay") {
    const msg = lines.find((l) => l.startsWith("Msg:"));
    return msg ? msg.replace(/^Msg:\s*/, "") : (lines[0] || "Telegram message waiting");
  }
  return (lines[0] || "").replace(/^(Buyer:|Src:|From:)\s*/i, "") || "Waiting for your sign-off";
}

async function render(): Promise<void> {
  const eyebrowEl = document.getElementById("hud-eyebrow");
  const clockEl = document.getElementById("hud-clock");
  const headlineEl = document.getElementById("hud-headline");
  const contextEl = document.getElementById("hud-context");
  const gesturesEl = document.getElementById("hud-gestures");
  const statusEl = document.getElementById("hud-status");

  let eyebrow = "";
  let headline = "";
  let context = "";
  let g2Actions = ["Approve", "Speak", "Dismiss"];

  const activeCount = snapshot.agents.filter((a) => a.status !== "PAUSED" && a.status !== "BUDGET_EXCEEDED").length;
  const card = currentCard();

  if (mode === "VOICE") {
    eyebrow = voiceRecording ? `Listening · ${recorder.byteLength}B` : "Speak to team";
    headline = voiceRecording ? "Give a directive to your team." : "Ready to send.";
    context = statusNote || "Say an employee name (Scout, Relay, Wire) or a task.";
    g2Actions = [voiceRecording ? "Send" : "Listen", "Cancel"];
    if (gesturesEl) {
      gesturesEl.innerHTML = `<span><strong>Tap</strong>${voiceRecording ? "Send" : "Listen"}</span><span><strong>2×</strong>Cancel</span>`;
    }
  } else if (!card) {
    eyebrow = `${activeCount} on duty`;
    headline = "All clear.";
    context = "Your team is working. You'll only hear from them when a decision is needed.";
    g2Actions = ["Speak"];
    if (gesturesEl) {
      gesturesEl.innerHTML = `<span><strong>Hold</strong>Speak to team</span>`;
    }
  } else {
    const total = snapshot.pending_decisions.length;
    eyebrow = `${cap(card.agent_codename)}  ·  ${cardIndex + 1} of ${total}`;
    headline = cleanHeadline(card);
    context = cleanContext(card);
    if (gesturesEl) {
      gesturesEl.innerHTML =
        `<span><strong>Tap</strong>Approve</span>` +
        `<span><strong>Hold</strong>Speak</span>` +
        `<span><strong>2×</strong>Dismiss</span>` +
        `<span><strong>Swipe</strong>Next</span>`;
    }
  }

  if (eyebrowEl) eyebrowEl.textContent = eyebrow;
  if (clockEl) clockEl.textContent = `${clockStr()} · TG ${snapshot.telegram_live ? "●" : "○"}`;
  if (headlineEl) headlineEl.textContent = headline;
  if (contextEl) contextEl.textContent = context;
  if (statusEl) statusEl.textContent = statusNote;

  if (!bridge) return;

  // Render cleanly to Even Realities G2 hardware/simulator (2 containers, <= 4 max)
  const textContainer = new TextContainerProperty({
    containerID: 1,
    containerName: "ceo-brief",
    xPosition: 0,
    yPosition: 10,
    width: 576,
    height: 150,
    content: `${eyebrow}   ${clockStr()}\n\n${headline}\n${context}`.slice(0, 210),
    isEventCapture: 0,
  });

  const listContainer = new ListContainerProperty({
    containerID: 2,
    containerName: "ceo-actions",
    xPosition: 0,
    yPosition: 170,
    width: 576,
    height: 108,
    isEventCapture: 1,
    itemContainer: new ListItemContainerProperty({
      itemCount: g2Actions.length,
      itemWidth: 260,
      itemName: g2Actions,
      isItemSelectBorderEn: 1,
    }),
  });

  const payload = {
    containerTotalNum: 2,
    textObject: [textContainer],
    listObject: [listContainer],
    imageObject: [],
  };

  try {
    if (!startupRendered) {
      await bridge.createStartUpPageContainer(new CreateStartUpPageContainer(payload));
      startupRendered = true;
    } else {
      await bridge.rebuildPageContainer(new RebuildPageContainer(payload));
    }
  } catch (err) {
    console.warn("G2 render error:", err);
  }
}

async function stopMicSafe(): Promise<void> {
  if (voiceRecording && bridge) {
    try { await bridge.audioControl(false); } catch { /* ignore */ }
  }
  await recorder.stopBrowserMic();
  voiceRecording = false;
}

async function startVoice(): Promise<void> {
  mode = "VOICE";
  statusNote = "";
  recorder.reset();
  let started = false;
  if (bridge && startupRendered) {
    try {
      started = Boolean(await bridge.audioControl(true, AudioInputSource.Glasses));
    } catch {
      started = false;
    }
  }
  if (!started) {
    started = await recorder.startBrowserMic();
  }
  voiceRecording = started;
  if (!started) {
    statusNote = "Mic permission required";
  }
  await render();
}

async function finishVoice(): Promise<void> {
  await stopMicSafe();
  if (recorder.byteLength === 0) {
    statusNote = "No audio captured";
    mode = "BRIEF";
    await render();
    return;
  }
  statusNote = "Transcribing…";
  await render();
  const card = currentCard();
  try {
    const res = await sendVoicePcm(recorder.toWavBlob(16000), card?.id);
    statusNote = res.transcript ? `“${res.transcript.slice(0, 26)}”` : "Sent to team";
  } catch (err: any) {
    statusNote = err?.message ? String(err.message).slice(0, 32) : "Voice failed";
  }
  mode = "BRIEF";
  await render();
}

async function handleTap(): Promise<void> {
  if (mode === "VOICE") {
    if (voiceRecording) await finishVoice();
    else await startVoice();
    return;
  }
  const card = currentCard();
  if (!card) {
    await startVoice();
    return;
  }
  await resolveDecision(card.id, "APPROVED");
  statusNote = "Approved · TG synced";
  await render();
}

async function handleDoubleTap(): Promise<void> {
  if (mode === "VOICE") {
    await stopMicSafe();
    mode = "BRIEF";
    statusNote = "";
    await render();
    return;
  }
  const card = currentCard();
  if (card) {
    await resolveDecision(card.id, "REJECTED");
    statusNote = "Dismissed";
    await render();
  } else if (bridge) {
    await bridge.shutDownPageContainer(1);
  }
}

async function switchCard(delta: number): Promise<void> {
  if (mode !== "BRIEF") return;
  const total = snapshot.pending_decisions.length;
  if (total <= 1) return;
  cardIndex = (cardIndex + delta + total) % total;
  statusNote = "";
  await render();
}

async function detectBridge(): Promise<EvenAppBridge | null> {
  return new Promise((resolve) => {
    let done = false;
    const t = window.setTimeout(() => { if (!done) { done = true; resolve(null); } }, 1000);
    waitForEvenAppBridge()
      .then((b) => { if (!done) { done = true; window.clearTimeout(t); resolve(b); } })
      .catch(() => { if (!done) { done = true; window.clearTimeout(t); resolve(null); } });
  });
}

async function init(): Promise<void> {
  bridge = await detectBridge();
  if (bridge) {
    bridge.onEvenHubEvent(async (event: EvenHubEvent) => {
      if (event.audioEvent?.audioPcm) {
        recorder.pushPcm(event.audioEvent.audioPcm);
        return;
      }
      if (event.listEvent) {
        const idx = event.listEvent.currentSelectItemIndex ?? 0;
        const evType = event.listEvent.eventType ?? OsEventTypeList.CLICK_EVENT;
        if (evType === OsEventTypeList.DOUBLE_CLICK_EVENT) {
          await handleDoubleTap();
        } else if (evType === OsEventTypeList.CLICK_EVENT) {
          if (idx === 0) await handleTap();
          else if (idx === 1) await startVoice();
          else await handleDoubleTap();
        }
        return;
      }
      const sysType = event.sysEvent?.eventType ?? event.textEvent?.eventType;
      if (sysType === OsEventTypeList.DOUBLE_CLICK_EVENT) await handleDoubleTap();
    });
  }

  document.getElementById("btn-prev")?.addEventListener("click", () => switchCard(-1));
  document.getElementById("btn-next")?.addEventListener("click", () => switchCard(1));
  document.getElementById("btn-approve")?.addEventListener("click", () => handleTap());
  document.getElementById("btn-voice")?.addEventListener("click", () => startVoice());
  document.getElementById("btn-dismiss")?.addEventListener("click", () => handleDoubleTap());

  window.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft" || e.key === "ArrowUp") switchCard(-1);
    else if (e.key === "ArrowRight" || e.key === "ArrowDown") switchCard(1);
    else if (e.key === "Enter") handleTap();
    else if (e.key === "Escape") handleDoubleTap();
  });

  window.setInterval(() => {
    const clockEl = document.getElementById("hud-clock");
    if (clockEl) clockEl.textContent = `${clockStr()} · TG ${snapshot.telegram_live ? "●" : "○"}`;
  }, 30000);

  try {
    snapshot = await fetchHudState();
  } catch {
    statusNote = "Hub offline";
  }
  await render();

  connectHudSocket(async (newSnap) => {
    snapshot = newSnap;
    await render();
  });
}

init().catch(console.error);
