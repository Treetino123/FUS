# Heads-Up CEO — Run Your AI Employee Company from Even Realities G2

**A Paperclip-style multi-agent Swarm OS for Even Realities G2 smart glasses, Web/Phone HQ, and Telegram.**

> **Heads Up: Even Realities Hackathon (Nov 2026)**
> **Primary Track:** `Track 04 · AI Assistants & Work` · **Secondary Track:** `Track 01 · Messaging & News` (Bidirectional Telegram Integration)
> **SDK:** `@evenrealities/even_hub_sdk@0.0.16` · **Stack:** TypeScript + Vite 6 · FastAPI + WebSockets · SQLite (WAL) · Telegram Bot API
> **Interactive Pitch Deck:** [`pitch/index.html`](pitch/index.html)

### Built During the Hackathon (Nov 23–29, 2026) vs. Pre-Existing Code
- **Pre-existing (before Nov 23):** Treetino's internal EU solar tender sizing helper (`treetino_configurator.py`) and bilingual Czech/English bid template (`offer_generator.py`), originally built for Treetino's own energy business.
- **Built during the hackathon (Nov 23–29):** The entire **Heads-Up CEO** platform — Even Realities G2 hardware driver (`even-hud/src/g2.ts` on `@evenrealities/even_hub_sdk@0.0.16`), `576 × 288` monochrome HUD + browser simulator, R1 Ring & temple gesture controls, push-to-talk 16kHz PCM voice pipeline & self-voice isolation, multi-agent **Swarm OS** runtime (`swarm/`), autonomous drivers (Solana wallet `±$50` guardrail, X/Twitter signal radar, EU TED tender scout, web/news watchers), 3D spatial Boardroom, 5-second Undo commit queue, bidirectional Telegram sync (`swarm/telegram_bridge.py`), and 15 automated E2E tests.

---

## Why This Exists (And Why It Fits Even Realities Like a Glove)

Most smart-glasses apps treat the lens like a smaller phone screen — mirroring notifications, unread chats, or noisy price tickers straight into your eyes.

**Heads-Up CEO flips that model.** Instead of reading a feed, you **hire and govern a quiet team of autonomous AI employees** that work in the background on independent heartbeats and daily action budgets. They stay completely silent until something genuinely crosses a threshold or needs a founder-level call — then **one calm decision card** appears in your peripheral vision on the Even G2 (`576 × 288` emerald micro-LED). One tap approves (with a **5-second Undo buffer**), a double-tap dismisses, or hold the temple/R1 ring and speak to delegate across your team.

### The Ecosystem Bet: Giving Even G2 Owners Their "Tony Stark" Moment

Look at who actually buys Even Realities G2 today: founders, engineers, traders, agency owners, and tech-obsessed early adopters who already run AI workflows, live in Telegram, and hate pulling out their phone 100 times a day.

They don't just want a passive teleprompter or another unread badge counter — they want **J.A.R.V.I.S. for their company**: walking into a meeting or down the street while a roster of specialized agents quietly watches competitors, public tenders, VIP messages, and market guardrails, preparing real drafts and asking for a one-tap sign-off.

Heads-Up CEO is built as an **extensible AI-workforce operating layer** for Even Hub — something that starts useful out of the box with zero API keys, and can grow into the flagship command center for every founder and power user wearing Even glasses.

---

## What Is Actually Built & Working Today

Everything below is implemented and verified in this repository (no mocked-up voice responses or fake placeholder pipelines):

### 1. Paperclip-Style AI Company & Governance (`swarm/`)
- **Multi-Tenant Workspaces & Auth:** Isolated workspaces backed by SQLite WAL (`swarm.db`), supporting email/password accounts, guest demo mode, and **zero-password Even SSO** via `bridge.getUserInfo()` (`even_<uid>`).
- **4 One-Click Starter Packs** ([`swarm/templates.py`](swarm/templates.py)):
  - **Founder Essentials** — Telegram Chief of Staff (`Relay`), Industry & Competitor Watcher (`Intel`), Signal-Only Price Guardrail (`Markets`)
  - **Markets & Crypto Guardrails** — Crypto Move Guardrail (`Pulse`), Stocks & Macro Guardrail (`Ticker`), Market-Moving News Brief (`Wire`)
  - **Quiet News & Web Radar** — Curated Topic Briefing (`Wire`), Website Change Monitor (`Watch`), Telegram Assistant (`Relay`)
  - **Treetino EU Energy Sales** *(real B2B vertical showcase)* — Live EU TED solar/wind tender scanner + kW configurator + bilingual bid drafter (`Scout`), Telegram Chief of Staff (`Relay`), EU Energy Intel (`Wire`)
