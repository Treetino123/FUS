"""Voice, Dynamic Command Router & Conversational Agent Proposer for Even G2 + Telegram.

- Transcribes 16kHz PCM/WAV (Even G2) and OGG/Opus (Telegram voice notes) via OpenAI Whisper or Gemini 2.5 Flash.
- Dynamically routes natural / colloquial CEO commands across ANY user-created helpers.
- Proposes ready-to-hire helpers + live 576x288 G2 preview cards from a 1-sentence user goal.
"""
import io
import json
import logging
import re
import urllib.parse
import wave
from typing import Any, Dict, List, Optional

from config import Config
from swarm.agents.custom import CRYPTO_ALIASES, EQUITY_ALIASES, is_safe_public_url

logger = logging.getLogger("swarm.router")

LEGACY_AGENT_KEYWORDS = {
    "scout": ["scout", "tender", "ted", "sales", "bid", "offer", "solar", "wind", "treetino", "wattino", "plzeň", "german"],
    "pulse": ["pulse", "crypto", "defi", "eth", "btc", "bitcoin", "ethereum", "sol", "mantle", "yield", "swap"],
    "ticker": ["ticker", "stock", "stocks", "equity", "enph", "fslr", "tsla", "spy", "market", "share"],
    "wire": ["wire", "news", "brief", "headline", "rss", "intel", "digest"],
    "relay": ["relay", "telegram", "message", "team", "reply", "broadcast", "tell"],
}

