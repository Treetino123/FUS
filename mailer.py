"""
Odesílač e-mailových nabídek přes SMTP (portaly@wattino.eu)
"""
import logging
import smtplib
import uuid
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid
from typing import Dict, Any
from config import Config
from database import count_recent_sent_emails, log_email_send

logger = logging.getLogger("fus.mailer")


class Mailer:
    def __init__(self):
        self.server = Config.SMTP_SERVER
        self.port = Config.SMTP_PORT
        self.user = Config.EMAIL_USER
        self.password = Config.EMAIL_PASSWORD
        self.use_ssl = Config.SMTP_USE_SSL
        self.use_tls = Config.SMTP_USE_TLS

    def send_offer(self, to_email: str, subject: str, body_text: str, body_html: str, 
                   lead_id: int) -> bool:
        """
        Odešle nabídku klientovi jako MIME multipart e-mail (text + HTML).
        V režimu DRY_RUN pouze zaloguje odeslání bez reálného SMTP spojení.
        """
        if not to_email or "@" not in to_email:
            print(f"[MAILER] Neplatná cílová adresa klienta: {to_email}")
            return False

        if Config.DRY_RUN:
            logger.info("[DRY_RUN] Přeskakuji odeslání e-mailu pro lead #%s na %s | Předmět: %s", lead_id, to_email, subject)
            log_email_send(lead_id, to_email, subject, dry_run=True)
            return True

        # Bezpečnostní rate-limit proti spálení reputace domény
        sent_1h = count_recent_sent_emails(hours=1)
        if sent_1h >= Config.MAX_EMAILS_PER_HOUR:
            logger.warning("Rate limit dosažen: %s/%s e-mailů za poslední hodinu.", sent_1h, Config.MAX_EMAILS_PER_HOUR)
            return False
        sent_24h = count_recent_sent_emails(hours=24)
        if sent_24h >= Config.MAX_EMAILS_PER_DAY:
            logger.warning("Denní rate limit dosažen: %s/%s e-mailů za 24h.", sent_24h, Config.MAX_EMAILS_PER_DAY)
            return False

        if not self.password:
            logger.error("Heslo k SMTP není nastaveno.")
            return False

        # Vytvoření zprávy
        msg = MIMEMultipart("alternative")
        msg["From"] = formataddr((Config.EMAIL_FROM_NAME, Config.EMAIL_USER))
        msg["To"] = to_email
        msg["Reply-To"] = Config.EMAIL_REPLY_TO
        msg["Subject"] = subject
        msg["Date"] = formatdate(localtime=True)
        
        # Unikátní Message-ID s ID poptávky pro snadné párování odpovědí
        domain = Config.EMAIL_USER.split("@")[-1] if "@" in Config.EMAIL_USER else "wattino.eu"
        msg["Message-ID"] = f"<wattino-lead-{lead_id}-{uuid.uuid4().hex[:8]}@{domain}>"

        # Přidání textové a HTML verze
        part_text = MIMEText(body_text, "plain", "utf-8")
        part_html = MIMEText(body_html, "html", "utf-8")
        msg.attach(part_text)
        msg.attach(part_html)

        try:
            print(f"[MAILER] Odesílám nabídku na {to_email}...")
            
            if self.use_ssl:
                server = smtplib.SMTP_SSL(self.server, self.port, timeout=15)
            else:
                server = smtplib.SMTP(self.server, self.port, timeout=15)
                if self.use_tls:
                    server.starttls()

            server.login(self.user, self.password)
            server.sendmail(Config.EMAIL_USER, [to_email], msg.as_string())
            server.quit()
            
            # Uložíme kopii do složky Odeslané (sent) přes IMAP, aby byla vidět ve webmailu
            try:
                import imaplib
                import time
                imap = imaplib.IMAP4_SSL(Config.IMAP_SERVER, Config.IMAP_PORT, timeout=10)
                imap.login(self.user, self.password)
                imap.append("sent", "\\Seen", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
                imap.logout()
            except Exception as e_imap:
                print(f"[MAILER] Poznámka k uložení do 'sent': {e_imap}")

            log_email_send(lead_id, to_email, subject, dry_run=False)
            logger.info("Nabídka úspěšně odeslána na %s (lead #%s)", to_email, lead_id)
            return True

        except Exception as e:
            print(f"[MAILER] Selhání při odesílání e-mailu: {e}")
            return False
