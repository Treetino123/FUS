"""
Telegram Notifier pro Wattino Lead Bot
Posílá okamžité notifikace do mobilu přes Telegram Bot API.
"""
import requests
from typing import Optional, Dict, Any
from config import Config


def _send_telegram_request(method: str, payload: Dict[str, Any]) -> bool:
    """Odešle požadavek na Telegram Bot API."""
    token = Config.TELEGRAM_BOT_TOKEN
    chat_id = Config.TELEGRAM_CHAT_ID

    if not token or not chat_id:
        print("[TELEGRAM] Varování: Není nastaven TELEGRAM_BOT_TOKEN nebo TELEGRAM_CHAT_ID.")
        return False

    url = f"https://api.telegram.org/bot{token}/{method}"
    if "chat_id" not in payload:
        payload["chat_id"] = chat_id

    try:
        resp = requests.post(url, json=payload, timeout=10)
        data = resp.json()
        if not data.get("ok"):
            print(f"[TELEGRAM] Chyba z API: {data.get('description')}")
            return False
        return True
    except Exception as e:
        print(f"[TELEGRAM] Výjimka při odesílání: {e}")
        return False


def notify_client_replied(lead: Dict[str, Any], reply_text: str) -> bool:
    """
    HLAVNÍ ALARM: Klient odpověděl na naši nabídku!
    Vygeneruje zprávu se zvukovým upozorněním a přímým tlačítkem pro vytočení telefonního čísla.
    """
    name = lead.get("client_name") or "Klient bez jména"
    phone = lead.get("client_phone") or "Neuveden"
    email = lead.get("client_email") or "Neuveden"
    location = lead.get("location") or "Neuvedena"
    portal = "ePoptávka" if lead.get("portal") == "epoptavka" else "AAA Poptávka"

    # Zkrácení odpovědi pro přehlednost v notifikaci
    clean_reply = reply_text.strip()
    if len(clean_reply) > 500:
        clean_reply = clean_reply[:500] + "..."

    message = (
        f"🚨 <b>KLIENT ODPOVĚDĚL NA NABÍDKU!</b> 🚨\n\n"
        f"👤 <b>Zájemce:</b> {name}\n"
        f"📞 <b>Telefon:</b> <code>{phone}</code>\n"
        f"✉️ <b>E-mail:</b> {email}\n"
        f"📍 <b>Lokalita:</b> {location}\n"
        f"🏷 <b>Portál:</b> {portal}\n\n"
        f"💬 <b>Co klient píše:</b>\n"
        f"<i>\"{clean_reply}\"</i>\n\n"
        f"👉 <b>DOPORUČENÁ AKCE:</b> Okamžitě klientovi zavolejte!"
    )

    # Inline tlačítka
    inline_keyboard = []
    btn_row = []

    if phone and phone != "Neuveden":
        # Čisté telefonní číslo bez mezer
        clean_phone = "".join(c for c in phone if c.isdigit() or c == "+")
        # V mobilním Telegramu funguje tel: odkaz
        btn_row.append({"text": f"📞 Zavolat ({clean_phone})", "url": f"tel:{clean_phone}"})

    if lead.get("detail_url"):
        btn_row.append({"text": "🌐 Otevřít na portálu", "url": lead["detail_url"]})

    if btn_row:
        inline_keyboard.append(btn_row)

    payload = {
        "text": message,
        "parse_mode": "HTML",
        "disable_notification": False,  # Zapnutý hlasitý zvuk notifikace
        "reply_markup": {"inline_keyboard": inline_keyboard} if inline_keyboard else None
    }

    return _send_telegram_request("sendMessage", payload)


def notify_offer_scheduled(lead: Dict[str, Any]) -> bool:
    """Notifikace, že byla získána nová poptávka a nabídka je naplánována za 5 minut."""
    name = lead.get("client_name") or "Klient"
    phone = lead.get("client_phone") or "Neuveden"
    email = lead.get("client_email") or "Neuveden"
    location = lead.get("location") or "Neuvedena"
    portal = "ePoptávka" if lead.get("portal") == "epoptavka" else "AAA Poptávka"

    desc = (lead.get("description") or "").strip()
    if len(desc) > 200:
        desc = desc[:200] + "..."

    message = (
        f"⚡️ <b>Nová poptávka zachycena ({portal})</b>\n\n"
        f"👤 <b>Zájemce:</b> {name}\n"
        f"📍 <b>Lokalita:</b> {location}\n"
        f"📞 <b>Telefon:</b> <code>{phone}</code>\n"
        f"✉️ <b>E-mail:</b> {email}\n\n"
        f"📝 <b>Zadání:</b>\n<i>{desc}</i>\n\n"
        f"⏳ <b>Nabídka na míru bude odeslána za 5 minut.</b>"
    )

    inline_keyboard = []
    if lead.get("detail_url"):
        inline_keyboard.append([{"text": "🌐 Otevřít detail na webu", "url": lead["detail_url"]}])

    payload = {
        "text": message,
        "parse_mode": "HTML",
        "disable_notification": True, # Tichá notifikace (není třeba budit)
        "reply_markup": {"inline_keyboard": inline_keyboard} if inline_keyboard else None
    }

    return _send_telegram_request("sendMessage", payload)


def notify_manual_review_needed(lead: Dict[str, Any], reason: str) -> bool:
    """Upozornění na poptávku, která vyžaduje lidský zásah (např. veřejná zakázka)."""
    title = lead.get("title") or "Poptávka"
    portal = "ePoptávka" if lead.get("portal") == "epoptavka" else "AAA Poptávka"
    url = lead.get("detail_url") or ""

    message = (
        f"⚠️ <b>POZOR: Poptávka k ručnímu posouzení ({portal})</b>\n\n"
        f"📋 <b>Název:</b> {title}\n"
        f"🔍 <b>Důvod:</b> {reason}\n"
        f"📍 <b>Lokalita:</b> {lead.get('location') or 'Neuvedena'}\n\n"
        f"Automatické odeslání bylo pozastaveno, zkontrolujte prosím zadávací dokumentaci."
    )

    inline_keyboard = []
    if url:
        inline_keyboard.append([{"text": "🌐 Otevřít na portálu", "url": url}])

    payload = {
        "text": message,
        "parse_mode": "HTML",
        "disable_notification": False,
        "reply_markup": {"inline_keyboard": inline_keyboard} if inline_keyboard else None
    }

    return _send_telegram_request("sendMessage", payload)