TYPE_COLLOQUIAL_HINTS = {
    "market_guardrail": ["crypto", "stock", "stocks", "market", "price", "coin", "bitcoin", "btc", "eth", "solana", "nvidia", "apple", "tesla", "portfolio", "ticker", "pulse"],
    "pulse_builtin": ["crypto", "defi", "coin", "bitcoin", "btc", "eth", "ethereum", "solana", "mantle"],
    "ticker_builtin": ["stock", "stocks", "equity", "equities", "shares", "nasdaq", "spy", "tsla"],
    "news_watcher": ["news", "headline", "brief", "intel", "article", "topic", "blog", "reddit", "research", "why", "happened", "update"],
    "page_watcher": ["page", "website", "site", "pricing", "changelog", "url", "http"],
    "telegram_triage": ["telegram", "message", "reply", "inbox", "dm", "chat", "forward"],
    "opportunity_radar": ["tender", "opportunity", "rfp", "procurement", "lead", "client", "bid"],
    "treetino_scout": ["tender", "ted", "sales", "bid", "offer", "solar", "wind", "treetino", "wattino", "german", "czech"],
    "webhook_bridge": ["webhook", "zapier", "make", "n8n", "slack", "automation"],
}


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wraps raw 16-bit mono PCM (from Even G2 4-mic array) into a standard WAV buffer."""
    if pcm_bytes[:4] == b"RIFF" or pcm_bytes[:4] == b"OggS":
        return pcm_bytes
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def transcribe_audio_bytes(audio_bytes: bytes, mime_type: str = "audio/wav") -> str:
    """Transcribes WAV/PCM (Even G2) or OGG (Telegram) audio using OpenAI Whisper or Gemini 2.5 Flash."""
    if not audio_bytes:
        raise ValueError("No audio bytes provided.")

    is_ogg = mime_type.startswith("audio/ogg") or audio_bytes[:4] == b"OggS"
    payload_bytes = audio_bytes if is_ogg else pcm16_to_wav(audio_bytes)
    ext = "ogg" if is_ogg else "wav"
    actual_mime = "audio/ogg" if is_ogg else "audio/wav"

    if Config.OPENAI_API_KEY:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=Config.OPENAI_API_KEY)
            audio_file = io.BytesIO(payload_bytes)
            audio_file.name = f"voice_command.{ext}"
            res = client.audio.transcriptions.create(model="whisper-1", file=audio_file)
            if res.text and res.text.strip():
                return res.text.strip()
        except Exception as e:
            logger.warning("OpenAI Whisper transcription failed: %s", e)

    if Config.GEMINI_API_KEY:
        try:
            import google.generativeai as genai
            genai.configure(api_key=Config.GEMINI_API_KEY)
            model = genai.GenerativeModel("gemini-2.5-flash")
            res = model.generate_content([
                "Transcribe this short executive voice command verbatim. If it is only silence or background noise with no intelligible speech, return EMPTY. Otherwise return ONLY the transcript.",
                {"mime_type": actual_mime, "data": payload_bytes},
            ])
            txt = (res.text or "").strip()
            if txt and txt.upper() != "EMPTY":
                return txt
        except Exception as e:
            logger.warning("Gemini audio transcription failed: %s", e)

    raise ValueError("Voice transcription isn't ready yet — add a Gemini or OpenAI key in Settings, or type your instruction.")


def _match_agent(clause_lower: str, agents: Optional[List[Dict[str, Any]]] = None) -> Optional[str]:
    """Matches a natural-language clause to the best helper in the user's live workspace."""
    if not agents:
        for codename, kws in LEGACY_AGENT_KEYWORDS.items():
            if any(kw in clause_lower for kw in kws):
                return codename
        return None

    # 1. Exact display_name or codename mention wins immediately
    for ag in agents:
        code = (ag.get("codename") or "").lower()
        name = (ag.get("display_name") or "").lower()
        if code and re.search(rf"\b{re.escape(code)}\b", clause_lower):
            return code
        if name and re.search(rf"\b{re.escape(name)}\b", clause_lower):
            return code

    # 2. Score by agent keywords, role words, and agent_type colloquial hints
    best_code = None
    best_score = 0
    for ag in agents:
        code = (ag.get("codename") or "").lower()
        score = 0
        kws = set(str(k).lower() for k in (ag.get("keywords") or []))
        kws.update(TYPE_COLLOQUIAL_HINTS.get((ag.get("agent_type") or "").lower(), []))
        kws.update(w for w in re.findall(r"[a-z]{3,}", (ag.get("role") or "").lower()))
        # Also include configured topics/assets
        cfg = ag.get("config") or {}
        for lst_key in ("topics", "assets", "coins", "symbols"):
            for item in (cfg.get(lst_key) or []):
                kws.add(str(item).lower())
        for kw in kws:
            if len(kw) >= 2 and re.search(rf"\b{re.escape(kw)}\b", clause_lower):
                score += 2 if kw in (ag.get("keywords") or []) else 1
        if score > best_score:
            best_score = score
            best_code = code

    return best_code


def _pick_default_agent(agents: Optional[List[Dict[str, Any]]], prefer_types: tuple[str, ...]) -> str:
    if not agents:
        return "scout" if "treetino_scout" in prefer_types else "relay"
    for ptype in prefer_types:
        for ag in agents:
            if (ag.get("agent_type") or "").lower() == ptype:
                return ag["codename"]
    return agents[0]["codename"]


