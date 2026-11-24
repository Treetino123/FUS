# ⚡️ Wattino Lead Bot

Plně autonomní robot pro zpracování poptávek z portálů **ePoptávka.cz** a **AAAPoptávka.cz** pro společnost **Wattino** ([www.wattino.eu](https://www.wattino.eu)).

---

## 🎯 Hlavní funkce systému

1. **24/7 sledování pošty:** Automaticky monitoruje příchozí notifikace z poptávkových portálů na adrese `portaly@wattino.eu`.
2. **Web scraping (Playwright):** Bezpečně se přihlásí na portál, odklikne zobrazení kontaktu a stáhne jméno, telefon a e-mail poptávajícího.
3. **AI generátor nabídek na míru:** Sestaví nabídku s argumenty Wattino (oficiální partner **ČEZ ESCO**, realizace na klíč, vyřízení dotace Nová zelená úsporám, revize elektro).
4. **Časovač 5 minut:** Nabídku zařadí do fronty a odešle ji přesně 5 minut po přijetí, aby působila přirozeně a lidsky.
5. **Hlídač odpovědí & Okamžitý Telegram alarm:** Jakmile zájemce na nabídku odpoví, mobil vám okamžitě pípne na Telegramu s **tlačítkem pro okamžité vytočení telefonního čísla** klienta!
6. **Web Dashboard:** Přehledné rozhraní přístupné z počítače i mobilu (`http://localhost:8080`).

---

## 📁 Struktura projektu

```
wattino-lead-bot/
├── config.py              # Konfigurace a validace proměnných prostředí
├── database.py            # SQLite databáze (leads.db) s historií poptávek a stavů
├── email_watcher.py       # IMAP sledování schránky pro nové poptávky
├── portal_scraper.py      # Playwright automatizace (přihlášení a vyčtení kontaktu)
├── offer_generator.py     # AI / šablonový generátor personalizovaných nabídek FVE
├── mailer.py              # Bezpečné SMTP odesílání nabídek (text + responzivní HTML)
├── reply_monitor.py       # IMAP hlídač odpovědí klientů (s filtrací automatických out-of-office zpráv)
├── telegram_notifier.py   # Odesílání zvukových notifikací na mobil s tlačítkem „📞 Zavolat“
├── web_dashboard.py       # Webový dashboard pro sledování všech leadů
├── scheduler.py           # Plánovač a koordinátor autonomního cyklu
├── main.py                # Hlavní CLI rozhraní
└── requirements.txt       # Závislosti
```

---

## 🚀 Rychlé zprovoznění

### 1. Zkopírování a vyplnění konfigurace `.env`
Vytvořte soubor `.env` (zkopírováním ze vzoru `.env.example`):
```bash
cp .env.example .env
```
Otevřete `.env` a doplňte:
* `EMAIL_PASSWORD`: Heslo ke schránce `portaly@wattino.eu`
* `EPOPTAVKA_USER` a `EPOPTAVKA_PASSWORD`: Přihlášení do ePoptávka.cz
* `AAAPOPTAVKA_USER` a `AAAPOPTAVKA_PASSWORD`: Přihlášení do AAAPoptávka.cz
* `TELEGRAM_BOT_TOKEN` a `TELEGRAM_CHAT_ID`: Údaje k vašemu Telegram botovi (viz níže)
* `GEMINI_API_KEY` nebo `OPENAI_API_KEY`: API klíč pro AI (pokud nezadáte, bot automaticky použije vestavěnou šablonu)

---

### 📲 Jak nastavit Telegram bota pro notifikace do mobilu (2 minuty):

1. Otevřete aplikaci **Telegram** v mobilu a vyhledejte kontakt: `@BotFather`.
2. Pošlete mu zprávu: `/newbot`.
3. Zadejte jméno (např. `Wattino Lead Bot`) a uživatelské jméno (např. `WattinoMyLeadBot`).
4. `@BotFather` vám obratem vrátí **HTTP API Token** (např. `7123456789:AAFx...`). Zkopírujte ho do `.env` k `TELEGRAM_BOT_TOKEN`.
5. Vyhledejte v Telegramu bota `@userinfobot` a klikněte na Start. Vypíše vám vaše **Id** (např. `123456789`). Zkopírujte ho do `.env` k `TELEGRAM_CHAT_ID`.
6. Ve svém novém botovi klikněte na **Start / Spustit**. Hotovo!

---

## 🛠 Spuštění a testování

Aktivujte virtuální prostředí:
```bash
source venv/bin/activate
```

### Otestování AI nabídky:
```bash
python main.py test-ai
```
Vygeneruje ukázkovou nabídku pro zadanou fiktivní poptávku na FVE.

### Otestování notifikace na Telegram:
```bash
python main.py test-telegram
```
Pošle na váš mobil zkušební notifikaci s tlačítkem pro vytočení telefonního čísla.

### Spuštění webového dashboardu:
```bash
python main.py dashboard
```
Otevřete v prohlížeči: [http://localhost:8080](http://localhost:8080)

### Spuštění plně autonomního bota:
```bash
python main.py run
```
Bot poběží nonstop:
- každých 30 s zkontroluje novou poštu
- proklikne novou zakázku na webu a stáhne telefon + e-mail
- vygeneruje nabídku na míru
- odpočítá 5 minut a nabídku odešle
- monitoruje schránku a jakmile klient odpoví, rozezvoní váš mobil na Telegramu!

---

## ☁️ Trvalý běh na serveru (VPS 24/7)

Aby bot běžel nonstop i při vypnutém počítači, doporučujeme jej umístit na levné VPS (např. Hetzner, Wedos, Forpsi za cca 100 Kč / měsíc) pod **systemd**:

Vytvořte soubor `/etc/systemd/system/wattino-lead-bot.service`:
```ini
[Unit]
Description=Wattino Lead Bot Daemon
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/wattino-lead-bot
ExecStart=/opt/wattino-lead-bot/venv/bin/python main.py run
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Povolení a spuštění služby:
```bash
sudo systemctl enable wattino-lead-bot
sudo systemctl start wattino-lead-bot
```
