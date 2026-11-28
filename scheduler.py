"""
Jádro plánování a koordinace úloh (Scheduler)
Řídí celý proces: čtení pošty -> scraping kontaktu -> odpočet 5 minut -> odeslání -> kontrola odpovědí.
"""
import logging
import time
from datetime import datetime, timedelta
from typing import Dict, Any

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("fus.scheduler")

from config import Config
from database import (
    init_db, get_pending_scrapes, get_due_offers, update_lead_scraped_info,
    schedule_offer, mark_offer_sent, mark_lead_manual_review, mark_lead_error
)
from email_watcher import EmailWatcher
from portal_scraper import PortalScraper
from offer_generator import generate_offer, generate_follow_up_offer
from mailer import Mailer
from reply_monitor import ReplyMonitor
from telegram_notifier import notify_offer_scheduled, notify_manual_review_needed, notify_client_replied
from whatsapp_notifier import notify_client_replied_whatsapp, notify_offer_scheduled_whatsapp
from tender_scanner import TenderScanner
from web_radar import WebConceptRadar
from hr_recruiter import HRRecruiter
from social_content import SocialContentEngine, SocialPublisher
from database import get_due_follow_ups, mark_follow_up_sent


def dispatch_client_replied(lead: Dict[str, Any], reply_text: str):
    """Odešle upozornění na WhatsApp nebo Telegram podle toho, co je nastaveno."""
    if Config.WHATSAPP_PHONE and Config.WHATSAPP_APIKEY:
        notify_client_replied_whatsapp(lead, reply_text)
    if Config.TELEGRAM_BOT_TOKEN and Config.TELEGRAM_CHAT_ID:
        notify_client_replied(lead, reply_text)


def dispatch_offer_scheduled(lead: Dict[str, Any]):
    """Odešle informaci o naplánované nabídce."""
    if Config.WHATSAPP_PHONE and Config.WHATSAPP_APIKEY:
        notify_offer_scheduled_whatsapp(lead)
    if Config.TELEGRAM_BOT_TOKEN and Config.TELEGRAM_CHAT_ID:
        notify_offer_scheduled(lead)


