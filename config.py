"""
Konfigurace pro Wattino Lead Bot
Načítá proměnné prostředí z .env souboru
"""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
else:
    load_dotenv()


class Config:
    @classmethod
    def reload(cls):
        """Znovu načte .env a aktualizuje všechny atributy třídy Config za běhu."""
        if ENV_PATH.exists():
            load_dotenv(ENV_PATH, override=True)
        else:
            load_dotenv(override=True)

        # --- Základní nastavení ---
        cls.APP_NAME = "FUS — Fucking Unicorn Software"
        cls.DATABASE_PATH = os.getenv("DATABASE_PATH", str(BASE_DIR / "leads.db"))
        cls.HEADLESS_BROWSER = os.getenv("HEADLESS_BROWSER", "true").lower() in ("true", "1", "yes")
        cls.DRY_RUN = os.getenv("DRY_RUN", "true").lower() in ("true", "1", "yes")

        # --- Bezpečnost & Autentizace ---
        cls.ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
        cls.ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
        cls.ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH", "")
        cls.API_AUTH_TOKEN = os.getenv("API_AUTH_TOKEN", "")

        # --- Feature flagy modulů ---
        cls.ENABLE_TENDER_SCANNER = os.getenv("ENABLE_TENDER_SCANNER", "true").lower() in ("true", "1", "yes")
        cls.ENABLE_WEB_RADAR = os.getenv("ENABLE_WEB_RADAR", "false").lower() in ("true", "1", "yes")
        cls.ENABLE_HR_MODULE = os.getenv("ENABLE_HR_MODULE", "false").lower() in ("true", "1", "yes")
        cls.ENABLE_SOCIAL_MODULE = os.getenv("ENABLE_SOCIAL_MODULE", "false").lower() in ("true", "1", "yes")

        # Časovač odeslání (v sekundách, 300 s = 5 minut) a bezpečnostní limity odesílání
        cls.OFFER_DELAY_SECONDS = int(os.getenv("OFFER_DELAY_SECONDS", "300"))
        cls.MAX_EMAILS_PER_HOUR = int(os.getenv("MAX_EMAILS_PER_HOUR", "20"))
        cls.MAX_EMAILS_PER_DAY = int(os.getenv("MAX_EMAILS_PER_DAY", "100"))

        # Kontrolní intervaly (v sekundách)
        cls.EMAIL_POLL_INTERVAL_SECONDS = int(os.getenv("EMAIL_POLL_INTERVAL_SECONDS", "30"))
        cls.SCHEDULER_INTERVAL_SECONDS = int(os.getenv("SCHEDULER_INTERVAL_SECONDS", "10"))
        cls.REPLY_CHECK_INTERVAL_SECONDS = int(os.getenv("REPLY_CHECK_INTERVAL_SECONDS", "60"))

        # --- E-mail schránka pro sledování a odesílání (portaly@wattino.eu) ---
        cls.EMAIL_USER = os.getenv("EMAIL_USER", "portaly@wattino.eu")
        cls.EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD", "")

        # IMAP (příjem pošty a sledování odpovědí)
        cls.IMAP_SERVER = os.getenv("IMAP_SERVER", "mail.wattino.eu")
        cls.IMAP_PORT = int(os.getenv("IMAP_PORT", "993"))
        cls.IMAP_SSL = os.getenv("IMAP_SSL", "true").lower() in ("true", "1", "yes")

        # SMTP (odesílání nabídek)
        cls.SMTP_SERVER = os.getenv("SMTP_SERVER", "mail.wattino.eu")
        cls.SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
        cls.SMTP_USE_SSL = os.getenv("SMTP_USE_SSL", "true").lower() in ("true", "1", "yes")
        cls.SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "false").lower() in ("true", "1", "yes")

        # Zobrazované jméno odesílatele
        cls.EMAIL_FROM_NAME = os.getenv("EMAIL_FROM_NAME", "Wattino – Solární systémy a elektro")
        cls.EMAIL_REPLY_TO = os.getenv("EMAIL_REPLY_TO", "portaly@wattino.eu")

        # --- Přihlašovací údaje k poptávkovým portálům ---
        cls.EPOPTAVKA_USER = os.getenv("EPOPTAVKA_USER", "")
        cls.EPOPTAVKA_PASSWORD = os.getenv("EPOPTAVKA_PASSWORD", "")
        cls.AAAPOPTAVKA_USER = os.getenv("AAAPOPTAVKA_USER", "")
        cls.AAAPOPTAVKA_PASSWORD = os.getenv("AAAPOPTAVKA_PASSWORD", "")

        # --- Notifikace na mobilní e-mail (nejspolehlivější řešení) ---
        cls.NOTIFY_EMAIL = os.getenv("NOTIFY_EMAIL", "info@wattino.eu")

        # --- WhatsApp Notifikace (CallMeBot) ---
        cls.WHATSAPP_PHONE = os.getenv("WHATSAPP_PHONE", "")
        cls.WHATSAPP_APIKEY = os.getenv("WHATSAPP_APIKEY", "")

        # --- Telegram Bot ---
        cls.TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
        cls.TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

        # --- AI Konfigurace ---
        cls.AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini").lower()  # "gemini", "openai" nebo "template"
        cls.GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
        cls.OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
        cls.OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

        # --- Profil firmy Wattino pro nabídky ---
        cls.COMPANY_NAME = "Wattino"
        cls.COMPANY_WEB = "https://www.wattino.eu"
        cls.COMPANY_PHONE = os.getenv("COMPANY_PHONE", "+420 730 587 857")
        cls.COMPANY_CONTACT_PERSON = os.getenv("COMPANY_CONTACT_PERSON", "Dominik Mašek")
        cls.COMPANY_CREDENTIALS = "Oficiální dodavatel fotovoltaických systémů pro ČEZ ESCO"
        cls.TREETINO_CATALOG_URL = os.getenv("TREETINO_CATALOG_URL", "https://www.treetino.eu/katalog-treetino-2026.pdf")

        # --- HR Oddělení (Autonomní nábor obchodníků napříč EU) ---
        cls.HR_DAILY_TARGET = int(os.getenv("HR_DAILY_TARGET", "20"))
        cls.HR_ONEPAGER_CS_URL = os.getenv("HR_ONEPAGER_CS_URL", "https://www.treetino.eu/one-pager-obchodnici-cz.pdf")
        cls.HR_ONEPAGER_EN_URL = os.getenv("HR_ONEPAGER_EN_URL", "https://www.treetino.eu/one-pager-sales-en.pdf")
        cls.DASHBOARD_PORT = int(os.getenv("DASHBOARD_PORT", "8080"))


