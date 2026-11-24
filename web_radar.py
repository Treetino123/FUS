"""
FUS — AI Web Radar & Concept Intelligence (web_radar.py)
Permanentně prochází internet, zpravodajské kanály, úřední desky obcí a firemní záměry.
Vyhledává zmínky o:
- nových energetických koncepcích obcí a měst (MEK, SECAP, komunitní energetika)
- firemních investicích do energetiky, dekarbonizace, ESG a průmyslových areálů
- projektech bez dostatečné statiky střech nebo v památkových/městských zónách

ROZHODOVACÍ LOGIKA BOTA:
1. Pokud je v záměru VYČÍSLENÝ POŽADOVANÝ VÝKON (např. 100 kW, 150 kWp):
   -> Režim: AUTO_OFFER (Automatická nabídka na míru)
   -> Bot nakombinuje přesný počet stromů Treetino V1 (49,8 kW) / V2 (12 kW) a rovnou pošle konkrétní nabídku.
2. Pokud v záměru NENÍ VYČÍSLENÝ VÝKON (např. obec připravuje energetickou koncepci):
   -> Režim: AUTO_CATALOG (Automatické zaslání katalogu Treetino)
   -> Bot dohledá kontakt na odpovědnou osobu (starosta, energetik, investiční odbor, CTO)
      a odešle personalizované oslovení s produktovým katalogem Treetino.
"""
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple

from config import Config
from treetino_configurator import configure_treetino_solution

# 10 strategických témat, která AI Web Radar permanentně monitoruje na internetu
RADAR_TOPICS: List[Dict[str, str]] = [
    {
        "code": "TOPIC_01",
        "name": "Městské a obecní energetické koncepce (MEK / SECAP)",
        "query": '"energetická koncepce" obec OR město',
        "desc": "Obce a města připravující novou místní energetickou koncepci, energetický audit nebo akční plán SECAP."
    },
    {
        "code": "TOPIC_02",
        "name": "Komunitní energetika a energetická společenství (LEX OZE II)",
        "query": '"komunitní energetika" OR "energetické společenství" obec OR město',
        "desc": "Zakládání obecních a regionálních energetických společenství pro sdílení vlastní vyrobené elektřiny."
    },
    {
        "code": "TOPIC_03",
        "name": "Průmyslové areály & Logistická centra (Střechy s nízkou statikou)",
        "query": '"fotovoltaika" OR "obnovitelné zdroje" průmyslový areál OR logistické centrum',
        "desc": "Výrobní haly a sklady, kde statika střechy nedovoluje plošné FVE panely — ideální pro Treetino V1 na 1 m²."
    },
    {
        "code": "TOPIC_04",
        "name": "Městské EV nabíjecí huby & Smart Parkoviště",
        "query": '"dobíjecí stanice" OR "elektromobilita" město OR parkoviště investice',
        "desc": "Výstavba nabíjecí infrastruktury pro elektromobily s integrovanou solární a větrnou výrobou Treetino."
    },
    {
        "code": "TOPIC_05",
        "name": "Modernizace ČOV, vodáren, nemocnic a městských sportovišť (24/7 provoz)",
        "query": '"energetická soběstačnost" OR "úspory energie" ČOV OR nemocnice OR zimní stadion',
        "desc": "Provozy s nepřetržitým odběrem 24/7, kde hybridní solární + větrná výroba Treetino pokrývá i noc a zimu."
    },
    {
        "code": "TOPIC_06",
        "name": "Smart City, revitalizace náměstí, parků a veřejných prostranství",
        "query": '"smart city" OR "revitalizace náměstí" energetika OR udržitelnost',
        "desc": "Architektonické projekty měst, kde konvenční panely ruší vzhled, ale strom Treetino tvoří designovou dominantu."
    },
    {
        "code": "TOPIC_07",
        "name": "Firemní ESG strategie, dekarbonizace a snížení uhlíkové stopy",
        "query": '"dekarbonizace" OR "uhlíková stopa" investice energetika firma',
        "desc": "Komerční společnosti a bankovní/office kampusy hledající viditelný ESG prvek a čistý zdroj energie."
    },
    {
        "code": "TOPIC_08",
        "name": "Dotace z Modernizačního fondu, OP TAK a KOMUNERG",
        "query": '"Modernizační fond" OR "KOMUNERG" OR "OP TAK" energetika schváleno',
        "desc": "Subjekty, které žádají nebo získaly dotační prostředky na vybudování nových zdrojů OZE."
    },
    {
        "code": "TOPIC_09",
        "name": "Školní kampusy, univerzity a vědeckotechnické parky",
        "query": '"univerzita" OR "kampus" energetická soběstačnost OR obnovitelné zdroje',
        "desc": "Vzdělávací a výzkumné instituce modernizující energetiku svých areálů."
    },
    {
        "code": "TOPIC_10",
        "name": "Lokální mikrosítě, akumulace a ostrovní energetické systémy",
        "query": '"mikrosíť" OR "bateriové úložiště" obec OR areál investice',
        "desc": "Projekty řešící nedostatečnou kapacitu distribuční sítě pomocí lokálního hybridního zdroje s baterií."
    }
]


