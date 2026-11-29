"""Universal Zero-Key Signal-Only Agent Drivers for Non-Technical Users.

Covers:
- news_watcher: Google News topics + custom RSS/Atom/Substack/Reddit feeds -> Saved Briefs
- market_guardrail: Unified crypto + stocks + FX resolved from plain English -> Signal-gated alerts
- page_watcher: Public website change monitor (SSRF-safe) -> Change Briefs
- opportunity_radar: Generalized EU TED tenders by country + keyword -> Outreach Drafts
- webhook_bridge: No-code Zapier / Make / n8n / Slack outbound action (SSRF-safe)
"""
import hashlib
import ipaddress
import logging
import re
import socket
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import requests

from swarm.agents.base import BaseAgent

logger = logging.getLogger("swarm.custom")

# Common human-name -> CoinGecko ID map (zero API key)
CRYPTO_ALIASES: Dict[str, Tuple[str, str]] = {
    "bitcoin": ("bitcoin", "BTC"),
    "btc": ("bitcoin", "BTC"),
    "ethereum": ("ethereum", "ETH"),
    "eth": ("ethereum", "ETH"),
    "ether": ("ethereum", "ETH"),
    "solana": ("solana", "SOL"),
    "sol": ("solana", "SOL"),
    "mantle": ("mantle", "MNT"),
    "mnt": ("mantle", "MNT"),
    "dogecoin": ("dogecoin", "DOGE"),
    "doge": ("dogecoin", "DOGE"),
    "xrp": ("ripple", "XRP"),
    "ripple": ("ripple", "XRP"),
    "cardano": ("cardano", "ADA"),
    "ada": ("cardano", "ADA"),
    "avalanche": ("avalanche-2", "AVAX"),
    "avax": ("avalanche-2", "AVAX"),
    "chainlink": ("chainlink", "LINK"),
    "link": ("chainlink", "LINK"),
    "sui": ("sui", "SUI"),
    "ton": ("the-open-network", "TON"),
    "toncoin": ("the-open-network", "TON"),
    "bnb": ("binancecoin", "BNB"),
    "usdc": ("usd-coin", "USDC"),
}

# Common human-name -> Yahoo Finance symbol map (zero API key)
EQUITY_ALIASES: Dict[str, Tuple[str, str]] = {
    "apple": ("AAPL", "Apple"),
    "aapl": ("AAPL", "Apple"),
    "nvidia": ("NVDA", "Nvidia"),
    "nvda": ("NVDA", "Nvidia"),
    "tesla": ("TSLA", "Tesla"),
    "tsla": ("TSLA", "Tesla"),
    "microsoft": ("MSFT", "Microsoft"),
    "msft": ("MSFT", "Microsoft"),
    "google": ("GOOGL", "Google"),
    "alphabet": ("GOOGL", "Google"),
    "googl": ("GOOGL", "Google"),
    "amazon": ("AMZN", "Amazon"),
    "amzn": ("AMZN", "Amazon"),
    "meta": ("META", "Meta"),
    "facebook": ("META", "Meta"),
    "netflix": ("NFLX", "Netflix"),
    "amd": ("AMD", "AMD"),
    "enphase": ("ENPH", "Enphase"),
    "enph": ("ENPH", "Enphase"),
    "first solar": ("FSLR", "First Solar"),
    "fslr": ("FSLR", "First Solar"),
    "s&p 500": ("SPY", "S&P 500"),
    "s&p": ("SPY", "S&P 500"),
    "sp500": ("SPY", "S&P 500"),
    "spy": ("SPY", "S&P 500"),
    "nasdaq": ("QQQ", "Nasdaq 100"),
    "qqq": ("QQQ", "Nasdaq 100"),
    "gold": ("GC=F", "Gold"),
    "silver": ("SI=F", "Silver"),
    "oil": ("CL=F", "Crude Oil"),
    "natural gas": ("NG=F", "Natural Gas"),
    "copper": ("HG=F", "Copper"),
    "coffee": ("KC=F", "Coffee"),
    "arabica": ("KC=F", "Arabica Coffee"),
    "coffee bean": ("KC=F", "Coffee"),
    "coffee beans": ("KC=F", "Coffee"),
    "cocoa": ("CC=F", "Cocoa"),
    "sugar": ("SB=F", "Sugar"),
    "wheat": ("ZW=F", "Wheat"),
    "starbucks": ("SBUX", "Starbucks"),
    "sbux": ("SBUX", "Starbucks"),
    "eur/usd": ("EURUSD=X", "EUR/USD"),
    "euro to dollar": ("EURUSD=X", "EUR/USD"),
    "eurusd": ("EURUSD=X", "EUR/USD"),
    "usd/czk": ("USDCZK=X", "USD/CZK"),
    "eur/czk": ("EURCZK=X", "EUR/CZK"),
    "gbp/usd": ("GBPUSD=X", "GBP/USD"),
}


