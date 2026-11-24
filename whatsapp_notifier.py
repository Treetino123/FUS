"""
WhatsApp Notifier pro Wattino Lead Bot
Využívá bezplatnou a jednoduchou bránu CallMeBot pro WhatsApp.
Nastavení trvá 30 sekund: uživatel pošle jednu zprávu na WhatsApp a dostane klíč.
"""
import urllib.parse
import requests
from typing import Dict, Any
from config import Config


def send_whatsapp_message(text: str) -> bool:
    """Odešle WhatsApp zprávu na telefon zadaný v konfiguraci."""
    phone = Config.WHATSAPP_PHONE
    apikey = Config.WHATSAPP_APIKEY

    if not phone or not apikey:
        print("[WHATSAPP] Chybí WHATSAPP_PHONE nebo WHATSAPP_APIKEY.")
        return False

    # Telefon musí být ve formátu bez + nebo mezer, např. 420730587857
    clean_phone = "".join(c for c in phone if c.isdigit())
    
    url = "https://api.callmebot.com/whatsapp.php"
    params = {
        "phone": clean_phone,
        "text": text,
        "apikey": apikey
    }

    try:
        resp = requests.get(url, params=params, timeout=12)
        if resp.status_code == 200:
            print("[WHATSAPP] Zpráva byla úspěšně odeslána na WhatsApp!")
            return True
        else:
            print(f"[WHATSAPP] Chyba při odesílání: HTTP {resp.status_code} - {resp.text}")
            return False
    except Exception as e:
        print(f"[WHATSAPP] Výjimka při odesílání na WhatsApp: {e}")
        return False


def notify_client_replied_whatsapp(lead: Dict[str, Any], reply_text: str) -> bool:
    """
    Upozornění do WhatsAppu: Klient reagoval na nabídku!
    """
    name = lead.get("client_name") or "Klient"
    phone = lead.get("client_phone") or "Neuveden"
    email = lead.get("client_email") or "Neuveden"
    location = lead.get("location") or "Neuvedena"
    portal = "ePoptávka" if lead.get("portal") == "epoptavka" else "AAA Poptávka"

    clean_reply = reply_text.strip()
    if len(clean_reply) > 400:
        clean_reply = clean_reply[:400] + "..."

    message = (
        f"🚨 *KLIENT REAGOVAL NA NABÍDKU!* 🚨\n\n"
        f"👤 *Jméno:* {name}\n"
        f"📞 *Telefon:* {phone}\n"
        f"✉️ *E-mail:* {email}\n"
        f"📍 *Místo:* {location} ({portal})\n\n"
        f"💬 *Co klient napsal:*\n"
        f"\"{clean_reply}\"\n\n"
        f"👉 *Akce:* Otevřete kontakt a zavolejte mu na {phone}!"
    )

    return send_whatsapp_message(message)


def notify_offer_scheduled_whatsapp(lead: Dict[str, Any]) -> bool:
    """Informační zpráva do WhatsAppu o zachycené nové poptávce."""
    name = lead.get("client_name") or "Zájemce"
    phone = lead.get("client_phone") or "Neuveden"
    portal = "ePoptávka" if lead.get("portal") == "epoptavka" else "AAA Poptávka"
    loc = lead.get("location") or "ČR"

    message = (
        f"⚡️ *Nová poptávka zachycena ({portal})*\n"
        f"👤 {name} ({loc})\n"
        f"📞 {phone}\n"
        f"⏳ Za 5 minut odchází nabídka Wattino."
    )
    return send_whatsapp_message(message)