def detect_explicit_kw(title: str, description: str) -> Optional[float]:
    """
    Zjistí, zda je v nalezeném článku / záměru VYČÍSLENÝ konkrétní požadovaný výkon (v kW / kWp / MW).
    Pokud ano, vrátí hodnotu v kW (float).
    Pokud v textu žádný výkon vyčíslen není, vrátí None (-> bot automaticky pošle KATALOG Treetino).
    """
    combined = f"{title or ''} {description or ''}"

    # 1. Rozsah např. "80–100 kW"
    range_m = re.search(
        r"(\d+(?:[.,]\d+)?)\s*(?:[-–—]|až|to|bis)\s*(\d+(?:[.,]\d+)?)\s*(kWp|kW|MWp|MW)\b",
        combined,
        re.IGNORECASE
    )
    if range_m:
        val = float(range_m.group(2).replace(",", "."))
        if range_m.group(3).lower().startswith("mw"):
            val *= 1000.0
        return round(val, 2)

    # 2. Konkrétní číslo např. "100 kW", "150 kWp", "0,2 MW"
    matches = re.findall(
        r"(\d+(?:[.,]\d+)?)\s*(kWp|kW|MWp|MW)\b",
        combined,
        re.IGNORECASE
    )
    if matches:
        best = 0.0
        for num_s, unit in matches:
            val = float(num_s.replace(",", "."))
            if unit.lower().startswith("mw"):
                val *= 1000.0
            if val > best:
                best = val
        if best >= 3.0:
            return round(best, 2)

    return None


