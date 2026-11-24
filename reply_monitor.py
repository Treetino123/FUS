"""
Hlídač odpovědí od klientů (IMAP)
Sleduje schránku portaly@wattino.eu, páruje odpovědi s odeslanými nabídkami,
filtruje automatické odpovědi a posílá okamžitý alarm na Telegram.
"""
import email
import email.message
from email.header import decode_header
import imaplib
import re
from typing import Optional, Dict, Any
from config import Config
from database import find_lead_by_client_email, mark_lead_replied
from telegram_notifier import notify_client_replied
from whatsapp_notifier import notify_client_replied_whatsapp
from email_notifier import notify_client_replied_email


def _notify_client_reply(lead: Dict[str, Any], reply_text: str):
    """Odešle notifikaci na všechny nastavené kanály."""
    # 1. Okamžitý e-mail na mobil (100% spolehlivost)
    if Config.NOTIFY_EMAIL:
        notify_client_replied_email(lead, reply_text, Config.NOTIFY_EMAIL)

    # 2. WhatsApp pokud je nastaven
    if Config.WHATSAPP_PHONE and Config.WHATSAPP_APIKEY:
        notify_client_replied_whatsapp(lead, reply_text)

    # 3. Telegram pokud je nastaven
    if Config.TELEGRAM_BOT_TOKEN and Config.TELEGRAM_CHAT_ID:
        notify_client_replied(lead, reply_text)


def _decode_str(val) -> str:
    """Dekóduje hlavičky e-mailů."""
    if not val:
        return ""
    decoded_parts = decode_header(val)
    result = []
    for text, enc in decoded_parts:
        if isinstance(text, bytes):
            result.append(text.decode(enc or "utf-8", errors="replace"))
        else:
            result.append(str(text))
    return "".join(result)


def _is_auto_reply(msg: email.message.Message, subject: str) -> bool:
    """Detekuje, zda jde o automatickou odpověď (dovolená, out-of-office, bounce)."""
    sub_lower = subject.lower()
    auto_patterns = [
        "automatická odpověď",
        "automaticka odpoved",
        "out of office",
        "dovolená",
        "dovolena",
        "mimo kancelář",
        "mimo kancelar",
        "delivery status notification",
        "undelivered mail",
        "failure notice",
        "mail delivery subsystem"
    ]
    for p in auto_patterns:
        if p in sub_lower:
            return True

    # Kontrola standardních e-mailových hlaviček pro automaty
    if msg.get("Auto-Submitted", "").lower() in ["auto-replied", "auto-generated"]:
        return True
    if msg.get("X-Autoreply"):
        return True
    if msg.get("Precedence", "").lower() in ["bulk", "junk", "auto_reply"]:
        return True

    return False


def _extract_reply_text(msg: email.message.Message) -> str:
    """Vytáhne čistý text odpovědi klienta."""
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    body = payload.decode(charset, errors="replace")
                    break
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            body = payload.decode(charset, errors="replace")

    # Oříznutí citace původního e-mailu (např. "Dne ... napsal:" nebo "> ")
    lines = []
    for line in body.split("\n"):
        if line.strip().startswith(">"):
            continue
        if re.search(r"^Dne\s+.+napsal\(a\):", line.strip(), re.IGNORECASE):
            break
        if re.search(r"^-{2,}\s*Původní zpráva\s*-{2,}", line.strip(), re.IGNORECASE):
            break
        lines.append(line)

    clean_text = "\n".join(lines).strip()
    return clean_text or body[:500].strip()


class ReplyMonitor:
    def __init__(self):
        self.server = Config.IMAP_SERVER
        self.port = Config.IMAP_PORT
        self.user = Config.EMAIL_USER
        self.password = Config.EMAIL_PASSWORD

    def check_for_client_replies(self):
        """Zkontroluje doručenou poštu a spáruje odpovědi s nabídkami."""
        if not self.password:
            return

        mail = None
        try:
            mail = imaplib.IMAP4_SSL(self.server, self.port)
            mail.login(self.user, self.password)
            mail.select("INBOX")

            # Hledáme nepřečtené zprávy
            status, response = mail.search(None, "UNSEEN")
            if status != "OK" or not response[0]:
                mail.close()
                mail.logout()
                return

            email_ids = response[0].split()

            for e_id in email_ids:
                status, msg_data = mail.fetch(e_id, "(RFC822)")
                if status != "OK":
                    continue

                raw_email = msg_data[0][1]
                msg = email.message_from_bytes(raw_email)

                sender_raw = _decode_str(msg.get("From"))
                subject = _decode_str(msg.get("Subject"))

                # Vytažení čistého e-mailu odesílatele
                sender_email_match = re.search(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", sender_raw)
                if not sender_email_match:
                    continue

                sender_email = sender_email_match.group(0).lower()

                # Ignorujeme zprávy od samotných poptávkových portálů nebo naší adresy
                if "epoptavka" in sender_email or "aaapoptavka" in sender_email or "wattino" in sender_email:
                    continue

                # Zkontrolujeme, zda máme v DB nabídku odeslanou na tento e-mail
                lead = find_lead_by_client_email(sender_email)
                if not lead:
                    continue

                # Pokud je to robotická odpověď (např. "jsem na dovolené"), ignorujeme
                if _is_auto_reply(msg, subject):
                    print(f"[REPLY MONITOR] Ignorována automatická odpověď od: {sender_email}")
                    continue

                reply_text = _extract_reply_text(msg)
                print(f"[REPLY MONITOR] !!! DETEKOVÁNA ODPOVĚĎ KLIENTA {sender_email} !!!")

                # Uložíme do DB a pošleme alarm na mobil
                mark_lead_replied(lead["id"], reply_text)
                _notify_client_reply(lead, reply_text)

            mail.close()
            mail.logout()

        except Exception as e:
            print(f"[REPLY MONITOR] Chyba: {e}")
            if mail:
                try:
                    mail.logout()
                except Exception:
                    pass