Config.reload()


def validate_config():
    """Zkontroluje, zda jsou vyplněné základní údaje a vypíše varování."""
    warnings = []
    if not Config.ADMIN_PASSWORD and not Config.ADMIN_PASSWORD_HASH:
        warnings.append("ADMIN_PASSWORD ani ADMIN_PASSWORD_HASH není nastaveno – dashboard je přístupný pouze z localhostu.")
    if not Config.API_AUTH_TOKEN:
        warnings.append("API_AUTH_TOKEN není nastaveno – REST API (/api/v1/*) bude vracet 503 (zamčeno).")
    if Config.DRY_RUN:
        warnings.append("DRY_RUN=true – odchozí e-maily se pouze logují a reálně se neodesílají.")
    if not Config.EMAIL_PASSWORD:
        warnings.append("EMAIL_PASSWORD není nastaveno – odesílání ani čtení e-mailů nebude fungovat.")
    if not Config.TELEGRAM_BOT_TOKEN or not Config.TELEGRAM_CHAT_ID:
        warnings.append("TELEGRAM_BOT_TOKEN nebo TELEGRAM_CHAT_ID není nastaveno – notifikace na mobil nebudou chodit.")
    if not Config.EPOPTAVKA_USER and not Config.AAAPOPTAVKA_USER:
        warnings.append("Nejsou vyplněny přihlašovací údaje k ePoptávka ani AAAPoptávka.")
    return warnings