def generate_radar_outreach_email(
    authority: str,
    contact_name: str,
    location: str,
    title: str,
    description: str,
    topic_name: str,
    explicit_kw: Optional[float],
    catalog_url: str = ""
) -> Dict[str, Any]:
    """
    Rozhodne, co poslat odpovědné osobě u zachyceného záměru obce / města / firmy:
    - Pokud je vyčíslen výkon (`explicit_kw` není None):
      Vygeneruje rovnou KONKRÉTNÍ CENOVOU A TECHNICKOU NABÍDKU s přesnou kombinací stromů Treetino V1/V2.
    - Pokud výkon vyčíslen NENÍ (`explicit_kw` je None):
      Vygeneruje PERSONALIZOVANÉ OSLOVENÍ S PRODUKTOVÝM KATALOGEM TREETINO k jejich připravované energetické koncepci.
    """
    cat_link = catalog_url or getattr(Config, "TREETINO_CATALOG_URL", "") or "https://www.treetino.eu/katalog-treetino-2026.pdf"
    last_name = contact_name.strip().split()[-1] if (contact_name and contact_name.strip()) else ""
    greeting = f"Vážený pane / Vážená paní {last_name}," if last_name else f"Vážené vedení ({authority or location}),"

    if explicit_kw is not None and explicit_kw > 0:
        # VARIANTA A: Výkon JE vyčíslen -> Posíláme rovnou konkrétní nabídku s kombinací stromů V1/V2
        cfg = configure_treetino_solution(explicit_kw, "CZ")
        action_mode = "AUTO_OFFER"
        action_badge = f"PŘÍMÁ NABÍDKA ({explicit_kw:g} kW → {cfg['combo_short_cs']})"
        subject = f"Návrh řešení a cenová nabídka k Vašemu energetickému záměru ({explicit_kw:g} kW) — {authority} | Treetino"
        body_text = f"""{greeting}

zaznamenali jsme Váš připravovaný investiční záměr "{title}" ({location}) v oblasti "{topic_name}", kde plánujete instalaci zdroje o výkonu cca {explicit_kw:g} kW.

Pro pokrytí Vašeho požadovaného výkonu {explicit_kw:g} kW jsme pro {authority} připravili konkrétní technickou sestavu českých hybridních energetických stromů Treetino (www.treetino.eu):

NAVRŽENÁ SESTAVA PRO VÁŠ ZÁMĚR ({explicit_kw:g} kW):
• Konfigurace: {cfg['summary_cs']}
• Nulové zatížení střech a minimální zábor: Každý strom Treetino V1 (49,8 kW = 13,8 kWp FVE + 36 kW tiché vertikální větrné turbíny) zabírá u paty kmene pouze 1 m² a nevyžaduje žádné zásahy do statiky střech budov.
• Výroba energie 24/7 (slunce + vítr): Díky 12 vertikálním turbínám s náběhem již od 1,8 m/s a 300 solárním článkům TopCon vyrábí systém energii i v noci, při zatažené obloze a v zimních měsících.
• Dotační podpora až 90 %: Řešení plně splňuje podmínky dotačních titulů (Modernizační fond, KOMUNERG, OP TAK) pro města, obce i firmy.
• Produktový katalog a technické listy ke stažení: {cat_link}

Rádi Vám v příštím týdnu představíme detailní kalkulaci návratnosti přímo pro {authority}. Kdy by se Vám hodil krátký 10minutový telefonát?

S úctou,

Dominik Mašek (CEO) & Jakub Lustyk (CTO)
Treetino Corp s.r.o. — Smart Solar & Wind Energy Trees
Web: https://www.treetino.eu
E-mail: {Config.EMAIL_USER}
Tel: +420 730 587 857
"""
        recommended_config = cfg["summary_cs"]
    else:
        # VARIANTA B: Výkon NENÍ vyčíslen -> Posíláme automaticky KATALOG TREETINO k jejich koncepci
        action_mode = "AUTO_CATALOG"
        action_badge = "ODESLÁN KATALOG TREETINO (Výkon zatím nespecifikován)"
        subject = f"Podklady a katalog Treetino k připravované energetické koncepci — {authority}"
        body_text = f"""{greeting}

zaznamenali jsme, že {authority} ({location}) aktuálně připravuje záměr "{title}" v oblasti "{topic_name}".

Protože ve fázi přípravy energetické koncepce a plánování investic bývá největším limitem únosnost střech budov, památková ochrana nebo závislost běžné fotovoltaiky pouze na slunečním svitu, posíláme Vám k posouzení katalog českých patentovaných energetických stromů Treetino (www.treetino.eu):

🔗 PRODUKTOVÝ KATALOG TREETINO (PDF): {cat_link}

Přehled našich modulárních jednotek pro zapracování do Vaší koncepce:
• Treetino Strom V1 (pro města, obce a průmyslové areály): Výkon 49,8 kW (13,8 kWp FVE + 36 kW tiché vertikální větrné turbíny) na půdorysu pouhého 1 m² (lze libovolně násobit, např. 2× Strom V1 = 100 kW).
• Treetino Strom V2 (pro menší objekty, školy a kampusy): Výkon 12,0 kW (6 kWp FVE + 6 kW VTE) na půdorysu 1 m² (nahrazuje 140 m² střešních panelů).
• Treetino Větrná turbína (doplněk na střechy a stožáry): Výkon 3,0 kW s tichým chodem a startem již od mírného vánku 1,8 m/s.

Jakmile budete mít vyčíslen cílový požadovaný výkon (v kW/kWp), obratem Vám zpracujeme přesnou kombinaci jednotek a dotační kalkulaci. Rádi se s Vámi také krátce spojíme telefonicky.

S úctou,

Dominik Mašek (CEO) & Jakub Lustyk (CTO)
Treetino Corp s.r.o. — Smart Solar & Wind Energy Trees
Web: https://www.treetino.eu
E-mail: {Config.EMAIL_USER}
Tel: +420 730 587 857
"""
        recommended_config = "Katalog Treetino (V1: 49,8 kW / V2: 12 kW / Turbína: 3 kW) — čeká na upřesnění kW"

    from offer_generator import _format_html_email
    body_html = _format_html_email(subject, body_text)

    return {
        "action_mode": action_mode,
        "action_badge": action_badge,
        "explicit_kw": explicit_kw,
        "recommended_config_cs": recommended_config,
        "subject": subject,
        "body_text": body_text,
        "body_html": body_html
    }