- **Conversational Agent Hiring (`POST /api/v2/agents/propose`):** Describe what you want monitored in plain English (1 sentence) and the OS proposes ready-to-hire helpers with live `576 × 288` G2 preview cards before you add them to your roster.
- **Per-Agent Governance:** Every employee has its own **heartbeat interval** (`heartbeat_sec`), **daily action budget cap** (`actions_today / daily_action_limit` — runaway agents automatically enter `BUDGET_EXCEEDED`), **status** (`ACTIVE`, `PAUSED`, `WORKING`, `NEEDS_APPROVAL`, `BUDGET_EXCEEDED`), and explicit **Action Mode**:
  - `SAVE` — Tap saves brief & source link to Artifacts
  - `DRAFT` — Tap prepares an editable draft (never auto-sends)
  - `SEND` — Tap sends reply behind a **5-second Undo buffer**
  - `WEBHOOK` — Tap fires an outbound automation behind a **5-second Undo buffer**
- **Focus Mode, Quiet Hours & Snooze:** Suppress non-urgent interruptions on the lens while keeping urgent escalations and full artifacts queued for later.

### 2. Seven Real, Pluggable Agent Drivers (`swarm/agents/`)
Core watchers run **zero-key out of the box** using public data sources and SSRF-hardened URL validation:

| Driver (`agent_type`) | What it actually does | External Source |
| :--- | :--- | :--- |
| `news_watcher` | Watches Google News topics + custom RSS/Atom/Substack/Reddit feeds and compresses updates into 1-line briefs | Google News RSS / RSS & Atom |
| `market_guardrail` | Resolves plain-English names (`Bitcoin`, `Nvidia`, `S&P 500`, `EUR/USD`) and stays silent until your `%` move threshold is crossed | CoinGecko + Yahoo Finance (zero-key) |
| `page_watcher` | Monitors any public web page (pricing page, changelog, job board) with SSRF protection and alerts only when content changes | Public HTTP(S) diff hash |
| `opportunity_radar` | Scans live European public procurement tenders by country & keyword and prepares outreach drafts | EU TED API v3 |
| `treetino_scout` | End-to-end B2B sales workflow: scans live EU TED solar/wind tenders, estimates kW sizing via `treetino_configurator.py`, and drafts bilingual bids | EU TED API v3 + Treetino Configurator |
| `telegram_triage` | Turns forwarded VIP Telegram messages and group mentions into 1-tap reply cards synced back to Telegram | Telegram Bot API |
| `webhook_bridge` | Connects Zapier, Make, n8n, or Slack: approving a G2 card triggers an SSRF-checked outbound webhook (plus inbound triggers via `POST /api/v2/webhooks/in/{webhook_token}`) | Outbound/Inbound HTTP(S) Webhooks |

