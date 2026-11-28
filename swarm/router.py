"""CEO Voice & Command Router for Even Realities G2 (16kHz PCM) & Telegram.

Transcribes voice audio (Gemini / OpenAI if configured) and routes multi-agent
CEO commands to the right employees in the swarm.
"""
import io
import logging
import re
import wave
from typing import Any, Dict, List, Optional
from config import Config

logger = logging.getLogger("swarm.router")

AGENT_KEYWORDS = {
    "scout": ["scout", "tender", "ted", "sales", "bid", "offer", "solar", "wind", "treetino", "wattino", "plzeň", "german"],
    "pulse": ["pulse", "crypto", "defi", "eth", "btc", "bitcoin", "ethereum", "sol", "mantle", "yield", "swap"],
    "ticker": ["ticker", "stock", "stocks", "equity", "enph", "fslr", "tsla", "spy", "market", "share"],
    "wire": ["wire", "news", "brief", "headline", "rss", "intel", "digest"],
    "relay": ["relay", "telegram", "message", "team", "reply", "broadcast", "tell"],
}


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wraps raw 16-bit mono PCM (from Even G2 4-mic array) into a standard WAV buffer."""
    if pcm_bytes[:4] == b"RIFF":
        return pcm_bytes
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def transcribe_audio_bytes(audio_bytes: bytes) -> str:
    """Transcribes WAV/PCM audio using OpenAI Whisper or Gemini. Fails explicitly if no transcript is produced."""
    if not audio_bytes:
        raise ValueError("No audio bytes provided.")
    wav_bytes = pcm16_to_wav(audio_bytes)

    if Config.OPENAI_API_KEY:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=Config.OPENAI_API_KEY)
            audio_file = io.BytesIO(wav_bytes)
            audio_file.name = "g2_command.wav"
            res = client.audio.transcriptions.create(model="whisper-1", file=audio_file)
            if res.text and res.text.strip():
                return res.text.strip()
        except Exception as e:
            logger.warning("OpenAI Whisper transcription failed: %s", e)

    if Config.GEMINI_API_KEY:
        try:
            import google.generativeai as genai
            genai.configure(api_key=Config.GEMINI_API_KEY)
            model = genai.GenerativeModel("gemini-3.8-flash")
            res = model.generate_content([
                "Transcribe this short executive voice command verbatim. Return ONLY the transcript.",
                {"mime_type": "audio/wav", "data": wav_bytes},
            ])
            if res.text and res.text.strip():
                return res.text.strip()
        except Exception as e:
            logger.warning("Gemini audio transcription failed: %s", e)

    raise ValueError("Voice transcription failed: configure a valid OPENAI_API_KEY or GEMINI_API_KEY in .env.")


def parse_ceo_command(text: str) -> List[Dict[str, Any]]:
    """
    Parses a CEO command into one or more structured actions across employees.
    Supports compound directives (e.g. 'Pause Pulse and ask Scout for German tenders').
    """
    clean = (text or "").strip()
    lower = clean.lower()

    # Global slash / meta commands
    if lower in ("/swarm", "status", "swarm status", "brief", "/brief"):
        return [{"action": "BRIEF_ALL", "agent": "relay", "text": clean}]

    # Split compound clauses ("... and ...", "...; ...")
    clauses = [c.strip() for c in re.split(r"\s+(?:and|then)\s+|;\s*", clean, flags=re.IGNORECASE) if c.strip()]
    actions: List[Dict[str, Any]] = []

    for clause in clauses:
        cl = clause.lower()
        matched_agent = _match_agent(cl)

        if cl.startswith("pause ") or " pause " in f" {cl} ":
            actions.append({"action": "PAUSE_AGENT", "agent": matched_agent or "pulse", "text": clause})
        elif cl.startswith(("resume ", "start ", "wake ")) or any(k in cl for k in ("resume ", "wake up ")):
            actions.append({"action": "RESUME_AGENT", "agent": matched_agent or "scout", "text": clause})
        elif cl.startswith("approve"):
            actions.append({"action": "APPROVE_TOP", "agent": matched_agent or "relay", "text": clause})
        elif cl.startswith(("reject", "dismiss")):
            actions.append({"action": "REJECT_TOP", "agent": matched_agent or "relay", "text": clause})
        else:
            actions.append({"action": "DIRECTIVE", "agent": matched_agent or "scout", "text": clause})

    return actions or [{"action": "DIRECTIVE", "agent": "relay", "text": clean}]


def _match_agent(clause_lower: str) -> Optional[str]:
    for codename, kws in AGENT_KEYWORDS.items():
        if any(kw in clause_lower for kw in kws):
            return codename
    return None