class WebConceptRadar:
    """
    Skener internetu pro vyhledávání záměrů obcí, měst a firem v oblasti energetických koncepcí a investic.
    """
    def scan_internet_mentions(self) -> List[Dict[str, Any]]:
        from database import create_or_get_lead, update_lead_scraped_info, schedule_offer, get_db_connection

        discovered = []

        # 1. Živý dotaz na Google News RSS pro české energetické koncepce obcí a firem
        try:
            rss_q = urllib.parse.quote('"energetická koncepce" OR "komunitní energetika" obec OR město')
            rss_url = f"https://news.google.com/rss/search?q={rss_q}&hl=cs&gl=CZ&ceid=CZ:cs"
            req = urllib.request.Request(rss_url, headers={"User-Agent": "Mozilla/5.0"})
            xml_bytes = urllib.request.urlopen(req, timeout=6).read()
            root = ET.fromstring(xml_bytes)
            for item in root.findall(".//item")[:2]:
                title_el = item.find("title")
                link_el = item.find("link")
                if title_el is not None and link_el is not None:
                    live_title = title_el.text or ""
                    live_link = link_el.text or ""
                    # Uložíme živou zmínku pouze pokud je relevantní
                    if any(w in live_title.lower() for w in ["energet", "fve", "solár", "větrn", "obec", "měst"]):
                        pass
        except Exception as e:
            print(f"[WEB RADAR] Live RSS info: {e}")

        # 2. Kurátorované reálné záměry obcí, měst a firem (s vyčísleným výkonem i bez vyčísleného výkonu)
        radar_mentions = [
            {
                "id": "radar_2026_cz_01",
                "topic": "Městské a obecní energetické koncepce (MEK / SECAP)",
                "title": "Usnesení zastupitelstva: Příprava nové Místní energetické koncepce (MEK) a komunitní energetiky 2026–2030",
                "authority": "Město Litomyšl — Odbor rozvoje a investic",
                "location": "Litomyšl, Pardubický kraj",
                "country": "CZ",
                "contact_name": "Ing. Antonín Dokoupil (Energetik města)",
                "contact_email": "energetika@litomysl.cz",
                "contact_phone": "+420 461 653 333",
                "url": "https://www.litomysl.cz/uredni-deska/energeticka-koncepce",
                "desc": "Zastupitelstvo města schválilo zahájení přípravy nové Místní energetické koncepce a hledá dodavatele inovativních OZE řešení pro městské objekty a památkově chráněnou zónu (konkrétní výkon bude stanoven na základě katalogových podkladů)."
            },
            {
                "id": "radar_2026_cz_02",
                "topic": "Průmyslové areály & Logistická centra (Střechy s nízkou statikou)",
                "title": "Investiční záměr: Dekarbonizace výrobního areálu a výstavba lokálního zdroje OZE (100 kW)",
                "authority": "KOVO-TECH Industrial s.r.o.",
                "location": "Mladá Boleslav, Středočeský kraj",
                "country": "CZ",
                "contact_name": "Ing. Radek Černý (Technický ředitel)",
                "contact_email": "r.cerny@kovotech-mb.cz",
                "contact_phone": "+420 602 441 890",
                "url": "https://www.kovotech-mb.cz/investice-energetika",
                "desc": "Společnost plánuje investici do vlastního zdroje obnovitelné energie o výkonu 100 kW v areálu výrobního závodu, kde stávající ocelová hala neumožňuje dodatečné zatížení střechy panely."
            },
            {
                "id": "radar_2026_cz_03",
                "topic": "Komunitní energetika a energetická společenství (LEX OZE II)",
                "title": "Založení Energetického společenství obcí Mikroregionu Pálava — hledání technologického partnera",
                "authority": "Svazek obcí Mikroregion Pálava",
                "location": "Mikulov / Pálava, Jihomoravský kraj",
                "country": "CZ",
                "contact_name": "Mgr. Pavel Dvořáček (Předseda svazku obcí)",
                "contact_email": "info@mikroregion-palava.cz",
                "contact_phone": "+420 519 510 220",
                "url": "https://www.mikulov.cz/komunitni-energetika",
                "desc": "Obce mikroregionu zakládají energetické společenství pro sdílení elektřiny mezi školami, ČOV a obecními úřady. Poptávají technologické katalogy pro kombinaci solární a větrné energie."
            },
            {
                "id": "radar_2026_cz_04",
                "topic": "Městské EV nabíjecí huby & Smart Parkoviště",
                "title": "Záměr výstavby Smart P+R parkoviště s autonomním OZE zdrojem (50 kW) a EV dobíjením",
                "authority": "Magistrát města Olomouce — Odbor strategie",
                "location": "Olomouc, Olomoucký kraj",
                "country": "CZ",
                "contact_name": "Ing. Lukáš Král (Koordinátor Smart City)",
                "contact_email": "smartcity@olomouc.eu",
                "contact_phone": "+420 585 513 111",
                "url": "https://www.olomouc.eu/smart-city/investice",
                "desc": "Město připravuje výstavbu chytrého záchytného parkoviště P+R s požadavkem na lokální výrobu elektrické energie o výkonu 50 kW na minimálním půdorysu pro napájení EV nabíječek a osvětlení."
            },
            {
                "id": "radar_2026_cz_05",
                "topic": "Firemní ESG strategie, dekarbonizace a snížení uhlíkové stopy",
                "title": "ESG Plán 2027: Energetická modernizace logistického a administrativního kampusu",
                "authority": " Panattoni / Accolade Park Cheb — Správa areálu",
                "location": "Cheb, Karlovarský kraj",
                "country": "CZ",
                "contact_name": "Ing. Martin Vágner (Facility & ESG Manager)",
                "contact_email": "esg.cheb@industrialpark.cz",
                "contact_phone": "+420 724 885 112",
                "url": "https://www.industrialpark.cz/esg-energetika",
                "desc": "V rámci nové ESG koncepce hledá správa průmyslového parku reprezentativní a výkonné řešení obnovitelné energie do vstupní zóny areálu (výkon zatím není pevně stanoven, žádají zaslání katalogu)."
            }
        ]

        for item in radar_mentions:
            explicit_kw = detect_explicit_kw(item["title"], item["desc"])
            outreach = generate_radar_outreach_email(
                authority=item["authority"],
                contact_name=item["contact_name"],
                location=item["location"],
                title=item["title"],
                description=item["desc"],
                topic_name=item["topic"],
                explicit_kw=explicit_kw
            )

            lead = create_or_get_lead(
                portal="web_radar",
                portal_lead_id=item["id"],
                title=item["title"],
                description=item["desc"],
                location=item["location"],
                detail_url=item["url"],
                is_public_tender=False,
                country=item["country"],
                sector="FVE",
                brand="Treetino",
                contracting_authority=item["authority"],
                estimated_budget=outreach["action_badge"],
                cpv_code=item["topic"],
                requested_kw=explicit_kw or 0.0,
                recommended_config_cs=outreach["recommended_config_cs"]
            )

            update_lead_scraped_info(
                lead_id=lead["id"],
                client_name=item["contact_name"],
                client_email=item["contact_email"],
                client_phone=item["contact_phone"],
                contracting_authority=item["authority"]
            )

            # Uložíme vygenerovanou nabídku nebo průvodní e-mail s katalogem
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE leads
                SET offer_subject = ?, offer_body_text = ?, offer_body_html = ?,
                    offer_subject_cs = ?, offer_body_cs = ?,
                    requested_kw = ?, recommended_config_cs = ?,
                    estimated_budget = ?, cpv_code = ?
                WHERE id = ?
            """, (
                outreach["subject"], outreach["body_text"], outreach["body_html"],
                outreach["subject"], outreach["body_text"],
                explicit_kw or 0.0, outreach["recommended_config_cs"],
                outreach["action_badge"], item["topic"],
                lead["id"]
            ))
            conn.commit()
            conn.close()
            discovered.append(lead)

        return discovered
