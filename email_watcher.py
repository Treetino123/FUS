"""
Hlídač příchozí pošty (IMAP) pro zprávy z poptávkových portálů (ePoptávka, AAAPoptávka).
Vytahuje odkazy na zakázky a ukládá nové poptávky do databáze.
"""
import re
import email
import email.message
from email.header import decode_header
import imaplib
from typing import List, Dict, Any, Optional, Tuple
from bs4 import BeautifulSoup
from config import Config
from database import create_or_get_lead


def _decode_str(val) -> str:
    """Dekóduje hlavičky e-mailů (předmět, odesílatel apod.)."""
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


def _get_email_body(msg: email.message.Message) -> Tuple[str, str]:
    """Extrahuje text a html z e-mailu."""
    text_content = ""
    html_content = ""

    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            cdispo = str(part.get("Content-Disposition"))

            if "attachment" in cdispo:
                continue

            payload = part.get_payload(decode=True)
            if not payload:
                continue

            charset = part.get_content_charset() or "utf-8"
            decoded_text = payload.decode(charset, errors="replace")

            if ctype == "text/plain":
                text_content += decoded_text
            elif ctype == "text/html":
                html_content += decoded_text
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            decoded_text = payload.decode(charset, errors="replace")
            if msg.get_content_type() == "text/html":
                html_content = decoded_text
            else:
                text_content = decoded_text

    return text_content, html_content


class Tuple_Body(tuple):
    text: str
    html: str


def _extract_detail_url(html_content: str, text_content: str, portal: str) -> Optional[str]:
    """Hledá přesný odkaz na detail zakázky na portálu."""
    if html_content:
        soup = BeautifulSoup(html_content, "html.parser")

        # 1. Prioritní odkazy pro ePoptávku a AAAPoptávku
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            # ePoptávka přímý odkaz na zobrazení kontaktu
            if "zobrazit-kontakt-poptavky" in href or "vypracovat-nabidku" in href:
                return href
            # AAAPoptávka unikátní token odkaz (soukromá poptávka i veřejná zakázka)
            if ("aaapoptavka.cz/poptavka/" in href or "aaapoptavka.cz/verejna-zakazka/" in href) and len(href) > 50:
                return href

        # 2. Hledání tlačítka nebo odkazu s textem "Zobrazit zakázku"
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            text = " ".join(a.get_text().split()).lower()
            if "zobrazit zakázku" in text or "zobrazit poptávku" in text or "detail poptávky" in text:
                if "epoptavka.cz" in href and href != "https://www.epoptavka.cz" and href != "https://www.epoptavka.cz/":
                    return href
                if "aaapoptavka.cz" in href and href != "https://www.aaapoptavka.cz" and href != "https://www.aaapoptavka.cz/":
                    return href

    # Fallback na regex
    if portal == "epoptavka":
        match = re.search(r'(https?://[^\s<>"]*zobrazit-kontakt-poptavky[^\s<>"]*)', text_content)
        if match:
            return match.group(1)
    else:
        match = re.search(r'(https?://[^\s<>"]*aaapoptavka\.cz/poptavka/[^\s<>"]*)', text_content)
        if match:
            return match.group(1)

    return None


def _extract_direct_contacts_from_email(soup: BeautifulSoup) -> Tuple[str, str]:
    """Zkontroluje, zda kontakt není přímo obsažen v e-mailu (např. u ePoptávky)."""
    client_email = ""
    client_phone = ""

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        text = a.get_text().strip()

        if href.startswith("mailto:"):
            mail = href.replace("mailto:", "").split("?")[0].strip().lower()
            if mail and "epoptavka" not in mail and "aaapoptavka" not in mail and "wattino" not in mail:
                client_email = mail

        if href.startswith("tel:"):
            phone = href.replace("tel:", "").split("?")[0].strip()
            digits = "".join(c for c in phone if c.isdigit())
            # Ignorovat infolinky 251510908 a 222551815
            if digits and "251510908" not in digits and "222551815" not in digits:
                if phone.startswith("00420"):
                    phone = "+420" + phone[5:]
                client_phone = phone

    return client_email, client_phone


def _extract_lead_metadata(text: str, html: str) -> Dict[str, Any]:
    """Vyparsuje lokalitu, popis a zkontroluje zda jde o veřejnou zakázku."""
    meta = {
        "location": "",
        "description": "",
        "is_public_tender": False
    }

    combined = (text + "\n" + html).lower()
    
    # Důkladná kontrola veřejných zakázek a výběrových řízení (tyto bot NESMÍ oslovovat)
    tender_keywords = [
        "veřejné zakázky", "veřejná zakázka", "veřejnou zakázku", "veřejných zakázek",
        "výběrové řízení", "výběrového řízení", "výběrovém řízení", "výběrových řízení",
        "zadávací dokumentace", "zadávací dokumentaci", "zadávacích podmínek", "zadávací podmínky",
        "termín pro podání nabídek", "lhůta pro podání nabídek", "lhůta pro podání nabídek:",
        "profil zadavatele", "veřejný zadavatel", "zakázka malého rozsahu", "podlimitní veřejná zakázka"
    ]
    
    for kw in tender_keywords:
        if kw in combined:
            meta["is_public_tender"] = True
            break

    # Lokalita: např. "Lokalita: Orlová"
    loc_match = re.search(r"Lokalita:\s*([^\n\r<]+)", text, re.IGNORECASE)
    if loc_match:
        meta["location"] = loc_match.group(1).strip()

    # Podrobný popis:
    desc_match = re.search(r"Podrobný popis:\s*(.*?)(?=Lokalita:|Termín pro podání|ZOBRAZIT ZAKÁZKU|$)", text, re.IGNORECASE | re.DOTALL)
    if desc_match:
        meta["description"] = desc_match.group(1).strip()
    else:
        meta["description"] = text[:1500].strip()

    return meta