def _llm_parse_command(text: str, agents: List[Dict[str, Any]]) -> Optional[List[Dict[str, Any]]]:
    """Optional Gemini 2.5 Flash structured intent parser for complex/colloquial multi-helper commands."""
    if not Config.GEMINI_API_KEY or not agents:
        return None
    roster = [
        {
            "codename": a["codename"],
            "name": a["display_name"],
            "role": a["role"],
            "type": a.get("agent_type", "news_watcher"),
            "status": a.get("status", "ACTIVE"),
        }
        for a in agents
    ]
    prompt = (
        "You route spoken/typed commands from a busy user wearing smart glasses to their AI helpers.\n"
        f"Helpers: {json.dumps(roster, ensure_ascii=False)}\n"
        f"User said: \"{text}\"\n"
        "Return ONLY valid JSON array of actions. Allowed action values:\n"
        "- FOCUS_ON (pause everyone / snooze / do not disturb)\n"
        "- FOCUS_OFF (resume everyone / end focus mode)\n"
        "- UNDO_LAST (undo / bring that back / never mind)\n"
        "- BRIEF_ALL (status / what's going on)\n"
        "- PAUSE_AGENT (mute/pause/shut up one helper; set agent=codename)\n"
        "- RESUME_AGENT (wake/unpause one helper; set agent=codename)\n"
        "- APPROVE_TOP (approve/save/send current card)\n"
        "- REJECT_TOP (dismiss/ignore current card)\n"
        "- DIRECTIVE (ask a helper to check/research/do something; set agent=codename, text=clean task)\n"
        'Schema: [{"action": "...", "agent": "<codename or empty>", "text": "<clause>", "snooze_minutes": 0}]'
    )
    try:
        import google.generativeai as genai
        genai.configure(api_key=Config.GEMINI_API_KEY)
        res = genai.GenerativeModel("gemini-2.5-flash").generate_content(prompt)
        raw = (res.text or "").strip()
        m = re.search(r"\[.*\]", raw, flags=re.DOTALL)
        if not m:
            return None
        parsed = json.loads(m.group(0))
        valid_codes = {a["codename"] for a in agents}
        allowed_actions = {
            "FOCUS_ON", "FOCUS_OFF", "UNDO_LAST", "BRIEF_ALL",
            "PAUSE_AGENT", "RESUME_AGENT", "APPROVE_TOP", "REJECT_TOP", "DIRECTIVE",
        }
        cleaned = []
        for item in parsed:
            if not isinstance(item, dict):
                continue
            act = str(item.get("action") or "").upper()
            if act not in allowed_actions:
                continue
            ag = str(item.get("agent") or "").lower()
            if ag and ag not in valid_codes:
                ag = _match_agent(str(item.get("text") or text).lower(), agents) or next(iter(valid_codes))
            cleaned.append({
                "action": act,
                "agent": ag or next(iter(valid_codes)),
                "text": str(item.get("text") or text),
                "snooze_minutes": int(item.get("snooze_minutes") or 0),
            })
        return cleaned or None
    except Exception as e:
        logger.debug("LLM command routing skipped: %s", e)
        return None