class Coordinator:
    def __init__(self):
        init_db()
        self.email_watcher = EmailWatcher()
        self.portal_scraper = PortalScraper()
        self.mailer = Mailer()
        self.reply_monitor = ReplyMonitor()

    def process_new_emails(self):
        """Krok 1: Kontrola nových e-mailů s poptávkami (soukromé = Wattino, výběrová řízení = Treetino)."""
        try:
            new_leads = self.email_watcher.check_for_new_leads()
            for lead in new_leads:
                # Pokud jde o veřejnou zakázku / výběrové řízení -> spadá pod TREETINO (FVE i VTE)
                if lead.get("is_public_tender"):
                    print(f"[COORDINATOR] Detekováno výběrové řízení #{lead['id']} -> zařazeno pod TREETINO ({lead.get('sector')}).")
                    continue

                # Běžná soukromá poptávka od lidí -> WATTINO (pokud byl kontakt přímo v e-mailu, naplánujeme za 5 min)
                if lead.get("client_email") and lead.get("status") in ("SCRAPED", "CONTACT_FOUND"):
                    print(f"[COORDINATOR] Soukromá poptávka Wattino #{lead['id']} ({lead['client_email']}). Generuji nabídku...")
                    subject, body_text, body_html = generate_offer(
                        client_name=lead.get("client_name") or "",
                        location=lead.get("location") or "",
                        description=lead.get("description") or "",
                        brand="Wattino",
                        sector=lead.get("sector") or "FVE"
                    )
                    send_at = datetime.now() + timedelta(seconds=Config.OFFER_DELAY_SECONDS)
                    schedule_offer(lead["id"], subject, body_text, body_html, send_at)
                    dispatch_offer_scheduled(lead)
                    print(f"[COORDINATOR] Nabídka Wattino pro #{lead['id']} naplánována na {send_at.strftime('%H:%M:%S')}.")

        except Exception as e:
            print(f"[COORDINATOR] Chyba v process_new_emails: {e}")

    def process_pending_scrapes(self):
        """Krok 2: Prokliknutí na web portálu a dohledání kontaktů (pro soukromé poptávky Wattino i výběrka Treetino)."""
        pending = get_pending_scrapes()
        if not pending:
            return

        for lead in pending:
            print(f"[COORDINATOR] Dohledávám kontakt pro #{lead['id']} ({lead['portal']} / {lead.get('brand')}): {lead['title']}")
            portal = lead["portal"]
            url = lead["detail_url"]

            scraped = None
            if portal == "epoptavka":
                scraped = self.portal_scraper.scrape_epoptavka_detail(url)
            elif portal == "aaapoptavka":
                scraped = self.portal_scraper.scrape_aaapoptavka_detail(url)
            else:
                continue

            if not scraped or not scraped.get("success"):
                print(f"[COORDINATOR] Nepodařilo se automaticky získat kontakt pro #{lead['id']}.")
                mark_lead_manual_review(lead["id"], "Nepodařilo se vyčíst kontakt z portálu.")
                continue

            # Uložíme získaný kontakt
            c_name = scraped["client_name"]
            c_email = scraped["client_email"]
            c_phone = scraped["client_phone"]
            c_desc = scraped.get("full_description") or lead["description"]

            # Kontrola v plném textu z webu, zda jde o výběrové řízení (Treetino) nebo soukromou poptávku (Wattino)
            desc_lower = (c_desc or "").lower()
            is_tender = bool(lead.get("is_public_tender")) or any(
                k in desc_lower for k in ["veřejná zakázka", "veřejné zakázky", "výběrové řízení", "zadávací dokumentace", "termín pro podání nabídek"]
            )
            brand = "Treetino" if is_tender else "Wattino"

            update_lead_scraped_info(
                lead_id=lead["id"],
                client_name=c_name,
                client_email=c_email,
                client_phone=c_phone,
                full_description=c_desc
            )

            # Pokud je to veřejná zakázka -> spadá pod TREETINO (kontakt dohledán, připraveno pro nabídkový systém Treetino)
            if is_tender:
                from database import get_db_connection
                conn = get_db_connection()
                conn.execute("UPDATE leads SET is_public_tender = 1, brand = 'Treetino', status = 'CONTACT_FOUND' WHERE id = ?", (lead["id"],))
                conn.commit()
                conn.close()
                print(f"[COORDINATOR] Výběrové řízení #{lead['id']} (TREETINO): Kontakt na zadavatele dohledán ({c_email or c_phone}). Připraveno pro systém cenových nabídek Treetino.")
                continue

            # Pokud jde o soukromou poptávku od normálního člověka -> WATTINO
            if not c_email:
                print(f"[COORDINATOR] Soukromá poptávka #{lead['id']} má pouze telefon bez e-mailu ({c_phone}).")
                mark_lead_manual_review(lead["id"], f"Poptávající uvedl pouze telefon: {c_phone}")
                continue

            print(f"[COORDINATOR] Generuji nabídku Wattino pro soukromého zájemce {c_name or c_email}...")
            subject, body_text, body_html = generate_offer(
                client_name=c_name,
                location=lead.get("location") or "",
                description=c_desc,
                brand="Wattino",
                sector=lead.get("sector") or "FVE"
            )

            # Nastavíme čas odeslání za 5 minut (dle Config.OFFER_DELAY_SECONDS)
            send_at = datetime.now() + timedelta(seconds=Config.OFFER_DELAY_SECONDS)
            schedule_offer(lead["id"], subject, body_text, body_html, send_at)

            lead["client_name"] = c_name
            lead["client_email"] = c_email
            lead["client_phone"] = c_phone
            
            dispatch_offer_scheduled(lead)
            print(f"[COORDINATOR] Nabídka Wattino pro #{lead['id']} naplánována na {send_at.strftime('%H:%M:%S')} (za {Config.OFFER_DELAY_SECONDS}s).")

    def process_due_offers(self):
        """Krok 3: Odeslání nabídek, jejichž 5minutový časovač právě vypršel."""
        due_list = get_due_offers()
        if not due_list:
            return

        for lead in due_list:
            # Idempotency guard: ověříme aktuální stav přímo v DB, aby nedošlo k dvojímu odeslání
            if lead.get("status") != "OFFER_SCHEDULED":
                continue
            logger.info("Odesílám naplánovanou nabídku pro #%s (%s)...", lead["id"], lead["client_email"])
            success = self.mailer.send_offer(
                to_email=lead["client_email"],
                subject=lead["offer_subject"],
                body_text=lead["offer_body_text"],
                body_html=lead["offer_body_html"],
                lead_id=lead["id"]
            )

            if success:
                mark_offer_sent(lead["id"])
                logger.info("Nabídka #%s úspěšně zpracována (DRY_RUN=%s).", lead["id"], Config.DRY_RUN)
            else:
                mark_lead_error(lead["id"], "Chyba při odesílání e-mailu přes SMTP nebo dosažen rate limit.")

    def process_due_follow_ups(self):
        """Krok 4: Kontrola a odeslání automatických připomenutí po 5 dnech bez odpovědi."""
        due_follow_ups = get_due_follow_ups()
        if not due_follow_ups:
            return

        for lead in due_follow_ups:
            if not lead.get("client_email"):
                continue

            print(f"[COORDINATOR] Odesílám 5denní připomínací follow-up pro #{lead['id']} ({lead['client_email']})...")
            subject, body_text, body_html = generate_follow_up_offer(lead)
            success = self.mailer.send_offer(
                to_email=lead["client_email"],
                subject=subject,
                body_text=body_text,
                body_html=body_html,
                lead_id=lead["id"]
            )
            if success:
                mark_follow_up_sent(lead["id"])
                print(f"[COORDINATOR] 5denní follow-up pro #{lead['id']} úspěšně odeslán!")

    def process_replies(self):
        """Krok 5: Kontrola odpovědí od klientů."""
        try:
            self.reply_monitor.check_for_client_replies()
        except Exception as e:
            print(f"[COORDINATOR] Chyba při kontrole odpovědí: {e}")

    def run_loop(self):
        """Hlavní nekonečná smyčka autonomního bota."""
        print("=" * 60)
        print(f"🚀 {Config.APP_NAME} JE SPUŠTĚN A BĚŽÍ V AUTONOMNÍM REŽIMU 🚀")
        print(f"Odesílací e-mail: {Config.EMAIL_USER}")
        print(f"Prodleva před odesláním: {Config.OFFER_DELAY_SECONDS} sekund ({Config.OFFER_DELAY_SECONDS // 60} min)")
        print("=" * 60)

        last_email_poll = 0
        last_reply_poll = 0
        last_tender_scan = 0
        tender_scanner = TenderScanner()
        web_radar = WebConceptRadar()
        hr_recruiter = HRRecruiter()

        while True:
            now = time.time()

            # 0. Periodické vyhledávání veřejných zakázek v EU (TED API), Web Radaru a HR oddělení dle feature flagů
            if now - last_tender_scan >= 3600:
                if Config.ENABLE_TENDER_SCANNER:
                    try:
                        tender_scanner.scan_eu_tenders(limit=15)
                    except Exception as e:
                        print(f"[COORDINATOR] Chyba při skenování EU tendrů: {e}")
                if Config.ENABLE_WEB_RADAR:
                    try:
                        web_radar.scan_internet_mentions()
                    except Exception as e:
                        print(f"[COORDINATOR] Chyba při skenování Web Radaru: {e}")
                if Config.ENABLE_HR_MODULE:
                    try:
                        hr_recruiter.run_daily_eu_outreach()
                    except Exception as e:
                        print(f"[COORDINATOR] Chyba při běhu HR oddělení: {e}")
                last_tender_scan = now

            # 1. Kontrola nových e-mailů s poptávkami
            if now - last_email_poll >= Config.EMAIL_POLL_INTERVAL_SECONDS:
                self.process_new_emails()
                self.process_pending_scrapes()
                last_email_poll = now

            # 2. Kontrola časovače odeslání (každých cca 10 sekund) + publikace odsouhlasených příspěvků na sítě
            self.process_due_offers()
            self.process_due_follow_ups()
            if Config.ENABLE_SOCIAL_MODULE:
                try:
                    SocialPublisher.process_due_approved_posts()
                except Exception as e:
                    print(f"[COORDINATOR] Chyba při auto-publikaci na sociální sítě: {e}")

            # 3. Kontrola odpovědí klientů
            if now - last_reply_poll >= Config.REPLY_CHECK_INTERVAL_SECONDS:
                self.process_replies()
                last_reply_poll = now

            time.sleep(5)
