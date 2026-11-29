"""
Generátor nabídek na míru pro Wattino (FVE a elektroinstalace)
Využívá AI (Google Gemini nebo OpenAI) s robustní fallback šablonou.
"""
import re
from typing import Dict, Any, Tuple
from config import Config

# System prompt s kompletním kontextem a argumenty firmy Wattino
WATTINO_SYSTEM_PROMPT = """
Jsi zkušený a vstřícný obchodně-technický specialista české společnosti Wattino (www.wattino.eu).
Společnost Wattino je lídr v oblasti moderní fotovoltaiky a elektroinstalací a je OFICIÁLNÍM DODAVATELEM fotovoltaických systémů pro ČEZ ESCO.

Nabízené portfolio a služby:
- Klasické fotovoltaické elektrárny (pro rodinné domy, firmy i obce)
- Prémiová řešení: fotovoltaické fasády, pergoly, ploty, balkóny a chytré FVE carporty (přístřešky pro auta s integrovanou FVE)
- Kompletní elektroinstalace, rozvaděče, wallboxy a nabíjecí stanice pro elektromobily
- Bateriová úložiště a energetický management
- Kompletní vyřízení dotace (Nová zelená úsporám, dotační programy pro firmy) na klíč bez starostí
- Odborná diagnostika, revize elektro, servis a čištění FVE

Tvůj úkol:
Napiš personalizovanou, věcnou a vysoce profesionální odpověď (e-mailovou nabídku) na novou poptávku, která právě dorazila z poptávkového portálu (ePoptávka nebo AAA Poptávka).

Pravidla pro styl a obsah e-mailu:
1. Oslovení: Pokud znáš příjmení, oslov: "Vážený pane [Příjmení]" / "Vážená paní [Příjmení]", případně "Dobrý den,".
2. Reakce na konkrétní zadání: Přímo v textu reaguj na to, co klient poptává (např. výkon v kWp, baterie, lokalitu, typ objektu nebo elektroinstalaci). Dej klientovi najevo, že jsi jeho poptávku skutečně četl.
3. Klíčové výhody Wattino:
   - Zmiň, že jsme dodavatelem pro ČEZ ESCO (garance maximální kvality a spolehlivosti).
   - Zmiň kompletní realizaci na klíč včetně vyřízení dotace (např. NZÚ) a elektro revize.
4. Cenová opatrnost: Nevymýšlej si přesnou pevnou cenu, pokud v zadání chybí technické detaily. Místo toho nabídni nezávazné zpracování přesné kalkulace a 3D technického návrhu na míru.
5. Výzva k akci (Call to Action): Zdvořile navrhni krátký 5minutový telefonát nebo nezávaznou obhlídku, kde proberete technické detaily (typ střechy/krytiny, roční spotřebu).
6. Tón: Sebevědomý, vstřícný, věcný, moderní, bez agresivního nátlaku a bez prázdných klišé.
7. Podpis:
   S přátelským pozdravem,
   Tým Wattino – Váš partner v moderní energetice
   Oficiální dodavatel fotovoltaických systémů pro ČEZ ESCO
   Web: www.wattino.eu
   E-mail: portaly@wattino.eu
   Tel: +420 730 587 857

VÝSTUP FORMÁTUJ TAKTO:
PŘEDMĚT: [Zde napiš výstižný předmět e-mailu]
TEXT:
[Zde napiš samotný text e-mailu]
"""


def _clean_text_for_display(text: str) -> str:
    """Očistí text od zbytečných mezer a prázdných řádků."""
    return text.strip()