def parse_ceo_command(
    text: str,
    agents: Optional[List[Dict[str, Any]]] = None,
    allow_llm: bool = False,
) -> List[Dict[str, Any]]:
    """
    Parses a CEO voice/text command into structured actions across the workspace's live helpers.
    Supports compound directives, Focus Mode, Snooze, Undo, and colloquial helper names.
    """
    clean = (text or "").strip()
    lower = clean.lower()
    if not clean:
        return []

    # 1. Global instant intents (Undo, Focus Mode, Snooze, Brief)
    if any(p in lower for p in ("undo", "bring that back", "bring it back", "never mind", "cancel that")):
        return [{"action": "UNDO_LAST", "agent": _pick_default_agent(agents, ("telegram_triage",)), "text": clean}]

    if any(p in lower for p in ("pause everyone", "pause all", "mute everyone", "mute all", "focus mode", "do not disturb", "snooze everything", "snooze for", "quiet mode")):
        mins = 0
        m = re.search(r"(\d+)\s*(?:min|minute)", lower)
        if m:
            mins = int(m.group(1))
        elif "hour" in lower:
            h = re.search(r"(\d+)\s*hour", lower)
            mins = (int(h.group(1)) if h else 1) * 60
        if "off" in lower or "end focus" in lower or "stop focus" in lower:
            return [{"action": "FOCUS_OFF", "agent": "", "text": clean}]
        return [{"action": "FOCUS_ON", "agent": "", "text": clean, "snooze_minutes": mins}]

    if any(p in lower for p in ("resume everyone", "resume all", "unpause all", "wake everyone", "back online")):
        return [{"action": "FOCUS_OFF", "agent": "", "text": clean}]

    if lower in ("/swarm", "status", "swarm status", "brief", "/brief", "what's up", "whats up"):
        return [{"action": "BRIEF_ALL", "agent": _pick_default_agent(agents, ("telegram_triage",)), "text": clean}]

    # 1b. Hands-free voice hiring from Even G2 glasses + R1 ring (no Web UI required)
    hire_triggers = ("hire ", "add agent", "add an agent", "create agent", "create an agent", "set up ", "setup ", "new agent", "new employee")
    if any(p in lower for p in hire_triggers) or (not agents and any(w in lower for w in ("watch ", "monitor ", "track ", "alert me", "wallet", "twitter", "my x", "bitcoin", "telegram"))):
        return [{"action": "HIRE_AGENT", "agent": "", "text": clean}]

    # 2. Compound clause parsing ("Pause Pulse and ask Scout for German tenders")
    clauses = [c.strip() for c in re.split(r"\s+(?:and|then)\s+|;\s*", clean, flags=re.IGNORECASE) if c.strip()]
    actions: List[Dict[str, Any]] = []
    ambiguous = False

    for clause in clauses:
        cl = clause.lower()
        matched_agent = _match_agent(cl, agents)

        if any(k in f" {cl} " for k in (" pause ", " mute ", " silence ", " shut up ", " stop ")) or cl.startswith(("pause ", "mute ", "silence ", "shut up ")):
            if not matched_agent:
                ambiguous = True
            actions.append({
                "action": "PAUSE_AGENT",
                "agent": matched_agent or _pick_default_agent(agents, ("market_guardrail", "pulse_builtin")),
                "text": clause,
            })
        elif cl.startswith(("resume ", "start ", "wake ", "unmute ", "unpause ")) or any(k in cl for k in ("resume ", "wake up ", "unmute ")):
            if not matched_agent:
                ambiguous = True
            actions.append({
                "action": "RESUME_AGENT",
                "agent": matched_agent or _pick_default_agent(agents, ("news_watcher", "treetino_scout")),
                "text": clause,
            })
        elif cl.startswith(("approve", "save this", "send this", "draft this")):
            actions.append({"action": "APPROVE_TOP", "agent": matched_agent or _pick_default_agent(agents, ("telegram_triage",)), "text": clause})
        elif cl.startswith(("reject", "dismiss", "ignore", "skip")):
            actions.append({"action": "REJECT_TOP", "agent": matched_agent or _pick_default_agent(agents, ("telegram_triage",)), "text": clause})
        else:
            if not matched_agent:
                ambiguous = True
            actions.append({
                "action": "DIRECTIVE",
                "agent": matched_agent or _pick_default_agent(agents, ("news_watcher", "treetino_scout")),
                "text": clause,
            })

    # If colloquial phrasing couldn't match deterministically and LLM routing is enabled, ask Gemini 3.8 Flash
    if ambiguous and allow_llm and agents:
        llm_actions = _llm_parse_command(clean, agents)
        if llm_actions:
            return llm_actions

    return actions or [{"action": "DIRECTIVE", "agent": _pick_default_agent(agents, ("news_watcher",)), "text": clean}]