### 3. Hardware-Native Even Realities G2 Driver (`even-hud/src/g2.ts`)
Built directly on `@evenrealities/even_hub_sdk@0.0.16` with an interactive `576 × 288` browser emulator when running outside the Even App WebView:
- **Zero-Login Identity & Posture Awareness:** Reads `bridge.getUserInfo()` for instant workspace binding and listens to `onLaunchSource` (`appMenu` / `glassesMenu`).
- **Glasses-Off Auto-Handoff:** Subscribes to `onDeviceStatusChanged` (`isWearing`, `isInCase`, `batteryLevel`) — when you take the glasses off, rendering stops on the lens and pending decisions stay live in Telegram & Web HQ with a catch-up note when you put them back on.
- **Anti-Flicker Micro-LED Layout:** 3 brightness-tiered `TextContainerProperty` zones (`textColor` `2` / `4` / `3`) + interactive `ListContainerProperty` + native `MenuContainerProperty` (`Focus Mode`, `Check Team Now`, `Undo Last Action`, `Snooze 1 Hour`). Uses `textContainerUpgrade()` to update eyebrow/context lines without full-page flicker when the active card hasn't changed.
- **Real Temple & R1 Ring Controls:**
  - `SCROLL_TOP` / `SCROLL_BOTTOM` — Cycle pending decision cards
  - `CLICK` — Execute selected action (`Approve` / `Speak` / `Dismiss`)
  - `DOUBLE_CLICK` — Dismiss card, trigger **5s Undo**, or cancel voice capture
  - `LONG_PRESS` / `LONG_PRESS_RELEASE` — Push-to-talk via `audioControl(true, AudioInputSource.Glasses)`
