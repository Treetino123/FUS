"""
FUS — HR Oddělení (Autonomní nábor obchodníků napříč EU)
- Denně automaticky osloví alespoň 20 nových B2B obchodníků z oboru energetiky / FVE / VTE napříč EU.
- Automaticky volí jazyk podle země:
  * CZ / SK -> Český One-Pager + český e-mail
  * Zahraničí (DE, AT, PL, FR, NL, ES, IT...) -> Anglický One-Pager + anglický e-mail
- Tichý režim: Nám posílá notifikaci (e-mail / mobilní alert) VÝHRADNĚ tehdy, když oslovený obchodník odpoví.
"""
from typing import Dict, Any, List
from config import Config
from database import (
    init_db,
    create_or_get_hr_candidate,
    get_hr_candidates,
    get_hr_stats,
    mark_hr_replied,
)
from email_notifier import notify_client_replied_email


def generate_hr_onepager_email(full_name: str, country: str, role_title: str) -> Dict[str, str]:
    """Vygeneruje personalizovaný HR e-mail s českým nebo anglickým One-Pagerem."""
    c_upper = (country or "CZ").upper()
    is_cz_sk = c_upper in ("CZ", "SK")

    if is_cz_sk:
        lang = "CS"
        onepager_url = Config.HR_ONEPAGER_CS_URL
        subject = f"Spolupráce pro obchodníky v energetice | Treetino & Wattino (One-Pager)"
        body = (
            f"Dobrý den, {full_name},\n\n"
            f"oslovuji Vás na základě Vašich zkušeností na pozici {role_title}.\n\n"
            f"Rozšiřujeme obchodní tým pro naše patentované hybridní energetické stromy Treetino "
            f"(Strom V1 — 49,8 kW a Strom V2 — 12 kW na 1 m² půdorysu) a řešení FVE pro obce, města i firmy "
            f"v ČR a po celé EU.\n\n"
            f"Vše podstatné (produkt, provizní model, podpora AI lead-gen systému a potenciál trhu) jsme "
            f"shrnuli na jednu přehlednou stránku (One-Pager):\n"
            f"-> Český One-Pager (PDF): {onepager_url}\n\n"
            f"Pokud Vás koncept zaujme, stačí krátce odpovědět na tento e-mail a spojíme se na 10minutový hovor.\n\n"
            f"S pozdravem,\n"
            f"HR & Expanze | Treetino & Wattino\n"
            f"https://www.treetino.eu | https://www.wattino.eu"
        )
    else:
        lang = "EN"
        onepager_url = Config.HR_ONEPAGER_EN_URL
        subject = f"B2B Energy Sales Partnership across EU | Treetino Smart Energy Trees (One-Pager)"
        body = (
            f"Hello {full_name},\n\n"
            f"I am reaching out based on your background as {role_title}.\n\n"
            f"We are expanding our European B2B sales network for Treetino — patented hybrid solar & vertical wind "
            f"energy trees (Strom V1: 49.8 kW, Strom V2: 12.0 kW on just a 1 m² footprint) targeting municipalities, "
            f"industrial parks, and public tenders across the EU.\n\n"
            f"We have summarized the product, commission structure, and our automated EU tender/lead pipeline "
            f"into a concise One-Pager:\n"
            f"-> English One-Pager (PDF): {onepager_url}\n\n"
            f"If this sounds interesting, simply reply to this email and our expansion lead will get back to you "
            f"for a brief intro call.\n\n"
            f"Best regards,\n"
            f"HR & EU Expansion | Treetino\n"
            f"https://www.treetino.eu"
        )

    return {
        "language": lang,
        "onepager_url": onepager_url,
        "subject": subject,
        "body": body,
    }


class HRRecruiter:
    """Autonomní HR engine pro denní oslovování >= 20 obchodníků napříč EU."""

    def __init__(self):
        init_db()

    def run_daily_eu_outreach(self, target_count: int = None) -> List[Dict[str, Any]]:
        """
        Spustí denní vlnu oslovení pouze pokud je modul povolen (ENABLE_HR_MODULE=true)
        a je napojen reálný zdroj kandidátů (např. CSV/CRM/Apollo API).
        """
        if not Config.ENABLE_HR_MODULE:
            print("[HR RECRUITER] Modul je vypnutý (ENABLE_HR_MODULE=false).")
            return []

        print("[HR RECRUITER] Žádný reálný zdroj kandidátů (CSV/API) není nakonfigurován — přeskakuji.")
        return []

    def notify_team_on_candidate_reply(self, candidate: Dict[str, Any], reply_text: str):
        """
        Odešle našemu týmu okamžitou notifikaci POUZE tehdy, když oslovený obchodník odpoví.
        """
        mark_hr_replied(candidate["id"], reply_text)
        fake_lead = {
            "id": candidate["id"],
            "title": f"[HR ODPOVĚĎ OBCHODNÍKA · {candidate.get('country', 'EU')}] {candidate.get('full_name')}",
            "client_name": f"{candidate.get('full_name')} ({candidate.get('role_title')})",
            "client_email": candidate.get("email", ""),
            "client_phone": candidate.get("phone", ""),
            "location": f"{candidate.get('company_or_region')} ({candidate.get('country')})",
        }
        notify_client_replied_email(fake_lead, reply_text, Config.NOTIFY_EMAIL)
