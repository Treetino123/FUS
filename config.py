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
    # --- Základní nastavení ---
    APP_NAME = "FUS — Fucking Unicorn Software"
    DATABASE_PATH = os.getenv("DATABASE_PATH", str(BASE_DIR / "leads.db"))
    HEADLESS_BROWSER = os.getenv("HEADLESS_BROWSER", "true").lower() in ("true", "1", "yes")

    # Časovač odeslání (v sekundách, 300 s = 5 minut)
    OFFER_DELAY_SECONDS = int(os.getenv("OFFER_DELAY_SECONDS", "300"))

    # Kontrolní intervaly (v sekundách)
    EMAIL_POLL_INTERVAL_SECONDS = int(os.getenv("EMAIL_POLL_INTERVAL_SECONDS", "30"))
    SCHEDULER_INTERVAL_SECONDS = int(os.getenv("SCHEDULER_INTERVAL_SECONDS", "10"))
    REPLY_CHECK_INTERVAL_SECONDS = int(os.getenv("REPLY_CHECK_INTERVAL_SECONDS", "60"))

    # --- E-mail schránka pro sledování a odesílání (portaly@wattino.eu) ---
    EMAIL_USER = os.getenv("EMAIL_USER", "portaly@wattino.eu")
    EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD", "")
    
    # IMAP (příjem pošty a sledování odpovědí)
    IMAP_SERVER = os.getenv("IMAP_SERVER", "mail.wattino.eu")
    IMAP_PORT = int(os.getenv("IMAP_PORT", "993"))
    IMAP_SSL = os.getenv("IMAP_SSL", "true").lower() in ("true", "1", "yes")

    # SMTP (odesílání nabídek)
    SMTP_SERVER = os.getenv("SMTP_SERVER", "mail.wattino.eu")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
    SMTP_USE_SSL = os.getenv("SMTP_USE_SSL", "true").lower() in ("true", "1", "yes")
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "false").lower() in ("true", "1", "yes")
    
    # Zobrazované jméno odesílatele
    EMAIL_FROM_NAME = os.getenv("EMAIL_FROM_NAME", "Wattino – Solární systémy a elektro")
    EMAIL_REPLY_TO = os.getenv("EMAIL_REPLY_TO", "portaly@wattino.eu")

    # --- Přihlašovací údaje k poptávkovým portálům ---
    # ePoptávka.cz
    EPOPTAVKA_USER = os.getenv("EPOPTAVKA_USER", "")
    EPOPTAVKA_PASSWORD = os.getenv("EPOPTAVKA_PASSWORD", "")

    # AAAPoptávka.cz
    AAAPOPTAVKA_USER = os.getenv("AAAPOPTAVKA_USER", "")
    AAAPOPTAVKA_PASSWORD = os.getenv("AAAPOPTAVKA_PASSWORD", "")

    # --- Notifikace na mobilní e-mail (nejspolehlivější řešení) ---
    NOTIFY_EMAIL = os.getenv("NOTIFY_EMAIL", "info@wattino.eu")

    # --- WhatsApp Notifikace (CallMeBot) ---
    WHATSAPP_PHONE = os.getenv("WHATSAPP_PHONE", "")
    WHATSAPP_APIKEY = os.getenv("WHATSAPP_APIKEY", "")

    # --- Telegram Bot ---
    TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

    # --- AI Konfigurace ---
    AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini").lower() # "gemini", "openai" nebo "template"
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    # --- Profil firmy Wattino pro nabídky ---
    COMPANY_NAME = "Wattino"
    COMPANY_WEB = "https://www.wattino.eu"
    COMPANY_PHONE = os.getenv("COMPANY_PHONE", "+420 730 587 857")
    COMPANY_CONTACT_PERSON = os.getenv("COMPANY_CONTACT_PERSON", "Dominik Mašek")
    COMPANY_CREDENTIALS = "Oficiální dodavatel fotovoltaických systémů pro ČEZ ESCO"
    TREETINO_CATALOG_URL = os.getenv("TREETINO_CATALOG_URL", "https://www.treetino.eu/katalog-treetino-2026.pdf")

    # --- HR Oddělení (Autonomní nábor obchodníků napříč EU) ---
    HR_DAILY_TARGET = int(os.getenv("HR_DAILY_TARGET", "20"))
    HR_ONEPAGER_CS_URL = os.getenv("HR_ONEPAGER_CS_URL", "https://www.treetino.eu/one-pager-obchodnici-cz.pdf")
    HR_ONEPAGER_EN_URL = os.getenv("HR_ONEPAGER_EN_URL", "https://www.treetino.eu/one-pager-sales-en.pdf")
    DASHBOARD_PORT = int(os.getenv("DASHBOARD_PORT", "8080"))


def validate_config():
    """Zkontroluje, zda jsou vyplněné základní údaje a vypíše varování."""
    warnings = []
    if not Config.EMAIL_PASSWORD:
        warnings.append("EMAIL_PASSWORD není nastaveno – odesílání ani čtení e-mailů nebude fungovat.")
    if not Config.TELEGRAM_BOT_TOKEN or not Config.TELEGRAM_CHAT_ID:
        warnings.append("TELEGRAM_BOT_TOKEN nebo TELEGRAM_CHAT_ID není nastaveno – notifikace na mobil nebudou chodit.")
    if not Config.EPOPTAVKA_USER and not Config.AAAPOPTAVKA_USER:
        warnings.append("Nejsou vyplněny přihlašovací údaje k ePoptávka ani AAAPoptávka.")
    return warnings