def is_safe_public_url(url: str) -> bool:
    """Blocks non-HTTP(S) schemes and private/loopback/link-local hosts to prevent SSRF."""
    try:
        parsed = urllib.parse.urlparse((url or "").strip())
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        host = parsed.hostname.lower()
        if host in ("localhost", "127.0.0.1", "0.0.0.0", "::1") or host.endswith(".local"):
            return False
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except Exception:
        return False


def classify_market_assets(raw_assets: List[str]) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str]]]:
    """Resolves plain-English asset names into (crypto_list[(coingecko_id, sym)], equity_list[(symbol, label)])."""
    cryptos: List[Tuple[str, str]] = []
    equities: List[Tuple[str, str]] = []
    seen_c, seen_e = set(), set()

    for raw in raw_assets or []:
        name = str(raw).strip()
        if not name:
            continue
        low = name.lower()
        if low in CRYPTO_ALIASES:
            cid, sym = CRYPTO_ALIASES[low]
            if cid not in seen_c:
                seen_c.add(cid)
                cryptos.append((cid, sym))
            continue
        if low in EQUITY_ALIASES:
            sym, label = EQUITY_ALIASES[low]
            if sym not in seen_e:
                seen_e.add(sym)
                equities.append((sym, label))
            continue
        # If looks like an equity ticker (1-5 uppercase letters or FX =X)
        if re.fullmatch(r"[A-Za-z]{1,5}(\.[A-Za-z]{1,2}|=X|=F)?", name):
            sym = name.upper()
            if sym not in seen_e:
                seen_e.add(sym)
                equities.append((sym, sym))
            continue
        # Try lightweight Yahoo Finance search for arbitrary company names
        try:
            r = requests.get(
                "https://query1.finance.yahoo.com/v1/finance/search",
                params={"q": name, "quotesCount": 1, "newsCount": 0},
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=4,
            )
            if r.status_code == 200:
                quotes = r.json().get("quotes") or []
                if quotes and quotes[0].get("symbol"):
                    sym = quotes[0]["symbol"].upper()
                    label = quotes[0].get("shortname") or sym
                    if sym not in seen_e:
                        seen_e.add(sym)
                        equities.append((sym, label[:16]))
                    continue
        except Exception:
            pass
        # Fallback: treat as symbol guess
        sym = re.sub(r"[^A-Za-z0-9]", "", name).upper()[:6]
        if sym and sym not in seen_e:
            seen_e.add(sym)
            equities.append((sym, name[:16]))

    return cryptos, equities


def _gemini_compress(prompt: str, max_chars: int = 240) -> Optional[str]:
    from config import Config
    if not Config.GEMINI_API_KEY:
        return None
    try:
        import google.generativeai as genai
        genai.configure(api_key=Config.GEMINI_API_KEY)
        res = genai.GenerativeModel("gemini-2.5-flash").generate_content(prompt)
        txt = (res.text or "").strip()
        return txt[:max_chars] if txt else None
    except Exception:
        return None


