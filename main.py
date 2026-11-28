"""
Hlavní spouštěcí skript aplikace Wattino Lead Bot
"""
import sys
import argparse
from config import Config, validate_config
from database import init_db, get_lead_stats
from scheduler import Coordinator


def cmd_run():
    """Spustí bota i webový dashboard v plně autonomním režimu."""
    import threading
    from web_dashboard import start_dashboard

    warnings = validate_config()
    if warnings:
        print("\n⚠️  UPOZORNĚNÍ PRO KONFIGURACI:")
        for w in warnings:
            print(f"  • {w}")
        print("  Zkontrolujte nastavení v souboru .env\n")

    dashboard_thread = threading.Thread(target=start_dashboard, args=(8080,), daemon=True)
    dashboard_thread.start()

    coordinator = Coordinator()
    coordinator.run_loop()


def cmd_status():
    """Zobrazí aktuální stav a statistiky poptávek v databázi."""
    init_db()
    stats = get_lead_stats()
    print("\n" + "=" * 45)
    print("📊 PŘEHLED POPTÁVEK – WATTINO LEAD BOT")
    print("=" * 45)
    print(f"Celkem evidovaných poptávek:  {stats.get('TOTAL', 0)}")
    print(f"  • Nové k vyčtení (NEW):     {stats.get('NEW', 0)}")
    print(f"  • Čekající na 5 min limit:  {stats.get('OFFER_SCHEDULED', 0)}")
    print(f"  • Odeslané nabídky:         {stats.get('OFFER_SENT', 0)}")
    print(f"  • 🔥 KLIENTI ODPOVĚDĚLI:    {stats.get('REPLIED', 0)}")
    print(f"  • K ručnímu posouzení:      {stats.get('MANUAL_REVIEW', 0)}")
    print(f"  • Chyby:                    {stats.get('ERROR', 0)}")
    print("=" * 45 + "\n")


def cmd_test_ai():
    """Otestuje generátor nabídek na ukázkové FVE poptávce."""
    from offer_generator import generate_offer
    print("\n--- TEST GENEROVÁNÍ NABÍDKY ---")
    sample_desc = (
        "Poptávám kompletní dodávku fotovoltaiky na rodinný dům v Orlové. "
        "Střecha je sedlová s taškami, orientace na jih. Chtěl bych výkon cca 10 kWp "
        "a bateriové úložiště. Máme roční spotřebu cca 7 MWh. Chci vyřídit dotaci."
    )
    print(f"Vstupní zadání:\n{sample_desc}\n")
    print(f"Aktivní AI provider: {Config.AI_PROVIDER}")
    print("Generuji nabídku...")
    subject, body_text, body_html = generate_offer(
        client_name="Petr Novák",
        location="Orlová",
        description=sample_desc
    )
    print("\n" + "=" * 50)
    print(f"PŘEDMĚT: {subject}")
    print("=" * 50)
    print(body_text)
    print("=" * 50)
    print("✅ Generování proběhlo úspěšně!\n")


def cmd_test_telegram():
    """Otestuje odeslání zkušební notifikace na Telegram."""
    from telegram_notifier import notify_client_replied
    print("\n--- TEST TELEGRAM NOTIFIKACE ---")
    if not Config.TELEGRAM_BOT_TOKEN or not Config.TELEGRAM_CHAT_ID:
        print("❌ Chyba: V souboru .env chybí TELEGRAM_BOT_TOKEN nebo TELEGRAM_CHAT_ID.")
        return

    sample_lead = {
        "client_name": "Ing. Karel Dvořák",
        "client_phone": "+420 730 123 456",
        "client_email": "karel.dvorak@example.cz",
        "location": "Ostrava - Poruba",
        "portal": "epoptavka",
        "detail_url": "https://www.epoptavka.cz"
    }
    sample_reply = "Dobrý den, vaše nabídka mě zaujala. Kdy byste se mohl stavit na obhlídku střechy a probrat dotaci?"

    print(f"Odesílám testovací zprávu na Chat ID: {Config.TELEGRAM_CHAT_ID}...")
    success = notify_client_replied(sample_lead, sample_reply)
    if success:
        print("✅ Zpráva byla úspěšně odeslána na váš Telegram!")
    else:
        print("❌ Nepodařilo se zprávu odeslat. Zkontrolujte token a chat id.")


def cmd_dashboard():
    """Spustí webový dashboard pro prohlížení v prohlížeči."""
    from web_dashboard import run_dashboard_server
    run_dashboard_server()


def main():
    parser = argparse.ArgumentParser(description="Wattino Lead Bot – Autonomní robot pro zpracování poptávek")
    parser.add_argument("command", choices=["run", "status", "test-ai", "test-telegram", "dashboard"], 
                        nargs="?", default="run", help="Příkaz ke spuštění (výchozí: run)")

    args = parser.parse_args()

    if args.command == "run":
        cmd_run()
    elif args.command == "status":
        cmd_status()
    elif args.command == "test-ai":
        cmd_test_ai()
    elif args.command == "test-telegram":
        cmd_test_telegram()
    elif args.command == "dashboard":
        cmd_dashboard()


if __name__ == "__main__":
    main()