def _build_preview_card(spec: Dict[str, Any]) -> Dict[str, str]:
    """Generates a realistic 576x288 Even G2 preview card so users see what their helper will look like."""
    atype = spec.get("agent_type", "news_watcher")
    name = spec.get("display_name", "Helper")
    cfg = spec.get("config") or {}
    if atype == "market_guardrail":
        assets = cfg.get("assets") or ["Bitcoin"]
        pct = cfg.get("alert_pct", 4.0)
        return {
            "eyebrow": f"{name} · 1 of 1",
            "headline": f"{assets[0]} crossed your {pct:.0f}% guardrail",
            "context": f"Watching {', '.join(assets[:3])} · Quiet when calm",
            "action_verb": "Save",
        }
    if atype == "page_watcher":
        label = cfg.get("label") or "Watched page"
        return {
            "eyebrow": f"{name} · 1 of 1",
            "headline": f"Updated: {label[:30]}",
            "context": "Key change detected on page · Link saved on tap",
            "action_verb": "Save",
        }
    if atype == "opportunity_radar" or atype == "treetino_scout":
        countries = ", ".join((cfg.get("countries") or ["DE", "CZ"])[:3])
        return {
            "eyebrow": f"{name} · 1 of 1",
            "headline": f"New public tender ({countries})",
            "context": "Draft reply prepared · Safe Draft-First mode",
            "action_verb": "Draft",
        }
    if atype == "x_watcher":
        handles = cfg.get("handles") or ["yourhandle"]
        first = str(handles[0]).lstrip("@")
        return {
            "eyebrow": f"{name} · 1 of 1",
            "headline": f"@{first}: New post detected",
            "context": "Compressed to 1 line · Add X Bearer Token for API v2",
            "action_verb": "Save post",
        }
    if atype == "wallet_watcher":
        chain = str(cfg.get("chain") or "ethereum").title()
        addr = str(cfg.get("address") or "0x71C…3a9")
        short = f"{addr[:6]}…{addr[-4:]}" if len(addr) > 12 else addr
        thresh = int(float(cfg.get("alert_usd") or 250))
        return {
            "eyebrow": f"{name} · 1 of 1",
            "headline": f"{chain} {short}: Balance move",
            "context": f"Read-only on-chain guard · Alerts ≥ ${thresh} move",
            "action_verb": "Log snapshot",
        }
    if atype == "telegram_triage":
        return {
            "eyebrow": f"{name} · 1 of 1",
            "headline": "Client: Can we move to 3pm?",
            "context": "Draft: 3pm works — see you then. (5s Undo)",
            "action_verb": "Draft" if spec.get("action_mode") == "DRAFT" else "Send",
        }
    topics = cfg.get("topics") or ["your topic"]
    return {
        "eyebrow": f"{name} · 1 of 1",
        "headline": f"Key update on {topics[0][:24]}",
        "context": "Distilled to 1 line · Tap saves brief & source link",
        "action_verb": "Save",
    }