def _trim_headline(text: str, max_len: int = 44) -> str:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if len(clean) <= max_len:
        return clean
    cut = clean[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut if len(cut) >= max_len // 2 else clean[: max_len - 1]) + "…"


class NewsWatcherAgent(BaseAgent):
    """Watches plain-English topics (Google News RSS) or pasted RSS/Substack/Reddit feeds."""

    codename = "news_watcher"
    display_name = "Intel"

    def _parse_rss_items(self, xml_bytes: bytes, max_items: int = 3) -> List[Dict[str, str]]:
        root = ET.fromstring(xml_bytes)
        items: List[Dict[str, str]] = []
        # RSS 2.0
        for item in root.findall(".//item")[:max_items]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            source = (item.findtext("source") or "News").strip()
            if title and link:
                items.append({"title": title, "link": link, "source": source})
        if items:
            return items
        # Atom (Substack, Reddit, blogs)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//a:entry", ns)[:max_items]:
            title = (entry.findtext("a:title", default="", namespaces=ns) or "").strip()
            link_el = entry.find("a:link", ns)
            link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
            if title and link:
                items.append({"title": title, "link": link, "source": "Feed"})
        return items

    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        topics = [str(t).strip() for t in (config.get("topics") or []) if str(t).strip()]
        feeds = [str(f).strip() for f in (config.get("feeds") or []) if str(f).strip()]
        instructions = str(config.get("_instructions") or "").strip()
        if not topics and not feeds:
            topics = ["AI wearables", "technology"]

        urls: List[str] = []
        if topics:
            query = urllib.parse.quote(" OR ".join(f'"{t}"' for t in topics[:3]))
            urls.append(f"https://news.google.com/rss/search?q={query}&hl=en&gl=US&ceid=US:en")
        for f in feeds[:2]:
            if is_safe_public_url(f):
                urls.append(f)

        collected: List[Dict[str, str]] = []
        for u in urls:
            try:
                resp = requests.get(u, timeout=8, headers={"User-Agent": "HeadsUpCEO/2.0"})
                resp.raise_for_status()
                collected.extend(self._parse_rss_items(resp.content, max_items=2))
            except Exception as e:
                logger.warning("NewsWatcher fetch failed (%s): %s", u[:60], e)

        cards: List[Dict[str, Any]] = []
        for item in collected[:2]:
            title = re.sub(r"\s+-\s+[^-]+$", "", item["title"]).strip() or item["title"]
            link = item["link"]
            source = item["source"]
            digest = hashlib.sha256(link.encode("utf-8")).hexdigest()[:12]
            why = f"From {source}"
            if instructions:
                why = f"{source} · Matches your watch"
            cards.append({
                "external_key": f"news_{digest}",
                "priority": "NORMAL",
                "headline": _trim_headline(title, 44),
                "hud_lines": [
                    _trim_headline(why, 48),
                    _trim_headline(title, 48),
                    "Tap to save brief & link",
                ],
                "full_detail": f"{item['title']}\nSource: {source}\nLink: {link}",
                "proposed_action_type": "SAVE_BRIEF",
                "action_verb": "Save",
                "action_mode": "SAVE",
                "proposed_payload": {"title": item["title"], "source": source, "link": link},
            })
        return cards

    def execute_with_artifact(
        self, decision: Dict[str, Any], note: str = "", agent_row: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        payload = decision.get("proposed_payload") or {}
        title = payload.get("title") or decision.get("headline", "Saved Brief")
        source = payload.get("source") or "News"
        link = payload.get("link") or ""
        name = (agent_row or {}).get("display_name") or self.display_name
        content = f"{title}\n\nSource: {source}"
        if note:
            content += f"\nYour note: {note}"
        artifact = {
            "kind": "SAVED_BRIEF",
            "title": title,
            "content": content,
            "source_url": link,
            "metadata": {"source": source},
            "status": "READY",
        }
        return f"{name} saved brief to your Saved tab.", artifact

    def handle_directive(self, directive: str, config: Dict[str, Any]) -> Dict[str, Any]:
        # Extract topic cleanly from natural questions ("check why bitcoin is dropping", "news about stripe")
        cleaned = re.sub(
            r"^(?:ask|tell)?\s*\w*\s*(?:to\s+)?(?:check|search|find|watch|news\s+about|what'?s\s+new\s+with|why\s+is)\s+",
            "",
            directive.strip(),
            flags=re.IGNORECASE,
        ).strip(" ?.!") or directive.strip()[:60]
        cards = self.heartbeat({"topics": [cleaned[:60]], "feeds": [], "_manual": True})
        if cards:
            return {
                "reply": f"Pulled {len(cards)} live update(s) on '{cleaned[:36]}' to your glasses.",
                "decisions": cards,
            }
        return {"reply": f"No fresh live headlines found for '{cleaned[:36]}' right now.", "decisions": []}


class MarketGuardrailAgent(BaseAgent):
    """Unified signal-only Crypto + Stocks + FX guardrail using plain-English asset names."""

    codename = "market_guardrail"
    display_name = "Markets"

    def _fetch_crypto(self, cryptos: List[Tuple[str, str]]) -> List[Dict[str, Any]]:
        if not cryptos:
            return []
        ids = ",".join(c[0] for c in cryptos)
        url = (
            f"https://api.coingecko.com/api/v3/simple/price"
            f"?ids={ids}&vs_currencies=usd&include_24hr_change=true"
        )
        resp = requests.get(url, timeout=8, headers={"Accept": "application/json"})
        resp.raise_for_status()
        data = resp.json()
        out = []
        for cid, sym in cryptos:
            info = data.get(cid)
            if not info or "usd" not in info:
                continue
            price = float(info.get("usd", 0.0))
            chg = float(info.get("usd_24h_change") or 0.0)
            out.append({"symbol": sym, "label": sym, "price": price, "pct": chg, "kind": "crypto"})
        return out

    def _fetch_equities(self, equities: List[Tuple[str, str]]) -> List[Dict[str, Any]]:
        out = []
        for sym, label in equities[:6]:
            try:
                url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=1d&interval=1d"
                resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
                resp.raise_for_status()
                meta = resp.json()["chart"]["result"][0]["meta"]
                price = float(meta["regularMarketPrice"])
                prev = float(meta.get("chartPreviousClose") or price)
                pct = ((price - prev) / prev * 100.0) if prev else 0.0
                out.append({"symbol": sym, "label": label, "price": price, "pct": pct, "kind": "equity"})
            except Exception as e:
                logger.warning("MarketGuardrail equity fetch failed for %s: %s", sym, e)
        return out

    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        raw_assets = config.get("assets") or config.get("symbols") or config.get("coins") or ["Bitcoin", "Apple", "S&P 500"]
        alert_pct = float(config.get("alert_pct", 4.0))
        is_manual = bool(config.get("_manual"))

        cryptos, equities = classify_market_assets(raw_assets)
        quotes: List[Dict[str, Any]] = []
        try:
            quotes.extend(self._fetch_crypto(cryptos))
        except Exception as e:
            logger.warning("MarketGuardrail crypto fetch failed: %s", e)
        quotes.extend(self._fetch_equities(equities))

        if not quotes:
            return []

        quotes.sort(key=lambda q: abs(q["pct"]), reverse=True)
        movers = [q for q in quotes if abs(q["pct"]) >= alert_pct]

        # Signal-only contract: stay silent on background heartbeats unless threshold is crossed
        if not movers and not is_manual:
            return []

        top = movers[0] if movers else quotes[0]
        sign = "+" if top["pct"] >= 0 else ""
        price_str = f"${top['price']:,.0f}" if top["price"] >= 100 else f"${top['price']:,.2f}"
        crossed = abs(top["pct"]) >= alert_pct
        formatted = []
        for q in quotes[:4]:
            qp = f"${q['price']:,.0f}" if q["price"] >= 100 else f"${q['price']:,.2f}"
            qs = "+" if q["pct"] >= 0 else ""
            formatted.append(f"{q['label']} {qp} ({qs}{q['pct']:.1f}%)")
        hour_key = datetime.now().strftime("%Y%m%d%H")
        ext_key = f"mkt_{top['symbol']}_{hour_key}" + ("_snap" if is_manual and not crossed else "")

        context_line = (
            f"Crossed your {alert_pct:.1f}% guardrail"
            if crossed
            else f"All calm · within your {alert_pct:.1f}% guardrail"
        )
        return [{
            "external_key": ext_key,
            "priority": "URGENT" if crossed else "NORMAL",
            "headline": f"{top['label']} {price_str} ({sign}{top['pct']:.1f}%)",
            "hud_lines": [
                context_line,
                " · ".join(formatted[:2])[:52],
                " · ".join(formatted[2:4])[:52] if len(formatted) > 2 else "Tap to save snapshot",
            ],
            "full_detail": f"Market Guardrail ({alert_pct:.1f}% threshold):\n" + "\n".join(f"• {f}" for f in formatted),
            "proposed_action_type": "MARKET_SNAPSHOT",
            "action_verb": "Save",
            "action_mode": "SAVE",
            "proposed_payload": {"top": top, "quotes": quotes, "alert_pct": alert_pct, "crossed": crossed},
        }]

    def execute_with_artifact(
        self, decision: Dict[str, Any], note: str = "", agent_row: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        name = (agent_row or {}).get("display_name") or self.display_name
        artifact = {
            "kind": "SAVED_BRIEF",
            "title": decision.get("headline", "Market Alert"),
            "content": decision.get("full_detail", "") + (f"\n\nYour note: {note}" if note else ""),
            "source_url": "",
            "metadata": decision.get("proposed_payload") or {},
            "status": "READY",
        }
        return f"{name} saved market alert to your Saved tab.", artifact

    def handle_directive(self, directive: str, config: Dict[str, Any]) -> Dict[str, Any]:
        # Allow asking about a specific asset on the fly ("check Nvidia and Solana")
        mentioned = [k for k in (*CRYPTO_ALIASES.keys(), *EQUITY_ALIASES.keys()) if re.search(rf"\b{re.escape(k)}\b", directive.lower())]
        cfg = dict(config)
        cfg["_manual"] = True
        if mentioned:
            cfg["assets"] = mentioned[:4]
        cards = self.heartbeat(cfg)
        if cards:
            return {"reply": f"Live check: {cards[0]['headline']}.", "decisions": cards}
        return {"reply": "Could not reach live market feeds right now.", "decisions": []}


class PageWatcherAgent(BaseAgent):
    """Monitors any public web page and alerts only when content meaningfully changes."""

    codename = "page_watcher"
    display_name = "Watch"

    def _fetch_clean_text(self, url: str, auth_header: str = "") -> str:
        req_headers = {"User-Agent": "HeadsUpCEO/2.0"}
        if auth_header:
            if ":" in auth_header and not auth_header.lower().startswith(("bearer ", "basic ")):
                k, v = auth_header.split(":", 1)
                req_headers[k.strip()] = v.strip()
            else:
                req_headers["Authorization"] = auth_header.strip()
        resp = requests.get(url, timeout=10, headers=req_headers)
        resp.raise_for_status()
        html = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", resp.text, flags=re.IGNORECASE | re.DOTALL)
        text = re.sub(r"<[^>]+>", " ", html)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:4000]

    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        url = (config.get("url") or "").strip()
        label = (config.get("label") or urllib.parse.urlparse(url).hostname or "Web Page").strip()
        auth_header = (config.get("auth_header") or "").strip()
        is_manual = bool(config.get("_manual"))
        if not url or not is_safe_public_url(url):
            return []

        try:
            text = self._fetch_clean_text(url, auth_header=auth_header)
        except Exception as e:
            logger.warning("PageWatcher fetch failed (%s): %s", url, e)
            return []

        new_hash = hashlib.sha256(text[:2000].encode("utf-8")).hexdigest()[:16]
        prev_hash = config.get("last_hash") or ""
        config["_new_hash"] = new_hash
        config["_new_excerpt"] = text[:400]

        if prev_hash and prev_hash == new_hash and not is_manual:
            return []

        changed = bool(prev_hash and prev_hash != new_hash)
        snippet = text[:120]
        if changed:
            summary = _gemini_compress(
                f"Summarize in 1 short sentence (<=80 chars) what is notable on {label}: {text[:1200]}", 90
            ) or snippet[:70]
            headline = f"Updated: {label[:34]}"
            context = summary[:54]
        else:
            headline = f"Watching: {label[:32]}"
            context = f"Baseline captured · {snippet[:38]}"

        return [{
            "external_key": f"page_{new_hash}" + ("_init" if not changed else ""),
            "priority": "HIGH" if changed else "NORMAL",
            "headline": headline,
            "hud_lines": [
                context,
                f"Page: {label[:42]}",
                "Tap to save snapshot & link",
            ],
            "full_detail": f"Monitored page: {label}\nURL: {url}\nStatus: {'Content changed' if changed else 'Initial baseline check'}\n\nExcerpt:\n{text[:500]}",
            "proposed_action_type": "PAGE_CHANGE",
            "action_verb": "Save",
            "action_mode": "SAVE",
            "proposed_payload": {"url": url, "label": label, "hash": new_hash, "changed": changed},
        }]

    def execute_with_artifact(
        self, decision: Dict[str, Any], note: str = "", agent_row: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        payload = decision.get("proposed_payload") or {}
        name = (agent_row or {}).get("display_name") or self.display_name
        artifact = {
            "kind": "SAVED_BRIEF",
            "title": decision.get("headline", "Page Update"),
            "content": decision.get("full_detail", "") + (f"\n\nYour note: {note}" if note else ""),
            "source_url": payload.get("url", ""),
            "metadata": payload,
            "status": "READY",
        }
        return f"{name} saved page snapshot to your Saved tab.", artifact

    def handle_directive(self, directive: str, config: Dict[str, Any]) -> Dict[str, Any]:
        cfg = dict(config)
        cfg["_manual"] = True
        m = re.search(r"https?://\S+", directive)
        if m:
            cfg["url"] = m.group(0).rstrip(".,)")
        cards = self.heartbeat(cfg)
        if cards:
            return {"reply": f"Checked {cfg.get('label') or cfg.get('url', 'page')} — sent card to your HUD.", "decisions": cards}
        return {"reply": "Could not fetch that public URL right now (ensure it starts with https://).", "decisions": []}


class OpportunityRadarAgent(BaseAgent):
    """Generalized EU public tenders & opportunity watcher that drafts outreach safely."""

    codename = "opportunity_radar"
    display_name = "Radar"

    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        from tender_scanner import TenderScanner
        limit = int(config.get("limit", 3))
        countries = [str(c).upper() for c in (config.get("countries") or ["CZ", "DE", "AT"])]
        tenders = TenderScanner().scan_eu_tenders(limit=max(limit, 5))
        cards: List[Dict[str, Any]] = []
        for t in tenders:
            country = str(t.get("country", "EU")).upper()
            if countries and country not in countries and len(tenders) > limit:
                continue
            authority = (t.get("contracting_authority") or "Public Buyer")[:34]
            title = t.get("title") or t.get("title_cs") or "EU Public Opportunity"
            cards.append({
                "external_key": f"opp_{t.get('portal_lead_id')}",
                "priority": "HIGH",
                "headline": f"{country}: {authority}"[:44],
                "hud_lines": [
                    title[:48],
                    f"Buyer: {authority}",
                    "Tap to prepare outreach draft",
                ],
                "full_detail": f"{title}\nBuyer: {authority} ({country})\nSource: {t.get('detail_url', '')}",
                "proposed_action_type": "PREPARE_OUTREACH_DRAFT",
                "action_verb": "Draft",
                "action_mode": "DRAFT",
                "proposed_payload": {
                    "country": country,
                    "authority": authority,
                    "title": title,
                    "detail_url": t.get("detail_url", ""),
                },
            })
            if len(cards) >= limit:
                break
        return cards

    def execute_with_artifact(
        self, decision: Dict[str, Any], note: str = "", agent_row: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        payload = decision.get("proposed_payload") or {}
        buyer = payload.get("authority") or "Procurement Team"
        title = payload.get("title") or decision.get("headline", "Opportunity")
        instructions = (agent_row or {}).get("instructions") or ""
        draft = _gemini_compress(
            f"Write a short, professional 4-sentence intro email to {buyer} regarding '{title}'. "
            f"Context: {instructions}. {('CEO note: ' + note) if note else ''}",
            max_chars=900,
        ) or (
            f"Subject: Inquiry regarding {title}\n\n"
            f"Hello {buyer} team,\n\n"
            f"We noticed your published opportunity \"{title}\" and would love to share a concise proposal tailored to your requirements.\n"
            f"{('Note: ' + note + chr(10)) if note else ''}"
            f"Could we schedule a brief 15-minute call this week?\n\nBest regards"
        )
        name = (agent_row or {}).get("display_name") or self.display_name
        artifact = {
            "kind": "DRAFT",
            "title": f"Outreach draft: {buyer}",
            "content": draft,
            "source_url": payload.get("detail_url", ""),
            "metadata": payload,
            "status": "READY",
        }
        return f"{name} prepared an outreach draft for {buyer} in your Drafts tab.", artifact


class WebhookBridgeAgent(BaseAgent):
    """Connects non-coders to Zapier, Make, n8n, or Slack via a single pasted webhook URL."""

    codename = "webhook_bridge"
    display_name = "Hook"

    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        # Event-driven via inbound webhooks or direct manual triggers
        return []

    def execute_with_artifact(
        self, decision: Dict[str, Any], note: str = "", agent_row: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        cfg = (agent_row or {}).get("config") or {}
        url = (cfg.get("webhook_url") or (decision.get("proposed_payload") or {}).get("webhook_url") or "").strip()
        name = (agent_row or {}).get("display_name") or self.display_name
        if not url:
            return f"{name} logged approval (no outbound webhook URL configured yet).", {
                "kind": "WEBHOOK_LOG",
                "title": decision.get("headline", "Automation Log"),
                "content": f"Approved without outbound URL.\nDetail: {decision.get('full_detail', '')}",
                "source_url": "",
                "metadata": {"sent": False},
                "status": "READY",
            }
        if not is_safe_public_url(url):
            return f"{name} blocked unsafe webhook URL (must be public https://).", None

        payload = {
            "event": "decision_approved",
            "decision_id": decision.get("id"),
            "headline": decision.get("headline"),
            "detail": decision.get("full_detail"),
            "note": note,
            "payload": decision.get("proposed_payload") or {},
        }
        req_headers = {"User-Agent": "HeadsUpCEO/2.0"}
        auth_header = (cfg.get("auth_header") or "").strip()
        if auth_header:
            req_headers["Authorization"] = auth_header
        try:
            resp = requests.post(url, json=payload, timeout=8, headers=req_headers)
            status_text = f"HTTP {resp.status_code}"
            ok = 200 <= resp.status_code < 300
        except Exception as e:
            status_text = f"Error: {e}"
            ok = False

        artifact = {
            "kind": "WEBHOOK_LOG",
            "title": f"{name}: {decision.get('headline', '')}",
            "content": f"Destination: {url}\nResult: {status_text}\nNote: {note or 'Approved from HUD'}",
            "source_url": "",
            "metadata": {"ok": ok, "result": status_text},
            "status": "SENT" if ok else "READY",
        }
        return f"{name} triggered automation ({status_text}).", artifact


class XWatcherAgent(BaseAgent):
    """Monitors X (Twitter) handles & keywords via X API v2 Bearer Token (or public fallback)."""

    codename = "x_watcher"
    display_name = "X Radar"

    def _clean_handles(self, raw: Any) -> List[str]:
        items = raw if isinstance(raw, list) else re.split(r"[\s,]+", str(raw or ""))
        out: List[str] = []
        for h in items:
            clean = re.sub(r"[^A-Za-z0-9_]", "", str(h).strip().lstrip("@"))
            if clean and clean.lower() not in [x.lower() for x in out]:
                out.append(clean)
        return out[:5]

    def _fetch_x_api_v2(self, handle: str, bearer: str) -> List[Dict[str, str]]:
        hdrs = {"Authorization": f"Bearer {bearer.strip()}", "User-Agent": "HeadsUpCEO/2.0"}
        u_resp = requests.get(
            f"https://api.x.com/2/users/by/username/{urllib.parse.quote(handle)}",
            headers=hdrs,
            timeout=10,
        )
        u_resp.raise_for_status()
        uid = ((u_resp.json() or {}).get("data") or {}).get("id")
        if not uid:
            return []
        t_resp = requests.get(
            f"https://api.x.com/2/users/{uid}/tweets",
            params={"max_results": 5, "tweet.fields": "created_at,public_metrics"},
            headers=hdrs,
            timeout=10,
        )
        t_resp.raise_for_status()
        tweets = (t_resp.json() or {}).get("data") or []
        results: List[Dict[str, str]] = []
        for tw in tweets[:3]:
            tid = str(tw.get("id") or "")
            text = re.sub(r"\s+", " ", str(tw.get("text") or "")).strip()
            if text:
                results.append(
                    {
                        "id": tid,
                        "handle": handle,
                        "text": text,
                        "link": f"https://x.com/{handle}/status/{tid}" if tid else f"https://x.com/{handle}",
                        "source": "X API v2",
                    }
                )
        return results

    def _fetch_public_fallback(self, handle: str) -> List[Dict[str, str]]:
        # Zero-key fallback via Google News RSS scoped to x.com/@handle
        q = urllib.parse.quote(f"site:x.com/{handle} OR @{handle}")
        rss_url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
        try:
            resp = requests.get(rss_url, timeout=8, headers={"User-Agent": "HeadsUpCEO/2.0"})
            if resp.status_code != 200:
                return []
            root = ET.fromstring(resp.content)
            items = []
            for item in root.findall(".//item")[:2]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or f"https://x.com/{handle}").strip()
                if title:
                    items.append(
                        {
                            "id": hashlib.sha256(title.encode("utf-8")).hexdigest()[:12],
                            "handle": handle,
                            "text": title,
                            "link": link,
                            "source": "Public Web Fallback",
                        }
                    )
            return items
        except Exception:
            return []

    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        handles = self._clean_handles(config.get("handles"))
        bearer = (config.get("bearer_token") or "").strip()
        kw_raw = config.get("keywords") or []
        keywords = [
            k.strip().lower()
            for k in (kw_raw if isinstance(kw_raw, list) else str(kw_raw).split(","))
            if k.strip()
        ]
        if not handles:
            return []

        cards: List[Dict[str, Any]] = []
        for handle in handles[:3]:
            posts: List[Dict[str, str]] = []
            if bearer:
                try:
                    posts = self._fetch_x_api_v2(handle, bearer)
                except Exception as e:
                    logger.warning("X API v2 failed for @%s: %s", handle, e)
            if not posts:
                posts = self._fetch_public_fallback(handle)

            for p in posts:
                if keywords and not any(k in p["text"].lower() for k in keywords):
                    continue
                headline = _trim_headline(f"@{handle}: {p['text']}", 46)
                summary = _gemini_compress(
                    f"Compress this X post from @{handle} into 1 crisp executive sentence (max 110 chars): {p['text']}",
                    max_chars=120,
                ) or p["text"][:110]
                cards.append(
                    {
                        "source_ref": f"x:{handle}:{p['id']}",
                        "priority": "HIGH" if bearer else "NORMAL",
                        "headline": headline,
                        "hud_lines": [
                            f"@{handle} · {p['source']}",
                            summary[:54],
                        ],
                        "full_detail": f"@{handle} ({p['source']}):\n{p['text']}\n\nLink: {p['link']}",
                        "proposed_action_type": "SAVE_X_BRIEF",
                        "action_verb": "Save post",
                        "action_mode": "SAVE",
                        "proposed_payload": {
                            "handle": handle,
                            "text": p["text"],
                            "link": p["link"],
                            "source": p["source"],
                        },
                    }
                )
                break
        return cards

    def execute_with_artifact(
        self, decision: Dict[str, Any], note: str = "", agent_row: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        payload = decision.get("proposed_payload") or {}
        handle = payload.get("handle") or "x"
        name = (agent_row or {}).get("display_name") or self.display_name
        artifact = {
            "kind": "X_BRIEF",
            "title": decision.get("headline", f"@{handle} update"),
            "content": (
                f"Handle: @{handle}\n"
                f"Source: {payload.get('source', 'X')}\n"
                f"Link: {payload.get('link', '')}\n\n"
                f"{payload.get('text') or decision.get('full_detail', '')}\n\n"
                f"CEO Note: {note or 'Saved from Even G2'}"
            ),
            "source_url": payload.get("link", ""),
            "metadata": payload,
            "status": "SAVED",
        }
        return f"{name} saved @{handle} post to Briefs.", artifact


_EVM_CHAINS: Dict[str, Tuple[str, str, str, str]] = {
    # chain_id: (default_rpc, symbol, coingecko_id, explorer_prefix)
    "ethereum": ("https://cloudflare-eth.com", "ETH", "ethereum", "https://etherscan.io/address/"),
    "base": ("https://mainnet.base.org", "ETH", "ethereum", "https://basescan.org/address/"),
    "arbitrum": ("https://arb1.arbitrum.io/rpc", "ETH", "ethereum", "https://arbiscan.io/address/"),
    "polygon": ("https://polygon-rpc.com", "POL", "matic-network", "https://polygonscan.com/address/"),
}


class WalletWatcherAgent(BaseAgent):
    """Watches public read-only crypto wallets (ETH, Base, Arbitrum, Polygon, Solana, Bitcoin)."""

    codename = "wallet_watcher"
    display_name = "Vault"

    def _spot_usd(self, cg_id: str) -> float:
        try:
            r = requests.get(
                "https://api.coingecko.com/api/v3/simple/price",
                params={"ids": cg_id, "vs_currencies": "usd"},
                timeout=6,
                headers={"User-Agent": "HeadsUpCEO/2.0"},
            )
            if r.status_code == 200:
                return float((r.json() or {}).get(cg_id, {}).get("usd") or 0.0)
        except Exception:
            pass
        return 0.0

    def _fetch_balance(self, chain: str, address: str, rpc_url: str = "") -> Optional[Tuple[float, str, str, str]]:
        ch = chain.lower().strip()
        if ch in _EVM_CHAINS:
            default_rpc, symbol, cg_id, explorer = _EVM_CHAINS[ch]
            endpoint = rpc_url if (rpc_url and is_safe_public_url(rpc_url)) else default_rpc
            resp = requests.post(
                endpoint,
                json={"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [address, "latest"]},
                timeout=8,
                headers={"User-Agent": "HeadsUpCEO/2.0"},
            )
            resp.raise_for_status()
            hex_bal = (resp.json() or {}).get("result")
            if not hex_bal:
                return None
            native = int(hex_bal, 16) / 1e18
            return native, symbol, cg_id, f"{explorer}{address}"

        if ch == "solana":
            endpoint = rpc_url if (rpc_url and is_safe_public_url(rpc_url)) else "https://api.mainnet-beta.solana.com"
            resp = requests.post(
                endpoint,
                json={"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [address]},
                timeout=8,
                headers={"User-Agent": "HeadsUpCEO/2.0"},
            )
            resp.raise_for_status()
            lamports = ((resp.json() or {}).get("result") or {}).get("value")
            if lamports is None:
                return None
            return float(lamports) / 1e9, "SOL", "solana", f"https://solscan.io/account/{address}"

        if ch == "bitcoin":
            resp = requests.get(
                f"https://blockstream.info/api/address/{urllib.parse.quote(address)}",
                timeout=8,
                headers={"User-Agent": "HeadsUpCEO/2.0"},
            )
            resp.raise_for_status()
            stats = (resp.json() or {}).get("chain_stats") or {}
            sats = int(stats.get("funded_txo_sum", 0)) - int(stats.get("spent_txo_sum", 0))
            return float(sats) / 1e8, "BTC", "bitcoin", f"https://mempool.space/address/{address}"

        return None

    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        chain = (config.get("chain") or "ethereum").strip().lower()
        address = (config.get("address") or "").strip()
        rpc_url = (config.get("rpc_url") or "").strip()
        alert_usd = float(config.get("alert_usd") or 250.0)
        is_manual = bool(config.get("_manual"))
        if not address:
            return []

        try:
            res = self._fetch_balance(chain, address, rpc_url=rpc_url)
        except Exception as e:
            logger.warning("WalletWatcher fetch failed (%s %s): %s", chain, address[:10], e)
            return []
        if not res:
            return []

        native, symbol, cg_id, explorer_url = res
        spot = self._spot_usd(cg_id)
        usd_val = native * spot if spot else 0.0
        short_addr = f"{address[:6]}…{address[-4:]}" if len(address) > 12 else address

        prev_native = config.get("last_balance")
        config["_new_balance"] = round(native, 6)
        delta_native = (native - float(prev_native)) if prev_native is not None else 0.0
        delta_usd = abs(delta_native) * spot if spot else 0.0

        if prev_native is not None and delta_usd < alert_usd and not is_manual:
            return []

        if prev_native is not None and abs(delta_native) > 1e-6:
            sign = "+" if delta_native > 0 else "-"
            headline = _trim_headline(f"{symbol} {short_addr}: {sign}{abs(delta_native):.3f} {symbol}", 46)
            sub = f"{sign}${delta_usd:,.0f} · Now {native:.4f} {symbol} (${usd_val:,.0f})"
            priority = "HIGH"
        else:
            headline = _trim_headline(f"{chain.title()} {short_addr} · {native:.3f} {symbol}", 46)
            sub = f"Balance: ${usd_val:,.0f} · Alert ≥ ${alert_usd:,.0f} move"
            priority = "NORMAL"

        return [
            {
                "source_ref": f"wallet:{chain}:{address}:{round(native, 4)}",
                "priority": priority,
                "headline": headline,
                "hud_lines": [
                    sub[:54],
                    f"{chain.title()} on-chain · Read-only watch",
                ],
                "full_detail": (
                    f"Chain: {chain.title()}\n"
                    f"Address: {address}\n"
                    f"Balance: {native:.6f} {symbol}" + (f" (${usd_val:,.2f})" if spot else "") + "\n"
                    f"Alert threshold: ${alert_usd:,.0f}\n"
                    f"Explorer: {explorer_url}"
                ),
                "proposed_action_type": "WALLET_SNAPSHOT",
                "action_verb": "Log snapshot",
                "action_mode": "SAVE",
                "proposed_payload": {
                    "chain": chain,
                    "address": address,
                    "native": native,
                    "symbol": symbol,
                    "usd": usd_val,
                    "explorer_url": explorer_url,
                },
            }
        ]

    def execute_with_artifact(
        self, decision: Dict[str, Any], note: str = "", agent_row: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        payload = decision.get("proposed_payload") or {}
        name = (agent_row or {}).get("display_name") or self.display_name
        artifact = {
            "kind": "WALLET_BRIEF",
            "title": decision.get("headline", "Wallet Snapshot"),
            "content": f"{decision.get('full_detail', '')}\n\nCEO Note: {note or 'Logged from Even G2'}",
            "source_url": payload.get("explorer_url", ""),
            "metadata": payload,
            "status": "SAVED",
        }
        return f"{name} saved on-chain snapshot to Briefs.", artifact