def _format_html_email(subject: str, body_text: str) -> str:
    """Převede prostý text nabídky do elegantního responzivního HTML e-mailu."""
    # Převedení odstavců a odrážek na HTML
    paragraphs = body_text.split("\n\n")
    html_paragraphs = []
    
    for p in paragraphs:
        p_clean = p.strip()
        if not p_clean:
            continue
        if p_clean.startswith("- ") or p_clean.startswith("• "):
            items = p_clean.split("\n")
            bullet_pattern = re.compile(r'^[•\-]\s*')
            li_tags = "".join(f"<li style='margin-bottom: 6px;'>{bullet_pattern.sub('', item)}</li>" for item in items if item.strip())
            html_paragraphs.append(f"<ul style='margin: 12px 0 16px 20px; padding: 0;'>{li_tags}</ul>")
        else:
            # Nahrazení jednoduchých konců řádků za <br>
            formatted = p_clean.replace("\n", "<br>")
            # Zvýraznění ČEZ ESCO
            formatted = formatted.replace("ČEZ ESCO", "<strong>ČEZ ESCO</strong>")
            html_paragraphs.append(f"<p style='margin: 0 0 14px 0; line-height: 1.6;'>{formatted}</p>")

    content_html = "\n".join(html_paragraphs)

    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{subject}</title>
</head>
<body style="margin: 0; padding: 20px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f7f9fa; color: #222222;">
    <table align="center" border="0" cellpadding="0" cellspacing="0" width="100%" style="max-width: 620px; background-color: #ffffff; border-radius: 8px; border: 1px solid #e5e9ec; box-shadow: 0 2px 8px rgba(0,0,0,0.04); overflow: hidden;">
        <!-- Header -->
        <tr>
            <td style="padding: 24px 32px; background-color: #0b1a2d; color: #ffffff;">
                <table width="100%" border="0" cellspacing="0" cellpadding="0">
                    <tr>
                        <td>
                            <h2 style="margin: 0; font-size: 22px; font-weight: 700; letter-spacing: 0.5px; color: #ffffff;">WATTINO</h2>
                            <p style="margin: 4px 0 0 0; font-size: 12px; color: #a0aec0; letter-spacing: 0.2px;">SOLÁRNÍ SYSTÉMY & ELEKTROINSTALACE | PARTNER ČEZ ESCO</p>
                        </td>
                        <td align="right">
                            <span style="display: inline-block; background-color: #0098ea; color: #ffffff; padding: 4px 10px; border-radius: 12px; font-size: 11px; font-weight: 600;">DODAVATEL ČEZ ESCO</span>
                        </td>
                    </tr>
                </table>
            </td>
        </tr>

        <!-- Body -->
        <tr>
            <td style="padding: 32px 32px 24px 32px; font-size: 15px; color: #2d3748;">
                {content_html}
            </td>
        </tr>

        <!-- Footer -->
        <tr>
            <td style="padding: 20px 32px; background-color: #edf2f7; border-top: 1px solid #e2e8f0; font-size: 13px; color: #4a5568;">
                <table width="100%" border="0" cellspacing="0" cellpadding="0">
                    <tr>
                        <td>
                            <strong>Wattino s.r.o.</strong><br>
                            Oficiální dodavatel systémů pro ČEZ ESCO<br>
                            Web: <a href="https://www.wattino.eu" style="color: #0098ea; text-decoration: none;">www.wattino.eu</a> | Tel: +420 730 587 857
                        </td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>
</body>
</html>
"""


def _generate_with_template(client_name: str, location: str, description: str) -> Tuple[str, str, str]:
    """Inteligentní šablonový generátor pro případ, že není k dispozici AI API."""
    name_greeting = "Dobrý den,"
    if client_name and client_name.strip():
        parts = client_name.strip().split()
        last_name = parts[-1]
        name_greeting = f"Dobrý den, pane/paní {last_name},"

    loc_str = f" v lokalitě {location}" if location and location.strip() else ""
    
    subject = f"Reakce na Vaši poptávku: Fotovoltaické řešení – Wattino (dodavatel ČEZ ESCO)"
    
    body_text = f"""{name_greeting}

reaguji na Vaši poptávku ohledně fotovoltaického řešení a elektroinstalace{loc_str}.

V naší společnosti Wattino (www.wattino.eu) se specializujeme na kompletní dodávky fotovoltaických elektráren a moderních energetických řešení na klíč. O kvalitě a spolehlivosti našich technologií svědčí i to, že jsme oficiálním dodavatelem fotovoltaických systémů pro ČEZ ESCO.

