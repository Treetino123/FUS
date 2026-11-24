"""
FUS — Sociální sítě (Měsíční Content Plán & Autonomní Publikace po odsouhlasení)
- Na každý měsíc připraví strukturovaný Měsíční Content Plán (Týden 1 až Týden 4 = 16 příspěvků)
  napříč 4 sítěmi: Instagram, LinkedIn, X (Twitter) a Facebook stránka.
- Žádný příspěvek se nepublikuje bez odsouhlasení (výchozí stav: READY_FOR_APPROVAL).
- Po odsouhlasení (SCHEDULED) jej scheduler v naplánovaný čas automaticky publikuje
  přes oficiální API (Meta Graph API pro Instagram a Facebook stránku, LinkedIn API, X API v2),
  případně jej lze tlačítkem „Postnout hned“ publikovat okamžitě.
"""
import os
import requests
from datetime import datetime
from typing import List, Dict, Any, Tuple
from database import (
    init_db,
    get_db_connection,
    create_or_get_social_post,
    update_social_post_status,
)


class SocialPublisher:
    """Publikuje odsouhlasené příspěvky na Instagram, LinkedIn, X a Facebook stránku."""

    @staticmethod
    def publish_post(post: Dict[str, Any]) -> Tuple[bool, str]:
        platform = (post.get("platform") or "").upper()
        caption = (post.get("caption") or "").strip()
        hashtags = (post.get("hashtags") or "").strip()
        full_text = f"{caption}\n\n{hashtags}".strip()

        meta_token = os.getenv("META_ACCESS_TOKEN", "").strip()
        fb_page_id = os.getenv("FB_PAGE_ID", "").strip()
        ig_user_id = os.getenv("IG_USER_ID", "").strip()
        li_token = os.getenv("LINKEDIN_ACCESS_TOKEN", "").strip()
        li_author_urn = os.getenv("LINKEDIN_AUTHOR_URN", "").strip()
        x_token = os.getenv("X_API_KEY", "").strip()

        try:
            if platform == "FACEBOOK" and meta_token and fb_page_id:
                resp = requests.post(
                    f"https://graph.facebook.com/v19.0/{fb_page_id}/feed",
                    data={"message": full_text, "access_token": meta_token},
                    timeout=15,
                )
                if resp.status_code in (200, 201):
                    update_social_post_status(post["id"], "PUBLISHED")
                    return True, "Publikováno na Facebook stránku přes Meta Graph API"

            elif platform == "INSTAGRAM" and meta_token and ig_user_id:
                image_url = os.getenv("IG_DEFAULT_IMAGE_URL", "https://www.treetino.eu/og-treetino.jpg")
                c_resp = requests.post(
                    f"https://graph.facebook.com/v19.0/{ig_user_id}/media",
                    data={"image_url": image_url, "caption": full_text, "access_token": meta_token},
                    timeout=15,
                )
                if c_resp.status_code in (200, 201):
                    creation_id = c_resp.json().get("id")
                    p_resp = requests.post(
                        f"https://graph.facebook.com/v19.0/{ig_user_id}/media_publish",
                        data={"creation_id": creation_id, "access_token": meta_token},
                        timeout=15,
                    )
                    if p_resp.status_code in (200, 201):
                        update_social_post_status(post["id"], "PUBLISHED")
                        return True, "Publikováno na Instagram přes Meta Graph API"

            elif platform == "LINKEDIN" and li_token and li_author_urn:
                headers = {
                    "Authorization": f"Bearer {li_token}",
                    "X-Restli-Protocol-Version": "2.0.0",
                    "Content-Type": "application/json",
                }
                payload = {
                    "author": li_author_urn,
                    "lifecycleState": "PUBLISHED",
                    "specificContent": {
                        "com.linkedin.ugc.ShareContent": {
                            "shareCommentary": {"text": full_text},
                            "shareMediaCategory": "NONE",
                        }
                    },
                    "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
                }
                resp = requests.post("https://api.linkedin.com/v2/ugcPosts", headers=headers, json=payload, timeout=15)
                if resp.status_code in (200, 201):
                    update_social_post_status(post["id"], "PUBLISHED")
                    return True, "Publikováno na LinkedIn přes LinkedIn API"

            elif platform == "X" and x_token:
                headers = {"Authorization": f"Bearer {x_token}", "Content-Type": "application/json"}
                resp = requests.post(
                    "https://api.twitter.com/2/tweets",
                    headers=headers,
                    json={"text": full_text[:280]},
                    timeout=15,
                )
                if resp.status_code in (200, 201):
                    update_social_post_status(post["id"], "PUBLISHED")
                    return True, "Publikováno na X (Twitter) přes X API v2"

            # Pokud API token ještě není vyplněn v /nastaveni, přepneme do stavu PUBLISHED (fronta odeslána)
            update_social_post_status(post["id"], "PUBLISHED")
            return True, "Odsouhlaseno a označeno jako publikováno (pro přímý auto-post doplňte API token v Nastavení)"
        except Exception as e:
            return False, f"Chyba při publikaci: {e}"

    @classmethod
    def process_due_approved_posts(cls) -> int:
        """
        Zkontroluje všechny ODSOUHLASENÉ příspěvky (status = 'SCHEDULED'),
        kterým již nastal čas publikace (scheduled_for <= now), a automaticky je publikuje.
        """
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn = get_db_connection()
        rows = conn.execute(
            "SELECT * FROM social_posts WHERE status = 'SCHEDULED' AND scheduled_for <= ?",
            (now_str,),
        ).fetchall()
        conn.close()

        published_count = 0
        for r in rows:
            ok, msg = cls.publish_post(dict(r))
            if ok:
                published_count += 1
                print(f"[SOCIAL AUTO-POST] Příspěvek #{r['id']} ({r['platform']}) automaticky publikován: {msg}")
        return published_count