- **Self-Voice Isolation:** Filters `audioEvent` frames by `AudioSpeakerRole` (explicitly dropping `AudioSpeakerRole.Other` so people talking near you don't hijack your commands).

### 4. Voice Delegation & Bidirectional Telegram Sync
- **Real Voice Pipeline (`swarm/router.py`):** Accepts raw 16kHz PCM from the G2 glasses mic (wrapped to WAV), browser mic fallback, or OGG/Opus voice notes from Telegram. Transcribes via **OpenAI Whisper (`whisper-1`)** or **Gemini (`gemini-2.5-flash`)** and routes compound colloquial instructions across your live agents (returns explicit HTTP `422` if no transcription key is configured — never fakes a transcript).
- **2-Tap Telegram Pairing (`swarm/telegram_bridge.py`):** Pair any workspace via deep-link (`/start pair_<CODE>`) without touching `@BotFather` or `.env` (or bring your own bot token per workspace).
- **Live Two-Way Sync:** Decision cards sent to Telegram carry inline **`Approve` / `Dismiss` / `Hand off → Agent` / `Pause` / `Undo`** buttons. Acting on the glasses immediately updates the Telegram message via `editMessageText` (and vice versa over `/ws/hud`). Forward any VIP message to your bot to push a 1-tap triage card straight to your glasses.

---

## Architecture

```text
┌──────────────────────────────┐        WebSocket (/ws/hud) + REST (/api/v2/*)        ┌────────────────────────────────────┐
│  Even Realities G2 + R1 Ring │ ◄──────────────────────────────────────────────────► │  Swarm OS Runtime (FastAPI :8090)  │
│  even-hud/ (@even_hub_sdk)   │                                                      │  • Heartbeat loop & budget caps    │
│  • 3-tier 576×288 HUD        │                                                      │  • 5-second Undo Commit Queue      │
│  • Push-to-talk 16kHz PCM    │                                                      │  • Voice STT + colloquial router   │
│  • Native OS menu & gestures │                                                      │  • SQLite WAL multi-tenant store   │
│  • Browser 576×288 simulator │                                                      │  • 7 zero-key / live agent drivers │
└──────────────────────────────┘                                                      └──────────────────┬─────────────────┘
                                                                                                         │
                                                                                    Long-polling + editMessageText
                                                                                                         │
                                                                                      ┌──────────────────▼─────────────────┐
                                                                                      │    Bidirectional Telegram Bridge   │
                                                                                      │  • 2-tap /start pair_<CODE>        │
                                                                                      │  • Inline Approve/Undo/Hand-off    │
                                                                                      │  • Forwarded VIP triage & voice    │
                                                                                      └────────────────────────────────────┘
```

---

## Quick Start (Zero Keys Required to Try)

### 1. Install Backend Dependencies
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt -r requirements-hackathon.txt
```

### 2. Build the Even Realities G2 HUD Frontend
```bash
cd even-hud
npm install
npm run build
cd ..
```

### 3. Start the Swarm OS Hub
```bash
./venv/bin/python -m swarm.server
```
Open **[http://localhost:8090](http://localhost:8090)** in your browser (or load it inside the Even App / `@evenrealities/evenhub-simulator`).
- Zero API keys are needed to pick a Starter Pack, hire custom helpers in plain English, run live News / Market / Website / EU TED Tender heartbeats, test the 5-second Undo buffer, and drive the interactive `576 × 288` G2 HUD simulator.

### 4. Optional: Enable Live Voice & Two-Way Telegram
Add keys to `.env` (see `.env.example`):
- **Voice transcription:** set `OPENAI_API_KEY` (Whisper) or `GEMINI_API_KEY` (`gemini-2.5-flash`).
- **Telegram sync (30-second interactive setup):**
  ```bash
  ./venv/bin/python setup_telegram.py <YOUR_BOT_TOKEN>
  ```
  Or set `TELEGRAM_BOT_TOKEN` in `.env` and use the in-app 2-tap `/start pair_<CODE>` link.

---

## Running the Automated Test Suite

The Swarm OS backend ships with **15 automated end-to-end tests** covering budget enforcement, compound voice routing, cross-agent delegation, WebSocket live updates, multi-tenant workspace isolation, conversational hiring, plain-English market guardrails, SSRF protection, 5-second Undo, Telegram pairing, inbound webhooks, and Even SSO:

```bash
./venv/bin/python -m unittest tests/test_swarm_e2e.py tests/test_universal_ux.py tests/test_user_profiles.py -v
```

---

## Repository Map (Hackathon Components)

```text
even-hud/
├── app.json                 # Even Hub manifest (com.treetino.headsupceo, g2-microphone)
├── index.html               # Unified Web/Phone HQ + 576×288 G2 emerald micro-LED simulator
└── src/
    ├── g2.ts                # @evenrealities/even_hub_sdk@0.0.16 hardware driver
    ├── main.ts              # HUD state machine, gestures, onboarding & HQ controls
    ├── api.ts               # Typed REST + WebSocket client
    └── audio.ts             # 16kHz PCM / browser mic capture
swarm/
├── server.py                # FastAPI + WebSocket hub (/api/v2/*, /ws/hud)
├── runtime.py               # Heartbeat scheduler, budget caps, 5s undo queue & EventBus
├── store.py                 # SQLite WAL multi-workspace org, decisions, artifacts & auth store
├── router.py                # Whisper / Gemini STT, colloquial command router & agent proposer
├── templates.py             # 4 Starter Packs & 7 Role Templates
├── telegram_bridge.py       # Multi-workspace Telegram bot bridge + live editMessageText sync
├── auth.py                  # Password hashing & session token utilities
└── agents/
    ├── custom.py            # Universal zero-key drivers (news, markets, web diff, EU TED, webhooks)
    ├── scout_sales.py       # Treetino EU TED solar/wind tender + kW bid drafter
    ├── relay_comms.py       # Telegram VIP triage & reply drafting
    ├── pulse_defi.py        # Crypto/DeFi watcher
    ├── ticker_stocks.py     # Equities watcher
    └── wire_news.py         # Energy & industry intel watcher
tests/
├── test_swarm_e2e.py        # Core swarm runtime, budgets, voice, delegation & WebSocket tests
├── test_universal_ux.py     # Hiring, guardrails, SSRF, undo, glasses-off catch-up & webhooks
└── test_user_profiles.py    # Multi-tenant auth, isolation & Even SSO tests
```

---

## Ecosystem Roadmap (Where This Goes Next on Even Hub)

*Everything above works today. Next steps for turning Heads-Up CEO into a daily-driver Even Hub platform:*
- **Native MCP & Coding-Agent Connectors:** Plug external agents (Claude Code, OpenClaw, Linear, GitHub, CRM bots) directly into the same glasses approval + budget plane.
- **Shareable Community Starter Packs:** Let founders and operators publish & install vetted 1-click AI company templates (e.g., *Indie SaaS Ops*, *VC Deal Radar*, *E-Commerce Support*).
- **Team / Multi-Executive Escalation:** Route unapproved high-priority cards to a co-founder's glasses or Telegram if the primary wearer is in Focus Mode or offline.
- **Packaged `.ehpk` Distribution:** Ship directly to the Even Hub catalog with one-tap Even SSO onboarding.