Co pro Vás v rámci poptávky rádi zajistíme:
• Detailní technický návrh optimalizovaný přímo pro Váš objekt a spotřebu
• Kompletní vyřízení dotace (např. Nová zelená úsporám) bez zbytečného papírování
• Instalaci prověřených technologií s dlouhou životností a zárukou
• Kompletní elektroinstalaci včetně revizní zprávy a připojení k distribuční síti

Rádi pro Vás nezávazně zpracujeme předběžnou kalkulaci a návrh řešení. Kdy by se Vám v nejbližších dnech hodil krátký telefonát pro upřesnění několika technických parametrů (typ střechy, současná roční spotřeba elektřiny)?

Případně nám můžete odpovědět přímo na tento e-mail.

S pozdravem,

Tým Wattino – Váš partner v moderní energetice
Oficiální dodavatel fotovoltaických systémů pro ČEZ ESCO
Web: https://www.wattino.eu
E-mail: portaly@wattino.eu
Tel: {Config.COMPANY_PHONE}
"""
    body_html = _format_html_email(subject, body_text)
    return subject, body_text, body_html


def _generate_with_gemini(client_name: str, location: str, description: str) -> Tuple[str, str, str]:
    """Generování nabídky přes Google Gemini API."""
    import google.generativeai as genai
    genai.configure(api_key=Config.GEMINI_API_KEY)
    
    # Použijeme stabilní model Gemini
    model = genai.GenerativeModel("gemini-3.8-flash", system_instruction=WATTINO_SYSTEM_PROMPT)
    
    user_prompt = f"""
Nová poptávka z portálu:
- Jméno klienta: {client_name or 'Není uvedeno'}
- Lokalita: {location or 'Česká republika'}
- Zadání klienta:
{description}

Napiš nabídku dle zadaných pravidel.
Nezapomeň dodržet formát:
PŘEDMĚT: [Předmět]
TEXT:
[Text e-mailu]
"""
    response = model.generate_content(user_prompt)
    resp_text = response.text.strip()
    
    # Rozparsování předmětu a těla
    subject_match = re.search(r"PŘEDMĚT:\s*(.+)", resp_text, re.IGNORECASE)
    if subject_match:
        subject = subject_match.group(1).strip()
        body_text = re.sub(r"PŘEDMĚT:.+?\n(TEXT:\s*)?", "", resp_text, flags=re.IGNORECASE).strip()
    else:
        subject = "Nabídka řešení fotovoltaiky – Wattino (dodavatel ČEZ ESCO)"
        body_text = resp_text

    body_html = _format_html_email(subject, body_text)
    return subject, body_text, body_html


def _generate_with_openai(client_name: str, location: str, description: str) -> Tuple[str, str, str]:
    """Generování nabídky přes OpenAI API."""
    from openai import OpenAI
    client = OpenAI(api_key=Config.OPENAI_API_KEY)

    user_prompt = f"""
Nová poptávka z portálu:
- Jméno klienta: {client_name or 'Není uvedeno'}
- Lokalita: {location or 'Česká republika'}
- Zadání klienta:
{description}