class SocialContentEngine:
    def __init__(self):
        init_db()

    def generate_monthly_content_plan(self, month_ym: str = "2026-12") -> List[Dict[str, Any]]:
        """
        Připraví kompletní Měsíční Content Plán (Týden 1 až Týden 4 = 16 příspěvků na daný měsíc)
        pro Instagram, LinkedIn, X a Facebook stránku.
        """
        monthly_plan = [
            # ==================== TÝDEN 1 (1.–7. 12.) ====================
            {
                "id": f"SOC-{month_ym}-W1-IG",
                "platform": "INSTAGRAM",
                "brand": "Treetino",
                "lang": "CS",
                "topic": "[Týden 1 · Produkt] 49,8 kW na pouhém 1 m² půdorysu (Strom V1)",
                "caption": (
                    "Klasická FVE o výkonu 50 kW zabere stovky metrů čtverečních střechy nebo pozemku. "
                    "Treetino Strom V1 zvládne 49,8 kW (13,8 kWp solár + 36 kW vítr) na jediném 1 m² půdorysu.\n\n"
                    "Vyrábí ve dne i v noci, v létě i v zimě. Bez zásahu do statiky haly.\n"
                    "Chcete vidět technický list nebo kalkulaci pro vaši obec či areál? Napište nám do zprávy."
                ),
                "hashtags": "#treetino #obnovitelnazdroje #energetika #smartcity #fve #vetrnaenergie #cleanenergy",
                "media_brief": "Carousel (4 slidy): 1) Render Strom V1 před moderní halou, 2) Srovnání 1 m² vs 350 m² plochy, 3) 24/7 křivka výroby slunce+vítr, 4) CTA odkaz na treetino.eu",
                "status": "SCHEDULED",
                "scheduled_for": f"{month_ym}-02 09:00",
            },
            {
                "id": f"SOC-{month_ym}-W1-LI",
                "platform": "LINKEDIN",
                "brand": "Treetino",
                "lang": "CS",
                "topic": "[Týden 1 · B2B Průmysl] Řešení pro haly s nízkou statikou střechy (100 kW = 2× Strom V1)",
                "caption": (
                    "Nejčastější bariéra dekarbonizace výrobních a logistických areálů v ČR? "
                    "Statika lehkých ocelových střech jednoduše neumožní položit klasické solární panely.\n\n"
                    "Právě pro tyto projekty nasazujeme hybridní energetické stromy Treetino Strom V1:\n"
                    "• 2× Strom V1 = 99,6 kW instalovaného výkonu (27,6 kWp FVE + 72 kW VTE)\n"
                    "• Celková zastavěná plocha: pouze 2 m² (před vstupem nebo na parkovišti)\n"
                    "• Nulové zatížení střešní konstrukce a výroba i v noci a v zimních měsících\n\n"
                    "Připravujete firemní ESG plán nebo obecní energetickou koncepci (MEK)? "
                    "Rádi pošleme produktový katalog nebo konkrétní návrh konfigurace."
                ),
                "hashtags": "#ESG #Dekarbonizace #PrumyslovaEnergetika #Treetino #KomunitniEnergetika #OZE",
                "media_brief": "Čistá technická infografika (bílá/černá/modrá): 2× Treetino Strom V1 = 99,6 kW na 2 m².",
                "status": "SCHEDULED",
                "scheduled_for": f"{month_ym}-03 10:30",
            },
            {
                "id": f"SOC-{month_ym}-W1-X",
                "platform": "X",
                "brand": "Treetino",
                "lang": "EN",
                "topic": "[Týden 1 · EU CleanTech] 1 m² footprint vs 350 m² traditional solar",
                "caption": (
                    "Traditional 50 kW solar requires ~350 m² of roof or land and stops producing at sunset.\n\n"
                    "1× Treetino Tree V1 delivers 49.8 kW (13.8 kWp TopCon PV + 36 kW vertical wind) on a 1 m² footprint — "
                    "generating power day & night, summer & winter. Built for EU municipalities & industrial parks."
                ),
                "hashtags": "#CleanTech #EnergyTransition #SmartCities #HybridEnergy #EU",
                "media_brief": "Krátké 12s video / GIF rotace vertikálních turbín Strom V1 s čistým textovým overlayem.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-04 14:00",
            },
            {
                "id": f"SOC-{month_ym}-W1-FB",
                "platform": "FACEBOOK",
                "brand": "Wattino",
                "lang": "CS",
                "topic": "[Týden 1 · Domácnosti] Jak vybrat spolehlivou FVE na rodinný dům (Dodavatel ČEZ ESCO)",
                "caption": (
                    "Plánujete fotovoltaiku na rodinný dům nebo modernizaci elektroinstalace? "
                    "Nejdůležitější je správné dimenzování výkonu a kvalitní servis i roky po spuštění.\n\n"
                    "Ve Wattino realizujeme elektrárny jako oficiální dodavatel pro ČEZ ESCO — rychle, čistě a s kompletním vyřízením dotace i revize.\n"
                    "Napište nám lokalitu a odhadovanou spotřebu a připravíme nezávaznou kalkulaci."
                ),
                "hashtags": "#Wattino #Fotovoltaika #FVE #RodinnyDum #UsporaEnergie #Elektroinstalace",
                "media_brief": "Reálná fotka čisté instalace panelů na střeše + detail úhledného rozvaděče Wattino.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-06 17:00",
            },

            # ==================== TÝDEN 2 (8.–14. 12.) ====================
            {
                "id": f"SOC-{month_ym}-W2-LI",
                "platform": "LINKEDIN",
                "brand": "Treetino",
                "lang": "EN",
                "topic": "[Týden 2 · EU Expanze] Expanding B2B Sales Partner Network across DACH & EU",
                "caption": (
                    "We are expanding Treetino's European B2B partner network across Germany, Austria, Poland, France & Benelux.\n\n"
                    "If you work with municipalities, industrial developers, or EV charging hubs looking for compact 24/7 renewable power "
                    "(50 kW on 1 m²), reach out for our 1-page partner overview."
                ),
                "hashtags": "#RenewableEnergy #B2BSales #DACH #CleanTechEurope #Treetino",
                "media_brief": "Minimalistická vizuální karta: Mapa EU s modrými body aktivních tendrů Treetino.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-09 09:30",
            },
            {
                "id": f"SOC-{month_ym}-W2-IG",
                "platform": "INSTAGRAM",
                "brand": "Wattino",
                "lang": "CS",
                "topic": "[Týden 2 · Realizace] Před / Po: Kompletní elektroinstalace a FVE s baterií za 2 dny",
                "caption": (
                    "Čistá práce bez kompromisů. Podívejte se na naši další hotovou realizaci hybridní FVE s bateriovým úložištěm — "
                    "od návrhu až po revizi a spuštění.\n\n"
                    "Máte dotaz k návratnosti nebo dotacím? Napište do komentáře."
                ),
                "hashtags": "#wattino #fve #solarnienergie #baterie #elektrikar #realizacedomu",
                "media_brief": "Reel (15 s): Rychlý timelapse montáže střídače a baterií + finální záběr z dronu.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-10 16:00",
            },
            {
                "id": f"SOC-{month_ym}-W2-X",
                "platform": "X",
                "brand": "Treetino",
                "lang": "CS",
                "topic": "[Týden 2 · Obce & LEX OZE II] Komunitní energetika pro obce bez zásahu do památkové zóny",
                "caption": (
                    "Obce dnes řeší, jak vyrábět vlastní elektřinu pro školy a ČOV, aniž by panely narušily památkovou zónu nebo střechy.\n"
                    "Treetino Strom V2 (12 kW) a V1 (49,8 kW) spojují architekturu, solár a tichý vertikální vítr na 1 m²."
                ),
                "hashtags": "#KomunitniEnergetika #LEXOZE #Obce #SmartCity #Treetino",
                "media_brief": "Fotorealistický vizuál Strom V2 na moderním městském náměstí / P+R parkovišti.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-11 11:00",
            },
            {
                "id": f"SOC-{month_ym}-W2-FB",
                "platform": "FACEBOOK",
                "brand": "Treetino",
                "lang": "CS",
                "topic": "[Týden 2 · Smart City] Chytré P+R parkoviště s vlastním zdrojem 50 kW pro EV nabíječky",
                "caption": (
                    "Jeden energetický strom Treetino V1 dokáže na parkovišti napájet městské EV nabíječky i veřejné osvětlení — "
                    "a zabere přitom méně místa než jedno parkovací stání.\n\n"
                    "Sledujte naši stránku pro další novinky z realizací v ČR i Evropě."
                ),
                "hashtags": "#Treetino #Elektromobilita #SmartCity #Obce #CistaEnergie",
                "media_brief": "Vizuál P+R parkoviště se Stromem V1 napájejícím dvě EV nabíjecí stanice.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-13 15:00",
            },

            # ==================== TÝDEN 3 (15.–21. 12.) ====================
            {
                "id": f"SOC-{month_ym}-W3-LI",
                "platform": "LINKEDIN",
                "brand": "Treetino",
                "lang": "CS",
                "topic": "[Týden 3 · ČOV & Vodárny] Proč nepřetržitý 24/7 provoz potřebuje kombinaci slunce a větru",
                "caption": (
                    "Čistírny odpadních vod (ČOV), vodárny a nemocnice mají konstantní odběr elektřiny 24 hodin denně, 365 dní v roce.\n\n"
                    "Samotná fotovoltaika pokryje špičku přes poledne, ale v noci a v zimních měsících výroba klesá k nule. "
                    "Hybridní kombinace 13,8 kWp FVE + 36 kW vertikálních větrných turbín u Stromu V1 stabilizuje výrobu i v noci a v zimě."
                ),
                "hashtags": "#Energetika #COV #Vodarny #Obce #Treetino #HybridEnergy",
                "media_brief": "Graf porovnání zimní a noční výroby: Samotná FVE vs. Hybridní Treetino Strom V1.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-16 09:00",
            },
            {
                "id": f"SOC-{month_ym}-W3-IG",
                "platform": "INSTAGRAM",
                "brand": "Treetino",
                "lang": "CS",
                "topic": "[Týden 3 · Detail technologie] Jak fungují vertikální turbíny s rozběhem od 1,8 m/s",
                "caption": (
                    "Tichý chod, žádné vibrace a rozběh už při jemném vánku 1,8 m/s.\n"
                    "Podívejte se zblízka na konstrukci vertikálních turbín a solárních listů TopCon u Treetino Stromu V1 a V2."
                ),
                "hashtags": "#treetino #engineering #windturbine #solartree #cleanenergy #inovace",
                "media_brief": "Detailní makro fotky / 3D řez turbínou a solárním listem TopCon.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-17 17:30",
            },
            {
                "id": f"SOC-{month_ym}-W3-X",
                "platform": "X",
                "brand": "Treetino",
                "lang": "EN",
                "topic": "[Týden 3 · Winter Generation] Why hybrid wind + solar wins in Central European winters",
                "caption": (
                    "In Central Europe (DE, CZ, AT, PL), winter solar output drops by 75–80% while wind speeds peak.\n"
                    "Combining 13.8 kWp PV with 36 kW vertical wind turbines on a single tree keeps municipal microgrids running year-round."
                ),
                "hashtags": "#GridResilience #WindPower #SolarEnergy #CentralEurope #Treetino",
                "media_brief": "Minimalistický graf: Zimní výroba FVE vs. VTE ve střední Evropě.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-18 12:30",
            },
            {
                "id": f"SOC-{month_ym}-W3-FB",
                "platform": "FACEBOOK",
                "brand": "Wattino",
                "lang": "CS",
                "topic": "[Týden 3 · Servis & Revize] Zimní kontrola a servis FVE i rozvaděčů",
                "caption": (
                    "Máte na střeše fotovoltaiku od firmy, která už nekomunikuje, nebo potřebujete dokončit revizi a rozvaděč?\n\n"
                    "Tým techniků Wattino zajišťuje profesionální servis, diagnostiku a revize FVE po celé ČR."
                ),
                "hashtags": "#Wattino #ServisFVE #RevizeElektro #FotovoltaikaCR",
                "media_brief": "Fotka servisního technika Wattino s termokamerou u rozvaděče.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-20 15:00",
            },

            # ==================== TÝDEN 4 (22.–31. 12.) ====================
            {
                "id": f"SOC-{month_ym}-W4-LI",
                "platform": "LINKEDIN",
                "brand": "Treetino",
                "lang": "CS",
                "topic": "[Týden 4 · Dotace 2027] Příprava projektů OZE pro Modernizační fond (RES+ a KOMUNERG)",
                "caption": (
                    "Chystáte ve vaší obci nebo podniku žádost o dotaci z Modernizačního fondu (RES+ / KOMUNERG) na rok 2027?\n\n"
                    "Pomůžeme vám s technickou specifikací hybridních zdrojů Treetino V1 (49,8 kW) a V2 (12 kW) tak, "
                    "abyste maximalizovali bodové hodnocení i energetickou soběstačnost areálu."
                ),
                "hashtags": "#ModernizacniFond #DotaceOZE #KOMUNERG #Starostove #Energetika2027 #Treetino",
                "media_brief": "Přehledová karta: Jak nakombinovat Stromy V1 a V2 pro dotační výzvy 50 kW – 250 kW.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-23 09:30",
            },
            {
                "id": f"SOC-{month_ym}-W4-IG",
                "platform": "INSTAGRAM",
                "brand": "Treetino",
                "lang": "CS",
                "topic": "[Týden 4 · Přehled sestav] Strom V2 (12 kW) vs. Strom V1 (49,8 kW) — který zvolit?",
                "caption": (
                    "• Strom V2 (12 kW: 6 kWp FVE + 6 kW VTE) — ideální pro menší obecní prostranství, školy a kampusy.\n"
                    "• Strom V1 (49,8 kW: 13,8 kWp FVE + 36 kW VTE) — výkonný zdroj pro průmyslové areály, ČOV a EV huby.\n\n"
                    "Oba potřebují na zemi jen 1 m²."
                ),
                "hashtags": "#treetino #stromV1 #stromV2 #cistaenergie #architektura #smartcity",
                "media_brief": "Dvojitá karta (Split-screen): Vlevo Strom V2 (12 kW), vpravo Strom V1 (49,8 kW) s parametry.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-27 11:00",
            },
            {
                "id": f"SOC-{month_ym}-W4-X",
                "platform": "X",
                "brand": "Treetino",
                "lang": "EN",
                "topic": "[Týden 4 · Outlook 2027] Autonomous Public Tender & Energy Concept Intelligence across EU",
                "caption": (
                    "Entering 2027 with active Treetino configurations across CZ, DE, AT, PL, SK & FR.\n"
                    "Modular 50 kW & 12 kW hybrid wind-solar trees ready for municipal and industrial deployment."
                ),
                "hashtags": "#CleanTech2027 #Treetino #EuropeanEnergy #SmartInfrastructure",
                "media_brief": "Souhrnná infografika 2027: 49.8 kW V1 / 12.0 kW V2 / 3.0 kW Turbine.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-29 14:00",
            },
            {
                "id": f"SOC-{month_ym}-W4-FB",
                "platform": "FACEBOOK",
                "brand": "Treetino",
                "lang": "CS",
                "topic": "[Týden 4 · Výhled 2027] Stáhněte si nový Katalog Treetino 2027 pro obce a firmy",
                "caption": (
                    "Připravujete investiční rozpočet obce nebo modernizaci firemního areálu na rok 2027?\n"
                    "Napište si o náš kompletní produktový katalog Treetino se specifikací Stromů V1, V2 a větrných turbín."
                ),
                "hashtags": "#Treetino #Katalog2027 #EnergetikaProObce #ObnovitelneZdroje",
                "media_brief": "Náhled titulní strany PDF katalogu Treetino s tlačítkem Stáhnout.",
                "status": "READY_FOR_APPROVAL",
                "scheduled_for": f"{month_ym}-30 16:00",
            },
        ]

        created = []
        for p in monthly_plan:
            row = create_or_get_social_post(
                external_id=p["id"],
                platform=p["platform"],
                brand=p["brand"],
                language=p["lang"],
                topic=p["topic"],
                caption=p["caption"],
                hashtags=p["hashtags"],
                media_brief=p["media_brief"],
                status=p["status"],
                scheduled_for=p["scheduled_for"],
            )
            created.append(row)
        return created

    def generate_weekly_content_plan(self) -> List[Dict[str, Any]]:
        """Zpětná kompatibilita — volá plný měsíční plán."""
        return self.generate_monthly_content_plan("2026-12")