def propose_agents_from_goal(goal: str) -> List[Dict[str, Any]]:
    """
    Conversational Hiring: turns a 1-sentence plain-English goal into 1–3 ready-to-hire
    helpers with realistic 576x288 G2 preview cards (zero technical jargon).
    """
    text = (goal or "").strip()
    if not text:
        return []
    low = text.lower()
    proposals: List[Dict[str, Any]] = []

    # 0a. Detect X / Twitter monitoring -> X Watcher
    x_handles = [h.lstrip("@") for h in re.findall(r"@([A-Za-z0-9_]{2,20})", text)]
    wants_x = bool(x_handles) or bool(re.search(r"\b(twitter|tweet|tweets|my x|x account|x timeline|x mentions|x\.com)\b", low))
    if wants_x:
        spec = {
            "display_name": "X Radar",
            "role": f"Monitors @{', @'.join(x_handles[:2])}" if x_handles else "X / Twitter Monitor",
            "agent_type": "x_watcher",
            "instructions": text[:280],
            "action_mode": "SAVE",
            "heartbeat_sec": 600,
            "daily_action_limit": 12,
            "keywords": ["x", "twitter", "tweet", "post", "mentions"] + [h.lower() for h in x_handles],
            "config": {"handles": x_handles, "bearer_token": "", "keywords": []},
        }
        spec["preview_card"] = _build_preview_card(spec)
        proposals.append(spec)

    # 0b. Detect Crypto Wallet monitoring -> Wallet Watcher
    evm_addrs = re.findall(r"\b0x[a-fA-F0-9]{12,42}\b", text)
    wants_wallet = bool(evm_addrs) or any(w in low for w in ("wallet", "metamask", "phantom", "ledger", "trezor", "on-chain", "onchain", "eth address", "sol address", "btc address"))
    if wants_wallet:
        chain = "ethereum"
        if "solana" in low or "sol " in low or "phantom" in low:
            chain = "solana"
        elif "base" in low:
            chain = "base"
        elif "arbitrum" in low or "arb" in low:
            chain = "arbitrum"
        elif "polygon" in low or "matic" in low:
            chain = "polygon"
        elif "bitcoin" in low or "btc" in low:
            chain = "bitcoin"
        addr = evm_addrs[0] if evm_addrs else ""
        spec = {
            "display_name": "Vault",
            "role": f"{chain.title()} Wallet Guard",
            "agent_type": "wallet_watcher",
            "instructions": text[:280],
            "action_mode": "SAVE",
            "heartbeat_sec": 300,
            "daily_action_limit": 10,
            "keywords": ["wallet", "vault", "balance", "transfer", chain],
            "config": {"chain": chain, "address": addr, "alert_usd": 250, "rpc_url": ""},
        }
        spec["preview_card"] = _build_preview_card(spec)
        proposals.append(spec)

    # 1. Detect explicit URL -> Page Watcher
    urls = re.findall(r"https?://\S+", text)
    for u in urls[:1]:
        clean_url = u.rstrip(".,)")
        host = urllib.parse.urlparse(clean_url).hostname or "Website"
        label = host.replace("www.", "").split(".")[0].title()
        spec = {
            "display_name": f"{label} Watch",
            "role": f"Monitors {host} for changes",
            "agent_type": "page_watcher",
            "instructions": text[:280],
            "action_mode": "SAVE",
            "heartbeat_sec": 3600,
            "daily_action_limit": 5,
            "keywords": [label.lower(), "watch", "page", "website", "pricing"],
            "config": {"url": clean_url, "label": label},
            "valid_url": is_safe_public_url(clean_url),
        }
        spec["preview_card"] = _build_preview_card(spec)
        proposals.append(spec)

    # 2. Detect crypto / stock / FX assets -> Market Guardrail
    found_assets: List[str] = []
    for k in (*CRYPTO_ALIASES.keys(), *EQUITY_ALIASES.keys()):
        if re.search(rf"\b{re.escape(k)}\b", low):
            pretty = EQUITY_ALIASES[k][1] if k in EQUITY_ALIASES else k.title() if len(k) > 3 else CRYPTO_ALIASES[k][1]
            if pretty not in found_assets:
                found_assets.append(pretty)
    # Also check uppercase ticker symbols (e.g. AAPL, NVDA) excluding common words & standalone FX parts
    stop_caps = {
        "I", "AI", "EU", "US", "UK", "CEO", "G2", "RSS", "URL", "OR", "AND", "IF", "MY", "TO", "ON", "IN",
        "EUR", "USD", "GBP", "CZK", "JPY", "CHF", "CAD", "AUD", "VIP", "API", "POS",
    }
    matched_fx_parts = {
        part for a in found_assets if "/" in a for part in a.upper().split("/")
    }
    for m in re.findall(r"\b[A-Z]{2,5}\b", text):
        if m not in stop_caps and m not in matched_fx_parts and m not in found_assets:
            if m.lower() in CRYPTO_ALIASES or m.lower() in EQUITY_ALIASES or any(w in low for w in ("stock", "share", "drop", "moves", "price", "crypto", "%")):
                found_assets.append(m)

    if found_assets or any(w in low for w in ("crypto", "bitcoin", "stock", "stocks", "portfolio", "price")):
        pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%", low)
        threshold = float(pct_match.group(1)) if pct_match else 4.0
        assets = found_assets[:5] or ["Bitcoin", "Apple", "S&P 500"]
        spec = {
            "display_name": "Markets",
            "role": f"Alerts only on {threshold:.0f}%+ moves",
            "agent_type": "market_guardrail",
            "instructions": text[:280],
            "action_mode": "SAVE",
            "heartbeat_sec": 600,
            "daily_action_limit": 6,
            "keywords": ["markets", "crypto", "stock", "price"] + [a.lower() for a in assets],
            "config": {"assets": assets, "alert_pct": threshold},
        }
        spec["preview_card"] = _build_preview_card(spec)
        proposals.append(spec)

    # 3. Detect Telegram / VIP replies -> Telegram Triage
    if any(w in low for w in ("telegram", "client message", "vip message", "reply to", "inbox")):
        spec = {
            "display_name": "Relay",
            "role": "Telegram Reply Assistant",
            "agent_type": "telegram_triage",
            "instructions": text[:280],
            "action_mode": "DRAFT",
            "heartbeat_sec": 300,
            "daily_action_limit": 30,
            "keywords": ["relay", "telegram", "reply", "message", "client"],
            "config": {"tone": "concise", "auto_draft_replies": True},
        }
        spec["preview_card"] = _build_preview_card(spec)
        proposals.append(spec)

    # 4. Detect EU tenders / RFPs -> Opportunity Radar or Treetino Scout
    if any(w in low for w in ("tender", "procurement", "rfp", "treetino")):
        is_treetino = "treetino" in low or "solar" in low or "wind" in low
        spec = {
            "display_name": "Scout" if is_treetino else "Radar",
            "role": "EU Energy Tenders & Bids" if is_treetino else "EU Public Tenders Radar",
            "agent_type": "treetino_scout" if is_treetino else "opportunity_radar",
            "instructions": text[:280],
            "action_mode": "DRAFT",
            "heartbeat_sec": 900,
            "daily_action_limit": 10,
            "keywords": ["scout", "radar", "tender", "bid", "sales"],
            "config": {"countries": ["CZ", "DE", "AT"], "limit": 3},
        }
        spec["preview_card"] = _build_preview_card(spec)
        proposals.append(spec)

    # 5. Detect news / topic / launch / competitor watching (or fallback if nothing else matched)
    explicit_news = any(w in low for w in ("news", "launch", "competitor", "brief", "article", "regulation"))
    wants_news = (
        not proposals
        or explicit_news
        or (not wants_x and not wants_wallet and any(w in low for w in ("watch", "update", "about", "track")))
    )
    if wants_news:
        # Extract clean topic phrases by stripping market/command boilerplate
        topic_clause = re.sub(r"https?://\S+", "", text)
        topic_clause = re.sub(
            r"(?:alert|tell|notify|let)\s+me\s+(?:if|when)\s+[^,;]+?(?:and\s+|$)",
            "",
            topic_clause,
            flags=re.IGNORECASE,
        ).strip(" ,.;")
        topic_clause = re.sub(
            r"^(?:and\s+)?(?:watch|track|follow|monitor|check)\s+(?:for\s+)?(?:any\s+)?(?:news\s+)?(?:about|on)?\s*",
            "",
            topic_clause,
            flags=re.IGNORECASE,
        ).strip(" ,.;")
        topics = [t.strip() for t in re.split(r"\s+and\s+|,\s*", topic_clause) if len(t.strip()) >= 3][:3]
        if not topics:
            topics = [text[:48]]
        # Avoid creating a duplicate news helper if the entire sentence was purely a market threshold request
        pure_market = len(proposals) > 0 and all(t.lower() in (*CRYPTO_ALIASES.keys(), *EQUITY_ALIASES.keys()) for t in topics)
        if not pure_market:
            spec = {
                "display_name": "Intel",
                "role": f"Watches {', '.join(topics[:2])}"[:64],
                "agent_type": "news_watcher",
                "instructions": text[:280],
                "action_mode": "SAVE",
                "heartbeat_sec": 1800,
                "daily_action_limit": 8,
                "keywords": ["intel", "news", "brief", "watch"] + [w.lower() for t in topics for w in t.split()[:2]],
                "config": {"topics": topics, "feeds": []},
            }
            spec["preview_card"] = _build_preview_card(spec)
            proposals.append(spec)

    return proposals[:4]