Napiš nabídku dle zadaných pravidel.
Nezapomeň dodržet formát:
PŘEDMĚT: [Předmět]
TEXT:
[Text e-mailu]
"""
    completion = client.chat.completions.create(
        model=Config.OPENAI_MODEL,
        messages=[
            {"role": "system", "content": WATTINO_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt}
        ],
        temperature=0.7
    )
    resp_text = completion.choices[0].message.content.strip()

    subject_match = re.search(r"PŘEDMĚT:\s*(.+)", resp_text, re.IGNORECASE)
    if subject_match:
        subject = subject_match.group(1).strip()
        body_text = re.sub(r"PŘEDMĚT:.+?\n(TEXT:\s*)?", "", resp_text, flags=re.IGNORECASE).strip()
    else:
        subject = "Nabídka fotovoltaického systému – Wattino (dodavatel ČEZ ESCO)"
        body_text = resp_text

    body_html = _format_html_email(subject, body_text)
    return subject, body_text, body_html


def generate_treetino_bilingual_offer(
    client_name: str,
    location: str,
    title: str,
    description: str,
    country: str = "CZ",
    sector: str = "FVE",
    quote_url: str = "",
    quote_amount: str = "",
    requested_kw: float = 0.0
) -> Dict[str, str]:
    """
    Vygeneruje nabídku Treetino pro veřejnou zakázku:
    1. Automaticky spočítá požadovaný výkon (např. 100 kW) a nakombinuje přesný počet
       stromů Treetino V1 (49,8 kW ≈ 50 kW) a V2 (12 kW), aby nabídka plně pokryla potřebu zadavatele.
    2. Pokud je zakázka ze zahraničí (DE, AT, FR, PL, SK...), vygeneruje:
       - Originální nabídku v jazyce zadavatele (subject, body_text, body_html)
       - Kompletní český překlad této odeslané nabídky (subject_cs, body_cs) pro kontrolu v dashboardu!
    """
    from treetino_configurator import extract_requested_kw, configure_treetino_solution

    c_code = (country or "CZ").upper()
    req_kw = requested_kw if requested_kw and requested_kw > 0 else extract_requested_kw(title, description)
    cfg = configure_treetino_solution(req_kw, c_code)

    last_name = client_name.strip().split()[-1] if (client_name and client_name.strip()) else ""
    loc_str = f" ({location})" if location and location.strip() else ""

    # 1. ČESKÁ VERZE NABÍDKY (použije se pro ČR a zároveň jako český překlad u všech zahraničních nabídek)
    greeting_cs = f"Vážený pane / Vážená paní {last_name}," if last_name else "Vážený zadavateli,"
    quote_block_cs = ""
    if quote_amount or quote_url:
        quote_block_cs = "\nCenová kalkulace ze systému Treetino:\n"
        if quote_amount:
            quote_block_cs += f"• Celková nabídková cena: {quote_amount}\n"
        if quote_url:
            quote_block_cs += f"• Kompletní položková nabídka (PDF): {quote_url}\n"

    subject_cs = f"Nabídka k veřejné zakázce ({req_kw:g} kW): {cfg['combo_short_cs']}{loc_str} — Treetino"
    body_cs = f"""{greeting_cs}

v návaznosti na vyhlášenou veřejnou zakázku "{title}"{loc_str} s požadovaným výkonem cca {req_kw:g} kW Vám předkládáme technické a cenové řešení společnosti Treetino Corp s.r.o. (www.treetino.eu).

NAVRŽENÁ KONFIGURACE PRO POKRYTÍ VAŠEHO POŽADAVKU ({req_kw:g} kW):
• Sestava: {cfg['summary_cs']}
• Výhoda oproti konvenční instalaci: Každý energetický strom Treetino V1 (49,8 kW = 13,8 kWp FVE + 36 kW tiché vertikální VTE) vyžaduje půdorys pouze 1 m² u paty kmene a vůbec nezatěžuje statiku střech budov.
• Nepřetržitá výroba 24/7: Kombinace 300 ks TopCon solárních článků a 12 vertikálních mikroturbín na každém stromu V1 zajišťuje výrobu elektrické energie ve dne, v noci i v zimních měsících (start větrných turbín již od 1,8 m/s).
• Rychlost dodání a záruky: Výroba a instalace na klíč do 2 měsíců, záruka 15 let na ocelový skelet a 25 let na výkon, kompletní inženýring, elektroinstalace a revize.
{quote_block_cs}
Rádi Vám obratem doplníme veškeré přílohy dle zadávací dokumentace. Kdy by se Vám hodil krátký telefonát k upřesnění detailů?

S úctou,

Dominik Mašek (CEO) & Jakub Lustyk (CTO)
Treetino Corp s.r.o. — Smart Solar & Wind Energy Trees
Web: https://www.treetino.eu
E-mail: {Config.EMAIL_USER}
Tel: +420 730 587 857 (CZ) | +420 778 273 427 (EN/EU)
"""

    # 2. CIZOJAZYČNÁ VERZE DLE STÁTU ZADAVATELE (pro odeslání do zahraničí)
    if c_code in ("DE", "AT"):
        greeting_lang = f"Sehr geehrte(r) Frau / Herr {last_name}," if last_name else "Sehr geehrte Damen und Herren,"
        quote_block_lang = ""
        if quote_amount or quote_url:
            quote_block_lang = "\nPreiskalkulation aus dem Treetino-Angebotssystem:\n"
            if quote_amount:
                quote_block_lang += f"• Angebotspreis gesamt: {quote_amount}\n"
            if quote_url:
                quote_block_lang += f"• Detailliertes Leistungsverzeichnis (PDF): {quote_url}\n"

        subject_lang = f"Angebot zur Ausschreibung ({req_kw:g} kW): {cfg['summary_lang'].split(' — ')[0]}{loc_str} — Treetino"
        body_lang = f"""{greeting_lang}

