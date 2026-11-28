"""
Vyhledávač a analyzátor veřejných zakázek v rámci EU a ČR (TED API, NEN, Věstník VZ)
VŠECHNY veřejné zakázky a výběrová řízení (jak na FVE - Fotovoltaiku, tak na VTE - Větrné elektrárny)
spadají pod značku TREETINO a napojují se na nabídkový systém Treetino.
(Pod Wattino spadají pouze běžné soukromé poptávky od lidí.)
"""
import re
import json
import urllib.parse
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import requests
from bs4 import BeautifulSoup
from database import create_or_get_lead, update_lead_scraped_info

# Oficiální CPV kódy Evropské unie pro energetiku (FVE + Větrné elektrárny)
CPV_SOLAR = ["09331200", "09332000", "45261215"]
CPV_WIND = ["45251160", "31121320"]

ISO3_TO_ISO2 = {
    "CZE": "CZ", "SVK": "SK", "DEU": "DE", "AUT": "AT", "POL": "PL",
    "FRA": "FR", "NLD": "NL", "BEL": "BE", "ITA": "IT", "ESP": "ES",
    "HUN": "HU", "ROU": "RO", "BGR": "BG", "HRV": "HR", "SVN": "SI",
    "SWE": "SE", "DNK": "DK", "FIN": "FI", "PRT": "PT", "GRC": "GR",
    "IRL": "IE", "LUX": "LU", "LTU": "LT", "LVA": "LV", "EST": "EE",
    "NOR": "NO", "CHE": "CH",
}

EU_COUNTRIES = list(ISO3_TO_ISO2.values())


def _extract_multilang(val: Any, preferred=("eng", "ces")) -> str:
    """Extrahuje text z vícejazyčného objektu TED API v3 (dict nebo list)."""
    if not val:
        return ""
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, list):
        return str(val[0]).strip() if val else ""
    if isinstance(val, dict):
        for lang in preferred:
            v = val.get(lang)
            if v:
                return (v[0] if isinstance(v, list) else str(v)).strip()
        for v in val.values():
            if v:
                return (v[0] if isinstance(v, list) else str(v)).strip()
    return ""


class TenderScanner:
    def __init__(self):
        self.ted_api_url = "https://api.ted.europa.eu/v3/notices/search"

    def scan_eu_tenders(self, limit: int = 15) -> List[Dict[str, Any]]:
        """
        Vyhledá nejnovější veřejné zakázky v rámci celé EU z oficiálního registru TED API v3.
        Všechna výběrová řízení (FVE i VTE) jsou přiřazena pod TREETINO.
        """
        discovered = []
        week_ago_str = (datetime.now() - timedelta(days=14)).strftime("%Y%m%d")
        cpv_all = " ".join(CPV_SOLAR + CPV_WIND)

        try:
            payload = {
                "query": f"classification-cpv IN ({cpv_all}) AND publication-date >= {week_ago_str}",
                "fields": [
                    "publication-number",
                    "notice-title",
                    "buyer-country",
                    "buyer-name",
                    "classification-cpv",
                    "deadline-receipt-tender-date-lot",
                    "publication-date",
                ],
                "limit": limit,
                "scope": "ACTIVE",
            }
            resp = requests.post(
                self.ted_api_url,
                json=payload,
                timeout=15,
                headers={"Accept": "application/json", "Content-Type": "application/json"},
            )
            if resp.status_code != 200:
                print(f"[TENDER SCANNER] TED API vrátilo HTTP {resp.status_code}: {resp.text[:200]}")
                return discovered

            data = resp.json()
            notices = data.get("notices", [])
            for n in notices:
                notice_id = n.get("publication-number")
                if not notice_id:
                    continue

                title_obj = n.get("notice-title")
                title = _extract_multilang(title_obj, preferred=("eng", "deu", "ces")) or "Veřejná zakázka na OZE"
                title_cs = _extract_multilang(title_obj, preferred=("ces", "slk", "eng")) or title

                raw_countries = n.get("buyer-country") or []
                raw_c = (raw_countries[0] if isinstance(raw_countries, list) and raw_countries else str(raw_countries or "EU")).upper()
                country = ISO3_TO_ISO2.get(raw_c, raw_c[:2] if len(raw_c) >= 2 else "EU")

                cpvs = n.get("classification-cpv") or []
                cpv_unique = sorted(set(str(c) for c in cpvs))
                cpv_str = ", ".join(cpv_unique)
                is_wind = any(w in cpv_unique for w in CPV_WIND) or "wind" in title.lower() or "větrn" in title.lower()
                sector = "VTE" if is_wind else "FVE"

                authority = _extract_multilang(n.get("buyer-name")) or "Veřejný zadavatel v EU"
                deadline_raw = n.get("deadline-receipt-tender-date-lot")
                deadline = (deadline_raw[0] if isinstance(deadline_raw, list) and deadline_raw else str(deadline_raw or ""))[:10]
                detail_url = f"https://ted.europa.eu/cs/notice/{notice_id}"

                lead = create_or_get_lead(
                    portal="ted_eu",
                    portal_lead_id=f"ted_{notice_id}",
                    title=title,
                    description=f"Veřejná zakázka TED ({notice_id}) v zemi {country}. Zadavatel: {authority}. Obor: {sector}. CPV: {cpv_str}.",
                    location=country,
                    detail_url=detail_url,
                    is_public_tender=True,
                    country=country,
                    sector=sector,
                    brand="Treetino",
                    contracting_authority=authority,
                    submission_deadline=deadline,
                    cpv_code=cpv_str,
                    title_cs=title_cs,
                )
                discovered.append(lead)
        except Exception as e:
            print(f"[TENDER SCANNER] Chyba při dotazu na TED API: {e}")

        return discovered
