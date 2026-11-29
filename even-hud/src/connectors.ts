/**
 * Structured Use-Case & Connector Definitions for Heads-Up CEO.
 * Drives both the Onboarding Use-Case Configurator and the Hire / Edit Employee modals
 * so every agent type exposes tailored inputs & masked credential fields (never just one plaintext box).
 */

export type ConnectorId =
  | "x_watcher"
  | "wallet_watcher"
  | "market_guardrail"
  | "page_watcher"
  | "telegram_triage"
  | "webhook_bridge";

export interface ConnectorField {
  key: string;
  label: string;
  type: "text" | "password" | "number" | "select" | "url";
  placeholder?: string;
  hint?: string;
  required?: boolean;
  defaultValue?: string;
  options?: Array<{ value: string; label: string }>;
  half?: boolean;
}

export interface UseCaseSpec {
  id: ConnectorId;
  title: string;
  shortTitle: string;
  tagline: string;
  authBadge: string;
  defaultName: string;
  defaultMode: "SAVE" | "DRAFT" | "SEND" | "WEBHOOK";
  defaultLimit: number;
  defaultHeartbeat: number;
  securityNote: string;
  fields: ConnectorField[];
  buildPreview: (values: Record<string, string>) => {
    who: string;
    head: string;
    ctx: string;
    gestures: string;
  };
  buildPayload: (values: Record<string, string>, customName?: string) => {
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
  };
}

const cleanList = (raw: string): string[] =>
  (raw || "")
    .split(/[,\n]+/)
    .map((s) => s.trim())
    .filter(Boolean);