bezugnehmend auf Ihre öffentliche Ausschreibung "{title}"{loc_str} mit einer geforderten Leistung von ca. {req_kw:g} kW unterbreiten wir Ihnen hiermit das technische und kommerzielle Angebot der Treetino Corp s.r.o. (www.treetino.eu).

VORGESCHLAGENE KONFIGURATION ZUR ABDECKUNG IHRES BEDARFS ({req_kw:g} kW):
• Systemlösung: {cfg['summary_lang']}
• Statischer & räumlicher Vorteil: Jeder Treetino Energiebaum V1 (49,8 kW = 13,8 kWp Photovoltaik + 36 kW vertikale Windturbinen) benötigt lediglich 1 m² Grundfläche am Stammfuß und belastet keine Dachstatik.
• 24/7 Hybrid-Stromerzeugung: Die Kombination aus 300 TopCon-Solarzellen und 12 geräuscharmen vertikalen Windturbinen pro V1-Baum sichert die Energieproduktion bei Tag, Nacht und im Winter (Anlaufwindgeschwindigkeit ab 1,8 m/s).
• Lieferung & Garantie: Schlüsselfertige Lieferung und Montage innerhalb von 2 Monaten, 15 Jahre Garantie auf die Stahlkonstruktion und 25 Jahre Leistungsgarantie.
{quote_block_lang}
Gerne übersenden wir Ihnen alle erforderlichen Nachweise gemäß den Vergabeunterlagen. Wann passt Ihnen ein kurzes Telefonat zur Abstimmung?

Mit freundlichen Grüßen

Dominik Mašek (CEO) & Jakub Lustyk (CTO)
Treetino Corp s.r.o. — Smart Solar & Wind Energy Trees
Web: https://www.treetino.eu
E-mail: {Config.EMAIL_USER}
Tel: +420 778 273 427 (EN/DE) | +420 730 587 857
"""
    elif c_code == "FR":
        greeting_lang = f"Madame, Monsieur {last_name}," if last_name else "Madame, Monsieur,"
        quote_block_lang = ""
        if quote_amount or quote_url:
            quote_block_lang = "\nOffre financière Treetino :\n"
            if quote_amount:
                quote_block_lang += f"• Montant total de l'offre : {quote_amount}\n"
            if quote_url:
                quote_block_lang += f"• Devis détaillé (PDF) : {quote_url}\n"

        subject_lang = f"Offre pour le marché public ({req_kw:g} kW) : {cfg['summary_lang'].split(' — ')[0]}{loc_str} — Treetino"
        body_lang = f"""{greeting_lang}

En réponse à votre appel d'offres public "{title}"{loc_str} pour une puissance requise d'environ {req_kw:g} kW, nous vous présentons la proposition technique et financière de Treetino Corp s.r.o. (www.treetino.eu).

CONFIGURATION PROPOSÉE POUR COUVRIR VOTRE BESOIN ({req_kw:g} kW) :
• Configuration : {cfg['summary_lang']}
• Avantage structurel : Chaque arbre énergétique Treetino V1 (49,8 kW = 13,8 kWc solaire + 36 kW éolien vertical silencieux) n'occupe que 1 m² au sol sans aucune charge sur la toiture des bâtiments.
• Production hybride 24h/24 et 7j/7 : Combinaison de 300 cellules solaires TopCon et de 12 micro-turbines verticales par arbre V1 (démarrage dès 1,8 m/s de vent).
• Délai et garanties : Fabrication et installation clé en main sous 2 mois, garantie de 15 ans sur la structure et 25 ans sur le rendement.
{quote_block_lang}
Nous restons à votre disposition pour fournir tous les documents techniques requis par le cahier des charges.

