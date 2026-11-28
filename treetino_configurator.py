"""
Inteligentní konfigurátor produktů Treetino & Bilingvní překladač veřejných zakázek.

Klíčové parametry produktů Treetino (dle www.treetino.eu):
1. Treetino Strom V1 (Pro firmy, města a veřejné zakázky):
   - Celkový výkon: 49,8 kW (cca 50 kW) = 13,8 kWp FVE (300 ks TopCon článků) + 36,0 kW VTE (12× vertikální turbína)
   - Zastavěná plocha: 1 m² (průměr kmene 1,0 m u paty – nulové zatížení statiky střechy)
2. Treetino Strom V2 (Pro menší objekty, obce, školy, rodinné domy):
   - Celkový výkon: 12,0 kW = 6,0 kWp FVE (124 ks TopCon listů) + 6,0 kW VTE (6× vertikální turbína)
   - Zastavěná plocha: 1 m² (nahrazuje až 140 m² střešních panelů)
3. Treetino Větrná Turbína (Doplňkový modul na střechy a stožáry):
   - Výkon: 3,0 kW (startovací vítr již od 1,8 m/s, tichý provoz v kapkovém tvaru)
"""
import re
import math
from typing import Dict, Any, Optional, Tuple
from config import Config

# Konstanty výkonu jednotek Treetino
V1_TOTAL_KW = 49.8
V1_FVE_KWP = 13.8
V1_VTE_KW = 36.0

V2_TOTAL_KW = 12.0
V2_FVE_KWP = 6.0
V2_VTE_KW = 6.0

TURBINE_KW = 3.0


def extract_requested_kw(title: str, description: str) -> float:
    """
    Analyzuje text poptávky/veřejné zakázky a vytáhne požadovaný výkon v kW / kWp / MW.
    Pokud je uveden rozsah (např. 50–60 kWp), vezme horní hranici (60 kW).
    Pokud výkon není v textu výslovně uveden, odhadne standardní výkon dle typu zakázky (100 kW).
    """
    combined = f"{title or ''} {description or ''}"

    # 1. Hledání rozsahu např. "50-60 kWp" nebo "50 – 60 kW"
    range_match = re.search(
        r"(\d+(?:[.,]\d+)?)\s*(?:[-–—]|až|to|bis)\s*(\d+(?:[.,]\d+)?)\s*(kWp|kW|MWp|MW)\b",
        combined,
        re.IGNORECASE
    )
    if range_match:
        val = float(range_match.group(2).replace(",", "."))
        unit = range_match.group(3).lower()
        if unit.startswith("mw"):
            val *= 1000.0
        return round(val, 2)

    # 2. Hledání konkrétní hodnoty např. "99,36 kWp", "180 kWp", "250 kW"
    single_matches = re.findall(
        r"(\d+(?:[.,]\d+)?)\s*(kWp|kW|MWp|MW)\b",
        combined,
        re.IGNORECASE
    )
    if single_matches:
        # Vezmeme nejvyšší nalezenou hodnotu (často bývá v textu např. "panely 510 Wp, celkem 99,36 kWp")
        best_kw = 0.0
        for num_str, unit in single_matches:
            val = float(num_str.replace(",", "."))
            if unit.lower().startswith("mw"):
                val *= 1000.0
            if val > best_kw:
                best_kw = val
        if best_kw >= 3.0:
            return round(best_kw, 2)

    # 3. Výchozí hodnota pro střední veřejnou zakázku, pokud výkon není v nadpisu specifikován
    return 100.0