class EmailWatcher:
    def __init__(self):
        self.server = Config.IMAP_SERVER
        self.port = Config.IMAP_PORT
        self.user = Config.EMAIL_USER
        self.password = Config.EMAIL_PASSWORD

    def check_for_new_leads(self) -> List[Dict[str, Any]]:
        """
        Zkontroluje IMAP schránku pro nepřečtené e-maily od ePoptávka / AAAPoptávka.
        Vrací seznam nových vytvořených záznamů poptávek v DB.
        """
        if not self.password:
            print("[EMAIL WATCHER] Heslo k e-mailu není nastaveno.")
            return []

        created_leads = []
        mail = None

        try:
            mail = imaplib.IMAP4_SSL(self.server, self.port)
            mail.login(self.user, self.password)
            mail.select("INBOX")

            # Vyhledáme všechny nepřečtené zprávy
            status, response = mail.search(None, "UNSEEN")
            if status != "OK" or not response[0]:
                mail.close()
                mail.logout()
                return []

            email_ids = response[0].split()
            print(f"[EMAIL WATCHER] Nalezeno {len(email_ids)} nových nepřečtených e-mailů.")

            for e_id in email_ids:
                status, msg_data = mail.fetch(e_id, "(RFC822)")
                if status != "OK":
                    continue

                raw_email = msg_data[0][1]
                msg = email.message_from_bytes(raw_email)

                sender = _decode_str(msg.get("From")).lower()
                subject = _decode_str(msg.get("Subject"))
                
                # Zjištění, zda jde o zprávu z portálu
                portal = None
                if "epoptavka" in sender or "epoptavka" in subject.lower():
                    portal = "epoptavka"
                elif "aaapoptavka" in sender or "aaapoptavka" in subject.lower():
                    portal = "aaapoptavka"

                if not portal:
                    # Nejedná se o zprávu z portálů, necháme ji být (nebo ji zpracuje reply_monitor)
                    continue

                print(f"[EMAIL WATCHER] Detekován e-mail z {portal}: '{subject}'")

                text_content, html_content = _get_email_body(msg)
                detail_url = _extract_detail_url(html_content, text_content, portal)
                
                if not detail_url:
                    print(f"[EMAIL WATCHER] Z e-mailu '{subject}' se nepodařilo vytáhnout odkaz na detail zakázky.")
                    continue

                # Unikátní ID zakázky (např. z URL nebo Message-ID)
                lead_id_match = re.search(r"/(\d+)(?:/|\.html|\?|$)", detail_url)
                if lead_id_match:
                    portal_lead_id = f"{portal}_{lead_id_match.group(1)}"
                else:
                    msg_id = msg.get("Message-ID", "").replace("<", "").replace(">", "").strip()
                    portal_lead_id = f"{portal}_{msg_id or hash(detail_url)}"

                meta = _extract_lead_metadata(text_content, html_content)
                is_tender = meta["is_public_tender"] or ("verejna-zakazka" in detail_url.lower())

                # Pravidlo rozdělení značek:
                # - TREETINO = veškerá výběrová řízení a veřejné zakázky (jak na FVE, tak na Větrné elektrárny)
                # - WATTINO  = pouze běžné poptávky od normálních lidí
                brand = "Treetino" if is_tender else "Wattino"
                combined_txt = (subject + " " + meta["description"]).lower()
                sector = "VTE" if any(w in combined_txt for w in ["větrn", "turbín", "vte", "wind"]) else "FVE"

                # Kontrola, zda kontakt nebyl přímo v e-mailu
                soup = BeautifulSoup(html_content, "html.parser") if html_content else None
                direct_email, direct_phone = _extract_direct_contacts_from_email(soup) if soup else ("", "")

                lead = create_or_get_lead(
                    portal=portal,
                    portal_lead_id=portal_lead_id,
                    title=subject,
                    description=meta["description"],
                    location=meta["location"],
                    detail_url=detail_url,
                    is_public_tender=is_tender,
                    country="CZ",
                    sector=sector,
                    brand=brand
                )

                if direct_email or direct_phone:
                    from database import update_lead_scraped_info
                    update_lead_scraped_info(
                        lead_id=lead["id"],
                        client_name="",
                        client_email=direct_email,
                        client_phone=direct_phone
                    )
                    lead["client_email"] = direct_email
                    lead["client_phone"] = direct_phone
                    lead["status"] = "CONTACT_FOUND"

                created_leads.append(lead)

            mail.close()
            mail.logout()

        except Exception as e:
            print(f"[EMAIL WATCHER] Chyba při stahování e-mailů: {e}")
            if mail:
                try:
                    mail.logout()
                except Exception:
                    pass

        return created_leads