Cordialement,

Dominik Mašek (CEO) & Jakub Lustyk (CTO)
Treetino Corp s.r.o. — Smart Solar & Wind Energy Trees
Web: https://www.treetino.eu
E-mail: {Config.EMAIL_USER}
Tel: +420 778 273 427
"""
    elif c_code == "PL":
        greeting_lang = f"Szanowni Państwo ({last_name})," if last_name else "Szanowni Państwo,"
        quote_block_lang = ""
        if quote_amount or quote_url:
            quote_block_lang = "\nKalkulacja cenowa z systemu Treetino:\n"
            if quote_amount:
                quote_block_lang += f"• Całkowita cena ofertowa: {quote_amount}\n"
            if quote_url:
                quote_block_lang += f"• Szczegółowy kosztorys ofertowy (PDF): {quote_url}\n"

        subject_lang = f"Oferta do zamówienia publicznego ({req_kw:g} kW): {cfg['summary_lang'].split(' — ')[0]}{loc_str} — Treetino"
        body_lang = f"""{greeting_lang}

w odpowiedzi na ogłoszone zamówienie publiczne "{title}"{loc_str} o wymaganej mocy ok. {req_kw:g} kW, przedstawiamy ofertę techniczno-cenową firmy Treetino Corp s.r.o. (www.treetino.eu).

PROPONOWANA KONFIGURACJA POKRYWAJĄCA PAŃSTWA ZAPOTRZEBOWANIE ({req_kw:g} kW):
• Zestawienie: {cfg['summary_lang']}
• Zaleta konstrukcyjna: Każde drzewo energetyczne Treetino V1 (49,8 kW = 13,8 kWp FVE + 36 kW cichych turbin wiatrowych) zajmuje jedynie 1 m² powierzchni u podstawy pnia i nie obciąża konstrukcji dachu.
• Produkcja energii 24/7: Połączenie 300 ogniw TopCon oraz 12 pionowych mikroturbin wiatrowych na każdym drzewie V1 (start już od 1,8 m/s).
• Dostawa i gwarancja: Realizacja pod klucz w ciągu 2 miesięcy, 15 lat gwarancji na konstrukcję oraz 25 lat na wydajność.
{quote_block_lang}
Chętnie prześlemy wszelkie załączniki wymagane w SWZ.

Z poważaniem,

Dominik Mašek (CEO) & Jakub Lustyk (CTO)
Treetino Corp s.r.o. — Smart Solar & Wind Energy Trees
Web: https://www.treetino.eu
E-mail: {Config.EMAIL_USER}
Tel: +420 730 587 857 | +420 778 273 427
"""
    elif c_code == "SK":
        greeting_lang = f"Vážený pán / Vážená pani {last_name}," if last_name else "Vážený obstarávateľ,"
        quote_block_lang = ""
        if quote_amount or quote_url:
            quote_block_lang = "\nCenová kalkulácia zo systému Treetino:\n"
            if quote_amount:
                quote_block_lang += f"• Celková ponuková cena: {quote_amount}\n"
            if quote_url:
                quote_block_lang += f"• Detailná položková ponuka (PDF): {quote_url}\n"

        subject_lang = f"Cenová ponuka k verejnému obstarávaniu ({req_kw:g} kW): {cfg['summary_lang'].split(' — ')[0]}{loc_str} — Treetino"
        body_lang = f"""{greeting_lang}

v nadväznosti na vyhlásené verejné obstarávanie "{title}"{loc_str} s požadovaným výkonom cca {req_kw:g} kW Vám predkladáme technické a cenové riešenie spoločnosti Treetino Corp s.r.o. (www.treetino.eu).