export const USE_CASES: UseCaseSpec[] = [
  {
    id: "x_watcher",
    title: "X / Twitter Monitor",
    shortTitle: "X / Twitter",
    tagline: "Read your X handles, mentions & timelines into 1-line G2 briefs.",
    authBadge: "API Token or Public",
    defaultName: "X Radar",
    defaultMode: "SAVE",
    defaultLimit: 12,
    defaultHeartbeat: 600,
    securityNote: "Bearer token is stored only in your isolated workspace SQLite DB and masked in the UI.",
    fields: [
      {
        key: "handles",
        label: "X handles to monitor",
        type: "text",
        placeholder: "@yourhandle, @evenrealities",
        hint: "Comma-separated handles without full URLs",
        required: true,
      },
      {
        key: "bearer_token",
        label: "X API v2 Bearer Token",
        type: "password",
        placeholder: "AAAAAAAAAAAAAAAAAAAAA... (optional)",
        hint: "Add your X API v2 Bearer Token for direct timeline & mention reads, or leave blank for public fallback",
      },
      {
        key: "keywords",
        label: "Keyword filter (optional)",
        type: "text",
        placeholder: "launch, mention, G2, release",
        hint: "Leave blank to surface all major posts from those handles",
      },
    ],
    buildPreview: (v) => {
      const handles = cleanList(v.handles).map((h) => h.replace(/^@+/, ""));
      const first = handles[0] || "yourhandle";
      const hasToken = Boolean((v.bearer_token || "").trim());
      return {
        who: `X Radar · ${hasToken ? "API v2" : "Public"}`,
        head: `@${first}: New post detected`,
        ctx: hasToken
          ? "Authenticated X API v2 read · Distilled to 1 line."
          : "Public handle radar · Add X Bearer Token for full API v2.",
        gestures: "TAP SAVE POST",
      };
    },
    buildPayload: (v, customName) => {
      const handles = cleanList(v.handles).map((h) => h.replace(/^@+/, ""));
      const keywords = cleanList(v.keywords);
      const bearer = (v.bearer_token || "").trim();
      return {
        display_name: (customName || "X Radar").trim(),
        role: handles.length ? `Monitors @${handles.slice(0, 2).join(", @")}` : "X / Twitter Monitor",
        agent_type: "x_watcher",
        instructions: `Monitor X handles (${handles.join(", ") || "configured accounts"}) and distill key posts.`,
        action_mode: "SAVE",
        heartbeat_sec: 600,
        daily_action_limit: 12,
        keywords: ["x", "twitter", "tweet", "post", ...handles.map((h) => h.toLowerCase())],
        config: {
          handles,
          bearer_token: bearer,
          keywords,
        },
      };
    },
  },
  {
    id: "wallet_watcher",
    title: "Crypto Wallet Guard",
    shortTitle: "Crypto Wallet",
    tagline: "Read-only on-chain balance & transfer alerts for your wallets.",
    authBadge: "Read-Only Address",
    defaultName: "Vault",
    defaultMode: "SAVE",
    defaultLimit: 10,
    defaultHeartbeat: 300,
    securityNote: "Public read-only address only — NEVER enter a seed phrase or private key.",
    fields: [
      {
        key: "chain",
        label: "Network",
        type: "select",
        defaultValue: "ethereum",
        half: true,
        options: [
          { value: "ethereum", label: "Ethereum (ETH)" },
          { value: "base", label: "Base (ETH)" },
          { value: "arbitrum", label: "Arbitrum (ETH)" },
          { value: "polygon", label: "Polygon (POL)" },
          { value: "solana", label: "Solana (SOL)" },
          { value: "bitcoin", label: "Bitcoin (BTC)" },
        ],
      },
      {
        key: "alert_usd",
        label: "Alert threshold (USD)",
        type: "number",
        defaultValue: "250",
        placeholder: "250",
        half: true,
      },
      {
        key: "address",
        label: "Public wallet address",
        type: "text",
        placeholder: "0x71C7656EC7ab88b098defB751B7401B5f6d8976F",
        hint: "Public EVM (0x...), Solana, or Bitcoin address",
        required: true,
      },
      {
        key: "rpc_url",
        label: "Custom RPC / Alchemy / Helius URL (optional)",
        type: "password",
        placeholder: "https://eth-mainnet.g.alchemy.com/v2/... (optional)",
        hint: "Leave blank to use free public RPC endpoints automatically",
      },
    ],
    buildPreview: (v) => {
      const chain = (v.chain || "ethereum").toUpperCase();
      const addr = (v.address || "").trim();
      const short = addr.length > 12 ? `${addr.slice(0, 6)}…${addr.slice(-4)}` : addr || "0x71C…3a9";
      const usd = Number(v.alert_usd || 250);
      return {
        who: `Vault · ${chain}`,
        head: `${short}: +$${usd.toLocaleString()} move`,
        ctx: `Read-only ${chain} watch · Alerts only ≥ $${usd} balance shift.`,
        gestures: "TAP LOG SNAPSHOT",
      };
    },
    buildPayload: (v, customName) => {
      const chain = (v.chain || "ethereum").toLowerCase();
      const address = (v.address || "").trim();
      const alertUsd = Math.max(1, Number(v.alert_usd || 250));
      const rpcUrl = (v.rpc_url || "").trim();
      const short = address.length > 12 ? `${address.slice(0, 6)}…${address.slice(-4)}` : address;
      return {
        display_name: (customName || "Vault").trim(),
        role: `${chain.charAt(0).toUpperCase() + chain.slice(1)} Wallet (${short || "address"})`,
        agent_type: "wallet_watcher",
        instructions: `Watch ${chain} wallet ${address} and alert on moves >= $${alertUsd}.`,
        action_mode: "SAVE",
        heartbeat_sec: 300,
        daily_action_limit: 10,
        keywords: ["wallet", "vault", "balance", "transfer", chain],
        config: {
          chain,
          address,
          alert_usd: alertUsd,
          rpc_url: rpcUrl,
        },
      };
    },
  },
  {
    id: "market_guardrail",
    title: "Market & Price Guardrail",
    shortTitle: "Markets",
    tagline: "Zero hourly spam — interrupt only when an asset crosses your % move.",
    authBadge: "Zero-Key",
    defaultName: "Markets",
    defaultMode: "SAVE",
    defaultLimit: 6,
    defaultHeartbeat: 600,
    securityNote: "Uses live public CoinGecko & Yahoo Finance feeds — no brokerage login needed.",
    fields: [
      {
        key: "assets",
        label: "Assets to watch",
        type: "text",
        defaultValue: "Bitcoin, Ethereum, NVDA",
        placeholder: "Bitcoin, Ethereum, NVDA, AAPL, EUR/USD",
        hint: "Plain names or tickers, comma-separated",
        required: true,
      },
      {
        key: "alert_pct",
        label: "Alert threshold (% daily move)",
        type: "number",
        defaultValue: "4",
        placeholder: "4",
        hint: "Stays completely silent below this percentage",
      },
    ],
    buildPreview: (v) => {
      const assets = cleanList(v.assets || "Bitcoin");
      const pct = Number(v.alert_pct || 4);
      return {
        who: "Markets · Guardrail",
        head: `${assets[0] || "Bitcoin"} +${(pct + 1.2).toFixed(1)}% (24h)`,
        ctx: `Crossed your ±${pct}% guardrail · Silent below threshold.`,
        gestures: "TAP LOG ALERT",
      };
    },
    buildPayload: (v, customName) => {
      const assets = cleanList(v.assets || "Bitcoin, Ethereum");
      const pct = Math.max(0.5, Number(v.alert_pct || 4));
      return {
        display_name: (customName || "Markets").trim(),
        role: `Alerts only on ${pct}%+ moves`,
        agent_type: "market_guardrail",
        instructions: `Watch ${assets.join(", ")} and alert only when 24h move exceeds ${pct}%.`,
        action_mode: "SAVE",
        heartbeat_sec: 600,
        daily_action_limit: 6,
        keywords: ["markets", "crypto", "stock", "price", ...assets.map((a) => a.toLowerCase())],
        config: { assets, alert_pct: pct },
      };
    },
  },
  {
    id: "page_watcher",
    title: "Website & Pricing Diff",
    shortTitle: "Web Diff",
    tagline: "Monitor a competitor pricing page, changelog, or private dashboard URL.",
    authBadge: "URL + Opt. Auth",
    defaultName: "Watch",
    defaultMode: "SAVE",
    defaultLimit: 5,
    defaultHeartbeat: 3600,
    securityNote: "SSRF-protected public HTTPS fetcher. Optional auth header is masked and workspace-isolated.",
    fields: [
      {
        key: "url",
        label: "Page URL to monitor",
        type: "url",
        placeholder: "https://stripe.com/pricing",
        required: true,
      },
      {
        key: "label",
        label: "Short label",
        type: "text",
        placeholder: "Stripe Pricing",
        half: true,
      },
      {
        key: "auth_header",
        label: "Auth Header / Cookie (optional)",
        type: "password",
        placeholder: "Bearer ... or Cookie: session=... (optional)",
        hint: "Only needed for login-gated dashboards",
        half: true,
      },
    ],
    buildPreview: (v) => {
      const label = (v.label || "").trim() || "Target Page";
      return {
        who: "Watch · Diff",
        head: `Changed: ${label.slice(0, 26)}`,
        ctx: "Meaningful content diff detected · Tap saves full brief.",
        gestures: "TAP SAVE BRIEF",
      };
    },
    buildPayload: (v, customName) => {
      const url = (v.url || "").trim();
      let host = "Website";
      try {
        host = new URL(url).hostname.replace(/^www\./, "");
      } catch {
        // ignore
      }
      const label = (v.label || host).trim();
      return {
        display_name: (customName || "Watch").trim(),
        role: `Monitors ${label} for changes`,
        agent_type: "page_watcher",
        instructions: `Monitor ${url} and surface meaningful content changes.`,
        action_mode: "SAVE",
        heartbeat_sec: 3600,
        daily_action_limit: 5,
        keywords: ["watch", "website", "diff", label.toLowerCase()],
        config: {
          url,
          label,
          auth_header: (v.auth_header || "").trim(),
        },
      };
    },
  },
  {
    id: "telegram_triage",
    title: "Telegram VIP Chief of Staff",
    shortTitle: "Telegram",
    tagline: "Two-way Telegram triage & 1-tap reply drafts with a 5-second Undo guard.",
    authBadge: "Bot Token",
    defaultName: "Relay",
    defaultMode: "DRAFT",
    defaultLimit: 40,
    defaultHeartbeat: 300,
    securityNote: "Bot token connects your private Telegram bot to this workspace only. Every live send has a 5s Undo buffer.",
    fields: [
      {
        key: "tone",
        label: "Reply tone",
        type: "select",
        defaultValue: "concise",
        options: [
          { value: "concise", label: "Concise executive (1 sentence)" },
          { value: "direct", label: "Direct & crisp" },
          { value: "warm", label: "Warm founder tone" },
        ],
      },
      {
        key: "bot_token",
        label: "Telegram Bot Token (optional now)",
        type: "password",
        placeholder: "123456:ABC-DEF... from @BotFather",
        hint: "Paste your @BotFather token to enable live 2-way sync right away, or add later in Settings",
        half: true,
      },
      {
        key: "chat_id",
        label: "Your Telegram Chat ID",
        type: "text",
        placeholder: "e.g. 582910442",
        hint: "Required if providing a Bot Token",
        half: true,
      },
    ],
    buildPreview: (v) => {
      const connected = Boolean((v.bot_token || "").trim());
      return {
        who: `Relay · ${connected ? "Bot Ready" : "Draft Mode"}`,
        head: "VIP: Can we move 2pm to 4pm?",
        ctx: `Draft (${v.tone || "concise"}): “4pm works — moving invite now.”`,
        gestures: "TAP APPROVE · 5S UNDO",
      };
    },
    buildPayload: (v, customName) => {
      const botToken = (v.bot_token || "").trim();
      const chatId = (v.chat_id || "").trim();
      return {
        display_name: (customName || "Relay").trim(),
        role: "Telegram Chief of Staff",
        agent_type: "telegram_triage",
        instructions: `Triage forwarded VIP Telegram messages in a ${v.tone || "concise"} tone.`,
        action_mode: botToken ? "SEND" : "DRAFT",
        heartbeat_sec: 300,
        daily_action_limit: 40,
        keywords: ["relay", "telegram", "reply", "message", "vip", "inbox"],
        config: { tone: v.tone || "concise", auto_draft_replies: true },
        telegramCredentials: botToken && chatId ? { bot_token: botToken, chat_id: chatId } : undefined,
      };
    },
  },
  {
    id: "webhook_bridge",
    title: "Webhook / n8n / Zapier",
    shortTitle: "Webhook",
    tagline: "Approve a card on your glasses to trigger any external API or workflow.",
    authBadge: "URL + Secret",
    defaultName: "Hook",
    defaultMode: "WEBHOOK",
    defaultLimit: 20,
    defaultHeartbeat: 900,
    securityNote: "Outbound calls run behind a 5-second Undo buffer. Authorization header is masked.",
    fields: [
      {
        key: "webhook_url",
        label: "Outbound Webhook URL",
        type: "url",
        placeholder: "https://hooks.zapier.com/hooks/catch/...",
        required: true,
      },
      {
        key: "action_verb",
        label: "G2 Tap button verb",
        type: "text",
        defaultValue: "Trigger",
        placeholder: "Trigger / Send / Deploy",
        half: true,
      },
      {
        key: "auth_header",
        label: "Authorization Secret (optional)",
        type: "password",
        placeholder: "Bearer sk_... (optional)",
        half: true,
      },
    ],
    buildPreview: (v) => {
      const verb = ((v.action_verb || "Trigger").trim() || "Trigger").toUpperCase();
      return {
        who: "Hook · Automation",
        head: "External trigger awaiting OK",
        ctx: "Tap executes your webhook after 5-second Undo window.",
        gestures: `TAP ${verb} · 5S UNDO`,
      };
    },
    buildPayload: (v, customName) => {
      const verb = (v.action_verb || "Trigger").trim();
      return {
        display_name: (customName || "Hook").trim(),
        role: "Outbound Automation Bridge",
        agent_type: "webhook_bridge",
        instructions: `Trigger configured webhook (${verb}) when approved from Even G2.`,
        action_mode: "WEBHOOK",
        heartbeat_sec: 900,
        daily_action_limit: 20,
        keywords: ["hook", "webhook", "zapier", "n8n", "make", "automation"],
        config: {
          webhook_url: (v.webhook_url || "").trim(),
          action_verb: verb,
          auth_header: (v.auth_header || "").trim(),
        },
      };
    },
  },
];

export function getUseCase(id: string): UseCaseSpec | undefined {
  return USE_CASES.find((u) => u.id === id);
}