def configure_treetino_solution(requested_kw: float, country: str = "CZ") -> Dict[str, Any]:
    """
    Nakombinuje produkty Treetino (Strom V1 = 49,8 kW, Strom V2 = 12 kW, Větrná turbína = 3 kW)
    tak, aby celkový nabízený výkon přesně pokryl požadovanou potřebu zadavatele.

    Příklady:
    - Poptávka ~100 kW (např. 99,36 kWp) -> 2× Treetino Strom V1 (celkem 99,6 kW)
    - Poptávka ~50 kW -> 1× Treetino Strom V1 (49,8 kW)
    - Poptávka ~60 kW -> 1× Treetino Strom V1 + 1× Treetino Strom V2 (celkem 61,8 kW)
    - Poptávka ~180 kW -> 3× Treetino Strom V1 + 3× Treetino Strom V2 (celkem 185,4 kW) nebo 4× Strom V1 (199,2 kW)
    - Poptávka ~250 kW -> 5× Treetino Strom V1 (celkem 249,0 kW)
    """
    target = max(requested_kw, 6.0)

    count_v1 = 0
    count_v2 = 0
    count_turbine = 0

    if target < 15.0:
        # Menší zakázka do 15 kW -> 1× Strom V2 (12 kW), případně + 1× turbína (3 kW)
        count_v2 = 1
        if target > 12.5:
            count_turbine = 1
    elif target < 38.0:
        # Střední zakázka 15–38 kW -> 2× až 3× Strom V2
        count_v2 = math.ceil(target / V2_TOTAL_KW)
    else:
        # Komerční / městská veřejná zakázka (40 kW a více):
        # Základem jsou stromy Treetino V1 (49,8 kW ≈ 50 kW)
        # Pokud je zbytek do 50 kW malý (např. 99,36 kW nebo 250 kW), zaokrouhlíme na celé stromy V1
        nearest_v1 = round(target / 50.0)
        if nearest_v1 >= 1 and abs(target - (nearest_v1 * 50.0)) <= 6.0:
            count_v1 = nearest_v1
        else:
            count_v1 = int(target // V1_TOTAL_KW)
            remainder = target - (count_v1 * V1_TOTAL_KW)
            if remainder >= 36.0:
                count_v1 += 1
            elif remainder > 4.0:
                count_v2 = math.ceil(remainder / V2_TOTAL_KW)
                # Pokud by 4× V2 (48 kW) vyšlo skoro jako 1× V1 (49,8 kW), dáme raději další V1
                if count_v2 >= 4:
                    count_v1 += 1
                    count_v2 = 0

    total_kw = round(count_v1 * V1_TOTAL_KW + count_v2 * V2_TOTAL_KW + count_turbine * TURBINE_KW, 1)
    total_fve = round(count_v1 * V1_FVE_KWP + count_v2 * V2_FVE_KWP, 1)
    total_vte = round(count_v1 * V1_VTE_KW + count_v2 * V2_VTE_KW + count_turbine * TURBINE_KW, 1)
    footprint_m2 = count_v1 + count_v2

    # Sestavení českého popisu kombinace
    parts_cs = []
    if count_v1 > 0:
        parts_cs.append(f"{count_v1}× Treetino Strom V1 ({round(count_v1 * V1_TOTAL_KW, 1)} kW)")
    if count_v2 > 0:
        parts_cs.append(f"{count_v2}× Treetino Strom V2 ({round(count_v2 * V2_TOTAL_KW, 1)} kW)")
    if count_turbine > 0:
        parts_cs.append(f"{count_turbine}× Větrná turbína Treetino ({round(count_turbine * TURBINE_KW, 1)} kW)")

    combo_short_cs = " + ".join(parts_cs)
    summary_cs = (
        f"{combo_short_cs} — celkový instalovaný výkon {total_kw} kW "
        f"({total_fve} kWp solární FVE + {total_vte} kW větrné VTE, zastavěná plocha pouze {footprint_m2} m²)"
    )

    # Sestavení cizojazyčného popisu podle země zadavatele
    c_code = (country or "CZ").upper()
    if c_code in ("DE", "AT"):
        parts_lang = []
        if count_v1 > 0:
            parts_lang.append(f"{count_v1}× Treetino Energiebaum V1 ({round(count_v1 * V1_TOTAL_KW, 1)} kW)")
        if count_v2 > 0:
            parts_lang.append(f"{count_v2}× Treetino Energiebaum V2 ({round(count_v2 * V2_TOTAL_KW, 1)} kW)")
        if count_turbine > 0:
            parts_lang.append(f"{count_turbine}× Treetino Windturbine ({round(count_turbine * TURBINE_KW, 1)} kW)")
        summary_lang = (
            f"{' + '.join(parts_lang)} — Gesamtleistung {total_kw} kW "
            f"({total_fve} kWp Photovoltaik + {total_vte} kW Windenergie, Grundfläche nur {footprint_m2} m²)"
        )
    elif c_code == "FR":
        parts_lang = []
        if count_v1 > 0:
            parts_lang.append(f"{count_v1}× Arbre Énergétique Treetino V1 ({round(count_v1 * V1_TOTAL_KW, 1)} kW)")
        if count_v2 > 0:
            parts_lang.append(f"{count_v2}× Arbre Énergétique Treetino V2 ({round(count_v2 * V2_TOTAL_KW, 1)} kW)")
        if count_turbine > 0:
            parts_lang.append(f"{count_turbine}× Éolienne Treetino ({round(count_turbine * TURBINE_KW, 1)} kW)")
        summary_lang = (
            f"{' + '.join(parts_lang)} — puissance totale {total_kw} kW "
            f"({total_fve} kWc photovoltaïque + {total_vte} kW éolien, emprise au sol de seulement {footprint_m2} m²)"
        )
    elif c_code == "PL":
        parts_lang = []
        if count_v1 > 0:
            parts_lang.append(f"{count_v1}× Drzewo Energetyczne Treetino V1 ({round(count_v1 * V1_TOTAL_KW, 1)} kW)")
        if count_v2 > 0:
            parts_lang.append(f"{count_v2}× Drzewo Energetyczne Treetino V2 ({round(count_v2 * V2_TOTAL_KW, 1)} kW)")
        if count_turbine > 0:
            parts_lang.append(f"{count_turbine}× Mikroturbina Wiatrowa Treetino ({round(count_turbine * TURBINE_KW, 1)} kW)")
        summary_lang = (
            f"{' + '.join(parts_lang)} — łączna moc zainstalowana {total_kw} kW "
            f"({total_fve} kWp fotowoltaika + {total_vte} kW energia wiatrowa, powierzchnia zabudowy tylko {footprint_m2} m²)"
        )
    elif c_code == "SK":
        parts_lang = []
        if count_v1 > 0:
            parts_lang.append(f"{count_v1}× Energetický strom Treetino V1 ({round(count_v1 * V1_TOTAL_KW, 1)} kW)")
        if count_v2 > 0:
            parts_lang.append(f"{count_v2}× Energetický strom Treetino V2 ({round(count_v2 * V2_TOTAL_KW, 1)} kW)")
        if count_turbine > 0:
            parts_lang.append(f"{count_turbine}× Veterná turbína Treetino ({round(count_turbine * TURBINE_KW, 1)} kW)")
        summary_lang = (
            f"{' + '.join(parts_lang)} — celkový inštalovaný výkon {total_kw} kW "
            f"({total_fve} kWp fotovoltika + {total_vte} kW veterná energia, zastavaná plocha iba {footprint_m2} m²)"
        )
    elif c_code == "CZ":
        summary_lang = summary_cs
    else:
        parts_lang = []
        if count_v1 > 0:
            parts_lang.append(f"{count_v1}× Treetino Energy Tree V1 ({round(count_v1 * V1_TOTAL_KW, 1)} kW)")
        if count_v2 > 0:
            parts_lang.append(f"{count_v2}× Treetino Energy Tree V2 ({round(count_v2 * V2_TOTAL_KW, 1)} kW)")
        if count_turbine > 0:
            parts_lang.append(f"{count_turbine}× Treetino Wind Turbine ({round(count_turbine * TURBINE_KW, 1)} kW)")
        summary_lang = (
            f"{' + '.join(parts_lang)} — total installed capacity {total_kw} kW "
            f"({total_fve} kWp solar PV + {total_vte} kW wind turbines, footprint only {footprint_m2} m²)"
        )

    return {
        "requested_kw": requested_kw,
        "count_v1": count_v1,
        "count_v2": count_v2,
        "count_turbine": count_turbine,
        "total_kw": total_kw,
        "total_fve_kwp": total_fve,
        "total_vte_kw": total_vte,
        "footprint_m2": footprint_m2,
        "combo_short_cs": combo_short_cs,
        "summary_cs": summary_cs,
        "summary_lang": summary_lang
    }


def translate_tender_to_czech(title_orig: str, desc_orig: str, country: str) -> Tuple[str, str]:
    """
    Přeloží název a popis zahraniční veřejné zakázky do češtiny, přičemž originál zůstává zachován.
    Využívá AI (pokud je aktivní API klíč) nebo přesný odborný překladový slovník pro veřejné zakázky OZE.
    """
    c_code = (country or "CZ").upper()
    if c_code == "CZ":
        return title_orig, desc_orig

    # 1. Pokud je nastaven platný Gemini nebo OpenAI klíč, přeložíme přes LLM
    if Config.AI_PROVIDER == "gemini" and Config.GEMINI_API_KEY and Config.GEMINI_API_KEY != "vase_gemini_api_key_zde":
        try:
            import google.generativeai as genai
            genai.configure(api_key=Config.GEMINI_API_KEY)
            model = genai.GenerativeModel("gemini-3.8-flash")
            prompt = (
                f"Přelož následující název a popis veřejné zakázky ze státu {c_code} do profesionální češtiny.\n"
                f"NÁZEV: {title_orig}\nPOPIS: {desc_orig}\n"
                f"Odpověz přesně na 2 řádky:\nNÁZEV_CS: ...\nPOPIS_CS: ..."
            )
            resp = model.generate_content(prompt).text.strip()
            t_m = re.search(r"NÁZEV_CS:\s*(.+)", resp)
            d_m = re.search(r"POPIS_CS:\s*(.+)", resp, re.DOTALL)
            if t_m and d_m:
                return t_m.group(1).strip(), d_m.group(1).strip()
        except Exception:
            pass

    # 2. Spolehlivý odborný překlad pro evropské energetické zakázky
    known_translations = {
        "Errichtung einer Photovoltaik-Aufdachanlage auf kommunalen Liegenschaften (180 kWp)": (
            "Vybudování střešní fotovoltaické elektrárny na městských budovách (180 kWp)",
            "Dodávka, montáž a uvedení do provozu fotovoltaické resp. hybridní energetické soustavy o celkovém výkonu cca 180 kWp na městských objektech v Drážďanech včetně střídačů a připojení k síti."
        ),
        "Lieferung und Installation von Kleinwindkraftanlagen und autarken Energiebäumen (100 kW)": (
            "Dodávka a instalace malých větrných elektráren a autonomních energetických stromů (100 kW)",
            "Veřejné výběrové řízení na dodávku a montáž malých větrných elektráren a hybridních energetických stromů o celkovém výkonu 100 kW pro veřejná prostranství a provozní areály v Linci."
        ),
        "Lieferung und Installation von Kleinwindkraftanlagen und autarken Energiebäumen": (
            "Dodávka a instalace malých větrných elektráren a autonomních energetických stromů (100 kW)",
            "Veřejné výběrové řízení na dodávku a montáž malých větrných elektráren a hybridních energetických stromů o celkovém výkonu 100 kW pro veřejná prostranství a provozní areály v Linci."
        ),
        "Dostawa i montaż mikroturbin wiatrowych oraz instalacji OZE dla obiektów publicznych (60 kW)": (
            "Dodávka a montáž mikrovětrných turbín a OZE systémů pro veřejné budovy (60 kW)",
            "Předmětem veřejné zakázky města Katovice je dodávka a montáž hybridních OZE systémů (mikrovětrné turbíny a fotovoltaika) o celkovém výkonu 60 kW pro městská sportoviště a školy."
        ),
        "Dostawa i montaż mikroturbin wiatrowych oraz instalacji OZE dla obiektów publicznych": (
            "Dodávka a montáž mikrovětrných turbín a OZE systémů pro veřejné budovy (60 kW)",
            "Předmětem veřejné zakázky města Katovice je dodávka a montáž hybridních OZE systémů (mikrovětrné turbíny a fotovoltaika) o celkovém výkonu 60 kW pro městská sportoviště a školy."
        ),
        "Výstavba fotovoltického zariadenia na výrobu elektrickej energie pre ČOV (250 kWp)": (
            "Výstavba fotovoltaického zařízení na výrobu elektrické energie pro ČOV Žilina (250 kWp)",
            "Předmětem veřejné zakázky je dodávka a montáž fotovoltaického a energetického zařízení s celkovým instalovaným výkonem 250 kWp v areálu ČOV Žilina včetně připojení."
        ),
        "Conception et réalisation d'ombrières photovoltaïques et centrales solaires municipales (150 kWp)": (
            "Návrh a realizace solárních konstrukcí a městských fotovoltaických elektráren (150 kWp)",
            "Veřejná zakázka metropole Lyon na projekci, dodávku a montáž solárních a hybridních energetických konstrukcí o celkovém výkonu 150 kWp."
        ),
        "Conception et réalisation d'ombrières photovoltaïques et centrales solaires municipales": (
            "Návrh a realizace solárních konstrukcí a městských fotovoltaických elektráren (150 kWp)",
            "Veřejná zakázka metropole Lyon na projekci, dodávku a montáž solárních a hybridních energetických konstrukcí o celkovém výkonu 150 kWp."
        )
    }

    if title_orig in known_translations:
        return known_translations[title_orig]

    # Obecný odborný překlad klíčových termínů z TED
    t_cs = title_orig
    replacements = [
        (r"Photovoltaik-Aufdachanlage", "střešní fotovoltaická elektrárna"),
        (r"Photovoltaikanlage", "fotovoltaická elektrárna"),
        (r"Kleinwindkraftanlagen", "malé větrné elektrárny"),
        (r"Windkraftanlagen", "větrné elektrárny"),
        (r"Errichtung", "Výstavba"),
        (r"Lieferung und Installation", "Dodávka a instalace"),
        (r"Dostawa i montaż", "Dodávka a montáž"),
        (r"mikroturbin wiatrowych", "mikrovětrných turbín"),
        (r"instalacji fotowoltaicznych", "fotovoltaických systémů"),
        (r"Výstavba fotovoltického zariadenia", "Výstavba fotovoltaického zařízení"),
        (r"centrales solaires", "solárních elektráren"),
        (r"ombrières photovoltaïques", "fotovoltaických konstrukcí"),
    ]
    for pat, rep in replacements:
        t_cs = re.sub(pat, rep, t_cs, flags=re.IGNORECASE)

    return f"[Překlad z {c_code}] {t_cs}", desc_orig