NAVRHNUTÁ KONFIGURÁCIA PRE POKRYTIE VAŠEJ POTREBY ({req_kw:g} kW):
• Zostava: {cfg['summary_lang']}
• Výhoda oproti klasickej inštalácii: Každý energetický strom Treetino V1 (49,8 kW = 13,8 kWp FVE + 36 kW tiché vertikálne VTE) vyžaduje pôdorys iba 1 m² a nijako nezaťažuje statiku striech.
• Nepretržitá výroba 24/7: Kombinácia 300 ks TopCon solárnych článkov a 12 vertikálnych mikroturbín na každom strome V1 (štart už od 1,8 m/s).
• Dodanie a záruky: Výroba a montáž na kľúč do 2 mesiacov, záruka 15 rokov na oceľový skelet a 25 rokov na výkon.
{quote_block_lang}
S úctou,

Dominik Mašek (CEO) & Jakub Lustyk (CTO)
Treetino Corp s.r.o. — Smart Solar & Wind Energy Trees
Web: https://www.treetino.eu
E-mail: {Config.EMAIL_USER}
Tel: +420 730 587 857
"""
    elif c_code == "CZ":
        subject_lang = subject_cs
        body_lang = body_cs
    else:
        greeting_lang = f"Dear Mr./Ms. {last_name}," if last_name else "Dear Contracting Authority,"
        quote_block_lang = ""
        if quote_amount or quote_url:
            quote_block_lang = "\nPricing Quotation from Treetino System:\n"
            if quote_amount:
                quote_block_lang += f"• Total Tender Price: {quote_amount}\n"
            if quote_url:
                quote_block_lang += f"• Detailed Itemized Quotation (PDF): {quote_url}\n"

        subject_lang = f"Public Tender Proposal ({req_kw:g} kW): {cfg['summary_lang'].split(' — ')[0]}{loc_str} — Treetino"
        body_lang = f"""{greeting_lang}

In response to your public procurement notice "{title}"{loc_str} requiring approximately {req_kw:g} kW of renewable energy capacity, we are pleased to submit the technical and commercial proposal of Treetino Corp s.r.o. (www.treetino.eu).

PROPOSED CONFIGURATION TO COVER YOUR CAPACITY REQUIREMENT ({req_kw:g} kW):
• System Configuration: {cfg['summary_lang']}
• Footprint & Structural Advantage: Each Treetino Energy Tree V1 (49.8 kW = 13.8 kWp solar PV + 36 kW silent vertical wind turbines) requires only 1 m² of ground footprint and places zero load on building roofs.
• 24/7 Hybrid Generation: Combines 300 TopCon solar cells and 12 vertical micro-turbines per V1 tree (cut-in wind speed from 1.8 m/s).
• Delivery & Warranty: Turnkey delivery and installation within 2 months, 15-year structural warranty and 25-year performance warranty.
{quote_block_lang}
Kind regards,

Dominik Mašek (CEO) & Jakub Lustyk (CTO)
Treetino Corp s.r.o. — Smart Solar & Wind Energy Trees
Web: https://www.treetino.eu
E-mail: {Config.EMAIL_USER}
Tel: +420 778 273 427
"""

    body_html = _format_html_email(subject_lang, body_lang)
    return {
        "subject": subject_lang,
        "body_text": body_lang,
        "body_html": body_html,
        "subject_cs": subject_cs,
        "body_cs": body_cs,
        "requested_kw": req_kw,
        "recommended_config_cs": cfg["summary_cs"],
        "combo_short_cs": cfg["combo_short_cs"]
    }


def _generate_treetino_tender_offer(client_name: str, location: str, description: str,
                                    sector: str = "FVE", quote_url: str = "", quote_amount: str = "",
                                    title: str = "", country: str = "CZ", requested_kw: float = 0.0) -> Tuple[str, str, str]:
    res = generate_treetino_bilingual_offer(
        client_name=client_name,
        location=location,
        title=title or "Veřejná zakázka OZE",
        description=description,
        country=country,
        sector=sector,
        quote_url=quote_url,
        quote_amount=quote_amount,
        requested_kw=requested_kw
    )
    return res["subject"], res["body_text"], res["body_html"]


def generate_offer(client_name: str, location: str, description: str,
                   brand: str = "Wattino", sector: str = "FVE",
                   quote_url: str = "", quote_amount: str = "") -> Tuple[str, str, str]:
    """
    Hlavní vstupní funkce pro vygenerování nabídky.
    - Pokud jde o TREETINO (veřejné zakázky na FVE i Větrné elektrárny), generuje nabídku Treetino.
    - Pokud jde o WATTINO (běžné soukromé poptávky od lidí), generuje nabídku Wattino.
    Vrací (subject, body_text, body_html).
    """
    if brand == "Treetino":
        return _generate_treetino_tender_offer(
            client_name=client_name,
            location=location,
            description=description,
            sector=sector,
            quote_url=quote_url,
            quote_amount=quote_amount
        )

    provider = Config.AI_PROVIDER
    
    if provider == "gemini" and Config.GEMINI_API_KEY and Config.GEMINI_API_KEY != "vase_gemini_api_key_zde":
        try:
            return _generate_with_gemini(client_name, location, description)
        except Exception as e:
            print(f"[AI GENERATOR] Chyba Gemini API: {e}, použije se šablona.")
            return _generate_with_template(client_name, location, description)
            
    elif provider == "openai" and Config.OPENAI_API_KEY:
        try:
            return _generate_with_openai(client_name, location, description)
        except Exception as e:
            print(f"[AI GENERATOR] Chyba OpenAI API: {e}, použije se šablona.")
            return _generate_with_template(client_name, location, description)
            
    else:
        # Šablona bez nutnosti AI API klíčů
        return _generate_with_template(client_name, location, description)


def generate_follow_up_offer(lead: Dict[str, Any]) -> Tuple[str, str, str]:
    """
    Vygeneruje zdvořilý připomínací e-mail (follow-up) po 5 dnech bez odpovědi.
    - TREETINO: pro všechny veřejné zakázky (jak na FVE, tak na Větrné elektrárny)
    - WATTINO: pro běžné soukromé poptávky od lidí
    """
    client_name = lead.get("client_name") or "Vážený zadavateli"
    brand = lead.get("brand") or ("Treetino" if lead.get("is_public_tender") else "Wattino")
    title = lead.get("title") or "fotovoltaické a energetické řešení"
    sector = lead.get("sector") or "FVE"
    orig_subject = lead.get("offer_subject") or f"Nabídka: {title}"

    subject = f"Re: {orig_subject} – Připomenutí nabídky a dotaz ke stavu"

    name_greeting = f"Dobrý den, pane/paní {client_name.split()[-1]}," if " " in client_name else "Dobrý den,"

    if brand == "Treetino":
        tech_area = "větrných elektráren a energetických systémů" if sector == "VTE" else "fotovoltaické elektrárny (FVE) a solárních technologií"
        brand_intro = (
            f"v návaznosti na naši zaslanou cenovou nabídku k výběrovému řízení v oblasti {tech_area} za společnost Treetino "
            "bychom se rádi informovali, zda Vám veškeré podklady v pořádku dorazily a v jaké fázi se posouzení zakázky nachází."
        )
        signature = f"""
S přátelským pozdravem,

Tým Treetino – Fotovoltaické & větrné energetické systémy
E-mail: {Config.EMAIL_USER}
Tel: {Config.COMPANY_PHONE}
"""
    else:
        brand_intro = (
            "obracím se na Vás s krátkým dotazem ohledně naší nabídky pro fotovoltaické řešení společnosti Wattino (oficiální dodavatel pro ČEZ ESCO). "
            "Chtěli jsme se ujistit, že Vám naše podklady v pořádku dorazily a zda máte k technickému řešení či kalkulaci jakékoliv doplňující otázky."
        )
        signature = f"""
S přátelským pozdravem,

Tým Wattino – Váš partner v moderní energetice
Oficiální dodavatel fotovoltaických systémů pro ČEZ ESCO
Web: https://www.wattino.eu
E-mail: {Config.EMAIL_USER}
Tel: {Config.COMPANY_PHONE}
"""

    body_text = f"""{name_greeting}

{brand_intro}

Pokud výběrové řízení či poptávka stále probíhá, rádi Vám operativně doplníme jakékoliv technické specifikace, položkový rozpočet nebo reference z obdobných realizací.

Kdy by se Vám hodil krátký telefonát pro shrnutí detailů?

{signature}
"""
    body_html = _format_html_email(subject, body_text)
    return subject, body_text, body_html
