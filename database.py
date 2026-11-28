"""
Správa databáze pro evidenci soukromých poptávek i veřejných zakázek v ČR a EU (SQLite)
Podporuje Wattino (FVE) i Treetino (VTE / Inovativní FVE), barevné fáze a 5denní follow-up.
"""
import sqlite3
import threading
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from config import Config

_db_lock = threading.Lock()


def get_db_connection():
    """Vrátí spojení do databáze s row_factory nastavenou na sqlite3.Row, WAL režimem a busy timeoutem."""
    conn = sqlite3.connect(Config.DATABASE_PATH, timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


def init_db():
    """Inicializuje tabulky v databázi se všemi potřebnými sloupci pro EU veřejné zakázky i soukromé poptávky."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                portal TEXT NOT NULL,                   -- 'epoptavka', 'aaapoptavka', 'ted_eu', 'nen_cz'
                portal_lead_id TEXT UNIQUE,             -- Unikátní ID zakázky / oznámení
                title TEXT,                             -- Název poptávky / zakázky
                description TEXT,                       -- Kompletní popis
                country TEXT DEFAULT 'CZ',              -- Kód země (CZ, SK, DE, AT, PL, FR...)
                sector TEXT DEFAULT 'FVE',              -- 'FVE' (fotovoltaika) nebo 'VTE' (větrné elektrárny)
                brand TEXT DEFAULT 'Wattino',           -- 'Wattino' nebo 'Treetino'
                contracting_authority TEXT,             -- Název zadavatele (firma, město, obec, úřad)
                location TEXT,                          -- Město / region
                detail_url TEXT,                        -- Odkaz na detail / zadávací dokumentaci
                client_name TEXT,                       -- Jméno kontaktní osoby
                client_email TEXT,                      -- E-mail
                client_phone TEXT,                      -- Telefon
                status TEXT DEFAULT 'DISCOVERED',       -- DISCOVERED, CONTACT_FOUND, OFFER_SCHEDULED, OFFER_SENT, WAITING_REPLY, FOLLOW_UP_SENT, REPLIED, MANUAL_REVIEW, CLOSED
                is_public_tender INTEGER DEFAULT 0,     -- 1 pokud jde o veřejnou zakázku, 0 = běžná soukromá
                estimated_budget TEXT,                  -- Odhadovaná cena / rozpočet zakázky
                submission_deadline TIMESTAMP,          -- Lhůta pro podání nabídek
                cpv_code TEXT,                          -- CPV kód oboru (např. 09331200, 09311000)
                offer_subject TEXT,                     -- Předmět odeslané nabídky
                offer_body_text TEXT,                   -- Text nabídky
                offer_body_html TEXT,                   -- HTML verze nabídky
                external_quote_id TEXT,                 -- ID kalkulace z externího systému cenových nabídek IT kolegy
                quote_url TEXT,                         -- Odkaz na hotovou cenovou nabídku / PDF
                quote_amount TEXT,                      -- Částka v nabídce (Kč / EUR)
                received_at TIMESTAMP,                  -- Kdy byla zakázka detekována
                scheduled_send_at TIMESTAMP,            -- Kdy má odejít nabídka (5 min pro soukromé, nebo ihned)
                sent_at TIMESTAMP,                      -- Kdy byla nabídka reálně odeslána
                follow_up_due_at TIMESTAMP,             -- Termín pro připomenutí (sent_at + 5 dní)
                follow_up_sent_at TIMESTAMP,            -- Kdy byl odeslán 5denní připomínací e-mail
                replied_at TIMESTAMP,                   -- Kdy zadavatel odpověděl
                client_reply_text TEXT,                 -- Text odpovědi
                error_message TEXT,                     -- Poznámka nebo chyba
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS hr_candidates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                external_id TEXT UNIQUE,
                full_name TEXT NOT NULL,
                role_title TEXT,
                company_or_region TEXT,
                country TEXT DEFAULT 'CZ',
                email TEXT,
                phone TEXT,
                linkedin_url TEXT,
                language TEXT DEFAULT 'CS',            -- 'CS' nebo 'EN'
                onepager_url TEXT,
                email_subject TEXT,
                email_body TEXT,
                status TEXT DEFAULT 'OUTREACH_SENT',   -- 'OUTREACH_SENT', 'REPLIED', 'ARCHIVED'
                sent_at TIMESTAMP,
                replied_at TIMESTAMP,
                reply_text TEXT,
                notified_team INTEGER DEFAULT 0,       -- 1 = přeposláno nám na e-mail (pouze při odpovědi)
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS social_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                external_id TEXT UNIQUE,
                platform TEXT NOT NULL,                -- 'INSTAGRAM', 'LINKEDIN', 'X', 'FACEBOOK'
                brand TEXT DEFAULT 'Treetino',         -- 'Treetino' nebo 'Wattino'
                language TEXT DEFAULT 'CS',            -- 'CS' nebo 'EN'
                topic TEXT,
                caption TEXT,
                hashtags TEXT,
                media_brief TEXT,
                status TEXT DEFAULT 'READY_FOR_APPROVAL', -- 'READY_FOR_APPROVAL', 'SCHEDULED', 'PUBLISHED', 'REJECTED'
                scheduled_for TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Migrace: Pokud existuje stará tabulka bez nových sloupců, přidáme je bez ztráty dat
        existing_cols = [c[1] for c in cursor.execute("PRAGMA table_info(leads)").fetchall()]
        new_cols = [
            ("country", "TEXT DEFAULT 'CZ'"),
            ("sector", "TEXT DEFAULT 'FVE'"),
            ("brand", "TEXT DEFAULT 'Wattino'"),
            ("contracting_authority", "TEXT"),
            ("estimated_budget", "TEXT"),
            ("submission_deadline", "TIMESTAMP"),
            ("cpv_code", "TEXT"),
            ("external_quote_id", "TEXT"),
            ("quote_url", "TEXT"),
            ("quote_amount", "TEXT"),
            ("follow_up_due_at", "TIMESTAMP"),
            ("follow_up_sent_at", "TIMESTAMP"),
            ("title_cs", "TEXT"),
            ("description_cs", "TEXT"),
            ("requested_kw", "REAL"),
            ("recommended_config_cs", "TEXT"),
            ("offer_subject_cs", "TEXT"),
            ("offer_body_cs", "TEXT"),
            ("reply_rating", "TEXT DEFAULT ''")
        ]
        for col_name, col_type in new_cols:
            if col_name not in existing_cols:
                cursor.execute(f"ALTER TABLE leads ADD COLUMN {col_name} {col_type}")

        existing_hr_cols = [c[1] for c in cursor.execute("PRAGMA table_info(hr_candidates)").fetchall()]
        if "reply_rating" not in existing_hr_cols:
            cursor.execute("ALTER TABLE hr_candidates ADD COLUMN reply_rating TEXT DEFAULT ''")

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS email_send_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id INTEGER,
                recipient TEXT NOT NULL,
                subject TEXT,
                dry_run INTEGER DEFAULT 0,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Indexy
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_portal_id ON leads(portal_lead_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_sector ON leads(sector)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_country ON leads(country)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_follow_up ON leads(follow_up_due_at)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_email_log_sent_at ON email_send_log(sent_at)")
        
        conn.commit()
        conn.close()


def count_recent_sent_emails(hours: int = 1) -> int:
    """Spočítá reálně odeslané (non-dry-run) e-maily za posledních N hodin."""
    cutoff = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    row = conn.execute(
        "SELECT COUNT(*) FROM email_send_log WHERE dry_run = 0 AND sent_at >= ?",
        (cutoff,),
    ).fetchone()
    conn.close()
    return int(row[0]) if row else 0


def log_email_send(lead_id: int, recipient: str, subject: str, dry_run: bool = False):
    """Zaznamená odeslání e-mailu do auditního logu pro hlídání rate limitů."""
    with _db_lock:
        conn = get_db_connection()
        conn.execute(
            "INSERT INTO email_send_log (lead_id, recipient, subject, dry_run, sent_at) VALUES (?, ?, ?, ?, ?)",
            (lead_id, recipient, subject, 1 if dry_run else 0, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()
        conn.close()


def create_or_get_lead(portal: str, portal_lead_id: str, title: str, description: str, 
                      location: str, detail_url: str, is_public_tender: bool = False,
                      country: str = "CZ", sector: str = "FVE", brand: str = "Wattino",
                      contracting_authority: str = "", estimated_budget: str = "",
                      submission_deadline: str = "", cpv_code: str = "",
                      title_cs: str = "", description_cs: str = "",
                      requested_kw: Optional[float] = None,
                      recommended_config_cs: str = "") -> Dict[str, Any]:
    """Uloží novou zakázku / poptávku včetně českého překladu a konfigurace stromů Treetino."""
    from treetino_configurator import extract_requested_kw, configure_treetino_solution, translate_tender_to_czech

    c_upper = (country or "CZ").upper()
    if not title_cs or not description_cs:
        t_cs, d_cs = translate_tender_to_czech(title or "", description or "", c_upper)
        title_cs = title_cs or t_cs
        description_cs = description_cs or d_cs

    if requested_kw is None:
        requested_kw = extract_requested_kw(title or "", description or "")

    if not recommended_config_cs and (brand == "Treetino" or is_public_tender):
        cfg = configure_treetino_solution(requested_kw, c_upper)
        recommended_config_cs = cfg["summary_cs"]

    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        
        cursor.execute("SELECT * FROM leads WHERE portal_lead_id = ?", (portal_lead_id,))
        existing = cursor.fetchone()
        if existing:
            conn.close()
            return dict(existing)
            
        cursor.execute("""
            INSERT INTO leads (
                portal, portal_lead_id, title, description, title_cs, description_cs,
                location, detail_url, is_public_tender, country, sector, brand,
                contracting_authority, estimated_budget, submission_deadline, cpv_code,
                requested_kw, recommended_config_cs, status,
                received_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'DISCOVERED', ?, ?, ?)
        """, (
            portal, portal_lead_id, title, description, title_cs, description_cs,
            location, detail_url, 1 if is_public_tender else 0, c_upper, sector.upper(), brand,
            contracting_authority, estimated_budget, submission_deadline, cpv_code,
            requested_kw, recommended_config_cs,
            now, now, now
        ))
        conn.commit()
        lead_id = cursor.lastrowid
        cursor.execute("SELECT * FROM leads WHERE id = ?", (lead_id,))
        new_lead = cursor.fetchone()
        conn.close()
        return dict(new_lead)


def update_lead_scraped_info(lead_id: int, client_name: str, client_email: str, 
                            client_phone: str, full_description: Optional[str] = None,
                            contracting_authority: Optional[str] = None):
    """Aktualizuje poptávku po dohledání kontaktů na odpovědnou osobu."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        
        cursor.execute("""
            UPDATE leads 
            SET client_name = COALESCE(NULLIF(?, ''), client_name),
                client_email = COALESCE(NULLIF(?, ''), client_email),
                client_phone = COALESCE(NULLIF(?, ''), client_phone),
                description = COALESCE(NULLIF(?, ''), description),
                contracting_authority = COALESCE(NULLIF(?, ''), contracting_authority),
                status = 'CONTACT_FOUND',
                updated_at = ?
            WHERE id = ?
        """, (client_name, client_email, client_phone, full_description, contracting_authority, now, lead_id))
            
        conn.commit()
        conn.close()


def schedule_offer(lead_id: int, subject: str, body_text: str, body_html: str, scheduled_send_at: datetime,
                   subject_cs: str = "", body_cs: str = ""):
    """Uloží nabídku (včetně českého překladu odeslané nabídky u cizojazyčných VZ) a nastaví čas odeslání."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute("""
            UPDATE leads
            SET offer_subject = ?, offer_body_text = ?, offer_body_html = ?,
                offer_subject_cs = COALESCE(NULLIF(?, ''), offer_subject_cs),
                offer_body_cs = COALESCE(NULLIF(?, ''), offer_body_cs),
                scheduled_send_at = ?, status = 'OFFER_SCHEDULED', updated_at = ?
            WHERE id = ?
        """, (subject, body_text, body_html, subject_cs or subject, body_cs or body_text, scheduled_send_at.isoformat(), now, lead_id))
        conn.commit()
        conn.close()


def mark_offer_sent(lead_id: int):
    """
    Označí nabídku jako odeslanou a nastaví datum 5denního follow-upu (sent_at + 5 dní).
    """
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        now = datetime.now()
        follow_up_due = now + timedelta(days=5)
        
        cursor.execute("""
            UPDATE leads
            SET status = 'OFFER_SENT', 
                sent_at = ?, 
                follow_up_due_at = ?, 
                updated_at = ?
            WHERE id = ?
        """, (now.isoformat(), follow_up_due.isoformat(), now.isoformat(), lead_id))
        conn.commit()
        conn.close()


def mark_follow_up_sent(lead_id: int):
    """Označí, že po 5 dnech bez odpovědi byl odeslán připomínací e-mail."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute("""
            UPDATE leads
            SET status = 'FOLLOW_UP_SENT', 
                follow_up_sent_at = ?, 
                updated_at = ?
            WHERE id = ?
        """, (now, now, lead_id))
        conn.commit()
        conn.close()


def mark_lead_replied(lead_id: int, reply_text: str):
    """Označí, že zadavatel odpověděl."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute("""
            UPDATE leads
            SET status = 'REPLIED', replied_at = ?, client_reply_text = ?, updated_at = ?
            WHERE id = ?
        """, (now, reply_text, now, lead_id))
        conn.commit()
        conn.close()


def mark_lead_error(lead_id: int, error_msg: str):
    """Označí zakázku s chybou."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute("""
            UPDATE leads
            SET status = 'ERROR', error_message = ?, updated_at = ?
            WHERE id = ?
        """, (error_msg, now, lead_id))
        conn.commit()
        conn.close()


def mark_lead_manual_review(lead_id: int, reason: str):
    """Označí poptávku k manuálnímu posouzení."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute("""
            UPDATE leads
            SET status = 'MANUAL_REVIEW', error_message = ?, updated_at = ?
            WHERE id = ?
        """, (reason, now, lead_id))
        conn.commit()
        conn.close()


def link_external_quote(lead_id: int, quote_id: str, quote_url: str, amount: str, brand: str = "Treetino"):
    """
    API integrace pro IT experta: napojí vytvořenou cenovou nabídku z externího systému.
    """
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute("""
            UPDATE leads
            SET external_quote_id = ?, quote_url = ?, quote_amount = ?, brand = ?, updated_at = ?
            WHERE id = ?
        """, (quote_id, quote_url, amount, brand, now, lead_id))
        conn.commit()
        conn.close()


def get_due_follow_ups() -> List[Dict[str, Any]]:
    """Vrátí zakázky ve stavu OFFER_SENT, kde již uběhlo 5 dní a klient neodpověděl."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute("""
            SELECT * FROM leads 
            WHERE status = 'OFFER_SENT' 
              AND follow_up_due_at IS NOT NULL 
              AND follow_up_due_at <= ? 
              AND replied_at IS NULL
            ORDER BY follow_up_due_at ASC
        """, (now,))
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]


def get_due_offers() -> List[Dict[str, Any]]:
    """Vrátí nabídky ve stavu OFFER_SCHEDULED připravené k odeslání."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute("""
            SELECT * FROM leads 
            WHERE status = 'OFFER_SCHEDULED' AND scheduled_send_at <= ? 
            ORDER BY scheduled_send_at ASC
        """, (now,))
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]


def get_pending_scrapes() -> List[Dict[str, Any]]:
    """Vrátí poptávky ve stavu DISCOVERED, kde je potřeba dohledat kontakt."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM leads WHERE status = 'DISCOVERED' ORDER BY id ASC")
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]


def find_lead_by_client_email(email: str) -> Optional[Dict[str, Any]]:
    """Vyhledá zakázku podle e-mailu klienta."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        clean_email = email.strip().lower()
        cursor.execute("""
            SELECT * FROM leads 
            WHERE LOWER(client_email) = ? 
            ORDER BY id DESC LIMIT 1
        """, (clean_email,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None


def get_detailed_stats() -> Dict[str, Any]:
    """Vrátí podrobné statistiky pro řídicí web dashboard."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Celkový počet
        cursor.execute("SELECT COUNT(*) as total FROM leads")
        total = cursor.fetchone()["total"]

        # Počty dle stavu / fáze
        cursor.execute("SELECT status, COUNT(*) as cnt FROM leads GROUP BY status")
        status_counts = {r["status"]: r["cnt"] for r in cursor.fetchall()}

        # Počty dle sektoru (FVE vs. VTE)
        cursor.execute("SELECT sector, COUNT(*) as cnt FROM leads GROUP BY sector")
        sector_counts = {r["sector"]: r["cnt"] for r in cursor.fetchall()}

        # Počty dle zemí
        cursor.execute("SELECT country, COUNT(*) as cnt FROM leads GROUP BY country ORDER BY cnt DESC")
        country_counts = {r["country"]: r["cnt"] for r in cursor.fetchall()}

        # Počty dle značky (Wattino vs. Treetino)
        cursor.execute("SELECT brand, COUNT(*) as cnt FROM leads GROUP BY brand")
        brand_counts = {r["brand"]: r["cnt"] for r in cursor.fetchall()}

        conn.close()

        return {
            "total": total,
            "status": status_counts,
            "sectors": sector_counts,
            "countries": country_counts,
            "brands": brand_counts
        }


def get_lead_stats() -> Dict[str, Any]:
    """Zpětná kompatibilita pro CLI."""
    d = get_detailed_stats()
    res = dict(d["status"])
    res["TOTAL"] = d["total"]
    return res


def create_or_get_hr_candidate(
    external_id: str,
    full_name: str,
    role_title: str,
    company_or_region: str,
    country: str,
    email: str,
    phone: str = "",
    linkedin_url: str = "",
    language: str = "CS",
    onepager_url: str = "",
    email_subject: str = "",
    email_body: str = "",
    status: str = "OUTREACH_SENT",
    reply_text: str = "",
    notified_team: int = 0,
) -> Dict[str, Any]:
    """Vloží nebo vrátí existujícího osloveného obchodníka v HR oddělení."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM hr_candidates WHERE external_id = ?", (external_id,))
        existing = cursor.fetchone()
        if existing:
            conn.close()
            return dict(existing)

        now = datetime.now().isoformat()
        replied_at = now if status == "REPLIED" else None
        cursor.execute("""
            INSERT INTO hr_candidates (
                external_id, full_name, role_title, company_or_region, country,
                email, phone, linkedin_url, language, onepager_url,
                email_subject, email_body, status, sent_at, replied_at,
                reply_text, notified_team, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            external_id, full_name, role_title, company_or_region, country.upper(),
            email, phone, linkedin_url, language.upper(), onepager_url,
            email_subject, email_body, status, now, replied_at,
            reply_text, notified_team, now
        ))
        conn.commit()
        cid = cursor.lastrowid
        cursor.execute("SELECT * FROM hr_candidates WHERE id = ?", (cid,))
        row = dict(cursor.fetchone())
        conn.close()
        return row


def get_hr_candidates(limit: int = 100) -> List[Dict[str, Any]]:
    """Vrátí seznam oslovených obchodníků (nejdříve ti, co odpověděli)."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM hr_candidates
            ORDER BY CASE WHEN status = 'REPLIED' THEN 0 ELSE 1 END, id DESC
            LIMIT ?
        """, (limit,))
        rows = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return rows


def get_hr_stats() -> Dict[str, Any]:
    """Vrátí statistiky pro Quest HR oddělení (celkem, dnes, odpovědi, CZ vs EN)."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        today_prefix = datetime.now().strftime("%Y-%m-%d")

        total = cursor.execute("SELECT COUNT(*) FROM hr_candidates").fetchone()[0]
        sent_today = cursor.execute("SELECT COUNT(*) FROM hr_candidates WHERE sent_at LIKE ?", (f"{today_prefix}%",)).fetchone()[0]
        replied = cursor.execute("SELECT COUNT(*) FROM hr_candidates WHERE status = 'REPLIED'").fetchone()[0]
        cs_cnt = cursor.execute("SELECT COUNT(*) FROM hr_candidates WHERE language = 'CS'").fetchone()[0]
        en_cnt = cursor.execute("SELECT COUNT(*) FROM hr_candidates WHERE language = 'EN'").fetchone()[0]
        countries = {
            r[0]: r[1]
            for r in cursor.execute("SELECT country, COUNT(*) FROM hr_candidates GROUP BY country ORDER BY COUNT(*) DESC").fetchall()
        }
        conn.close()

        return {
            "total": total,
            "sent_today": sent_today,
            "daily_target": Config.HR_DAILY_TARGET,
            "replied": replied,
            "cs_count": cs_cnt,
            "en_count": en_cnt,
            "countries": countries,
        }


def mark_hr_replied(candidate_id: int, reply_text: str):
    """Označí obchodníka jako REPLIED a přeposlaného našemu týmu."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute("""
            UPDATE hr_candidates
            SET status = 'REPLIED', replied_at = ?, reply_text = ?, notified_team = 1
            WHERE id = ?
        """, (now, reply_text, candidate_id))
        conn.commit()
        conn.close()


def create_or_get_social_post(
    external_id: str,
    platform: str,
    brand: str,
    language: str,
    topic: str,
    caption: str,
    hashtags: str,
    media_brief: str,
    status: str = "READY_FOR_APPROVAL",
    scheduled_for: str = "",
) -> Dict[str, Any]:
    """Vloží nebo vrátí připravený příspěvek na sociální sítě."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM social_posts WHERE external_id = ?", (external_id,))
        existing = cursor.fetchone()
        if existing:
            conn.close()
            return dict(existing)

        now = datetime.now().isoformat()
        cursor.execute("""
            INSERT INTO social_posts (
                external_id, platform, brand, language, topic,
                caption, hashtags, media_brief, status, scheduled_for, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            external_id, platform.upper(), brand, language.upper(), topic,
            caption, hashtags, media_brief, status, scheduled_for, now
        ))
        conn.commit()
        pid = cursor.lastrowid
        cursor.execute("SELECT * FROM social_posts WHERE id = ?", (pid,))
        row = dict(cursor.fetchone())
        conn.close()
        return row


def get_social_posts(platform: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
    """Vrátí seznam příspěvků na sociální sítě."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        if platform and platform.upper() != "ALL":
            cursor.execute(
                "SELECT * FROM social_posts WHERE platform = ? ORDER BY id DESC LIMIT ?",
                (platform.upper(), limit),
            )
        else:
            cursor.execute("SELECT * FROM social_posts ORDER BY id DESC LIMIT ?", (limit,))
        rows = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return rows


def get_social_stats() -> Dict[str, Any]:
    """Vrátí statistiky příspěvků podle sociálních sítí (IG, LI, X, FB)."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        total = cursor.execute("SELECT COUNT(*) FROM social_posts").fetchone()[0]
        by_platform = {
            r[0]: r[1]
            for r in cursor.execute("SELECT platform, COUNT(*) FROM social_posts GROUP BY platform").fetchall()
        }
        by_status = {
            r[0]: r[1]
            for r in cursor.execute("SELECT status, COUNT(*) FROM social_posts GROUP BY status").fetchall()
        }
        conn.close()
        return {
            "total": total,
            "instagram": by_platform.get("INSTAGRAM", 0),
            "linkedin": by_platform.get("LINKEDIN", 0),
            "x": by_platform.get("X", 0),
            "facebook": by_platform.get("FACEBOOK", 0),
            "scheduled": by_status.get("SCHEDULED", 0),
            "published": by_status.get("PUBLISHED", 0),
            "ready": by_status.get("READY_FOR_APPROVAL", 0),
        }


def update_social_post_status(post_id: int, status: str):
    """Změní stav příspěvku (SCHEDULED / PUBLISHED / REJECTED)."""
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE social_posts SET status = ? WHERE id = ?", (status.upper(), post_id))
        conn.commit()
        conn.close()


def rate_reply(source_type: str, item_id: int, rating: str):
    """
    Ohodnotí odpověď klienta nebo obchodníka jednou ze 3 možností:
    - 'INTERESTED'     = Zelená (Mají zájem)
    - 'MAYBE'          = Oranžová (Hezké, ale...)
    - 'NOT_INTERESTED' = Červená (Nezájem)
    """
    st = (source_type or "LEAD").upper()
    rt = (rating or "").upper()
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        if st == "HR":
            cursor.execute("UPDATE hr_candidates SET reply_rating = ? WHERE id = ?", (rt, item_id))
        else:
            cursor.execute("UPDATE leads SET reply_rating = ? WHERE id = ?", (rt, item_id))
        conn.commit()
        conn.close()


def get_all_replies_feed() -> List[Dict[str, Any]]:
    """
    Vrátí sjednocený Chat / Inbox všech příchozích odpovědí napříč všemi Questy
    (VZ Treetino, Potenciální zakázky, Poptávky Wattino, HR oddělení).
    """
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        feed: List[Dict[str, Any]] = []

        lead_rows = cursor.execute("""
            SELECT * FROM leads
            WHERE status = 'REPLIED' OR (client_reply_text IS NOT NULL AND client_reply_text != '')
            ORDER BY id DESC
        """).fetchall()
        for r in lead_rows:
            d = dict(r)
            if d.get("portal") == "web_radar":
                q_name = "Potenciální zakázky"
                q_url = "/radar"
            elif d.get("brand") == "Treetino":
                q_name = f"VZ Treetino ({d.get('country') or 'CZ'})"
                q_url = "/?brand=Treetino"
            else:
                q_name = "Poptávky Wattino"
                q_url = "/?brand=Wattino"

            feed.append({
                "source_type": "LEAD",
                "id": d["id"],
                "quest_name": q_name,
                "quest_url": q_url,
                "sender_name": d.get("client_name") or d.get("contracting_authority") or "Zadavatel",
                "sender_org": d.get("contracting_authority") or d.get("location") or "",
                "sender_email": d.get("client_email") or "",
                "sender_phone": d.get("client_phone") or "",
                "subject": d.get("title_cs") or d.get("title") or "",
                "our_message": (d.get("offer_body_cs") or d.get("offer_body_text") or "")[:360],
                "reply_text": d.get("client_reply_text") or "",
                "replied_at": (d.get("replied_at") or d.get("updated_at") or "")[:16].replace("T", " "),
                "reply_rating": d.get("reply_rating") or "",
            })

        hr_rows = cursor.execute("""
            SELECT * FROM hr_candidates
            WHERE status = 'REPLIED' OR (reply_text IS NOT NULL AND reply_text != '')
            ORDER BY id DESC
        """).fetchall()
        for r in hr_rows:
            d = dict(r)
            feed.append({
                "source_type": "HR",
                "id": d["id"],
                "quest_name": f"HR oddělení ({d.get('country') or 'EU'})",
                "quest_url": "/hr",
                "sender_name": d.get("full_name") or "Obchodník",
                "sender_org": f"{d.get('role_title') or ''} · {d.get('company_or_region') or ''}",
                "sender_email": d.get("email") or "",
                "sender_phone": d.get("phone") or "",
                "subject": d.get("email_subject") or "HR One-Pager Treetino",
                "our_message": (d.get("email_body") or "")[:360],
                "reply_text": d.get("reply_text") or "",
                "replied_at": (d.get("replied_at") or d.get("sent_at") or "")[:16].replace("T", " "),
                "reply_rating": d.get("reply_rating") or "",
            })

        conn.close()
        # Neohodnocené (hoří!) dáme na první místa
        feed.sort(key=lambda x: (0 if not x["reply_rating"] else 1, x["replied_at"]), reverse=False)
        return feed


def get_quest_traffic_lights() -> Dict[str, Dict[str, Any]]:
    """
    Spočítá semafor notifikací pro každý z 6 Questů na hlavní stránce:
    - RED    (Červená '#dc2626')  = Hoří! Máme novou neohodnocenou odpověď nebo urgentní akci.
    - ORANGE (Oranžová '#ea580c') = Je potřeba se na to podívat (čeká na kontrolu / schválení / follow-up).
    - GREEN  (Zelená '#16a34a')   = Vše OK a vyřešeno.
    """
    with _db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()

        def _eval_lead_quest(where_sql: str) -> Dict[str, Any]:
            unrated_replies = cursor.execute(
                f"SELECT COUNT(*) FROM leads WHERE ({where_sql}) AND (status = 'REPLIED' OR (client_reply_text IS NOT NULL AND client_reply_text != '')) AND (reply_rating IS NULL OR reply_rating = '')"
            ).fetchone()[0]
            maybe_replies = cursor.execute(
                f"SELECT COUNT(*) FROM leads WHERE ({where_sql}) AND reply_rating = 'MAYBE'"
            ).fetchone()[0]
            total_replies = cursor.execute(
                f"SELECT COUNT(*) FROM leads WHERE ({where_sql}) AND (status = 'REPLIED' OR (client_reply_text IS NOT NULL AND client_reply_text != ''))"
            ).fetchone()[0]

            if unrated_replies > 0:
                return {
                    "level": "RED",
                    "color": "#dc2626",
                    "bg": "#fef2f2",
                    "border": "#fca5a5",
                    "badge": f"HOŘÍ · {unrated_replies} nová odpověď",
                    "unrated": unrated_replies,
                    "total_replies": total_replies,
                }
            if maybe_replies > 0:
                return {
                    "level": "ORANGE",
                    "color": "#ea580c",
                    "bg": "#fff7ed",
                    "border": "#fdba74",
                    "badge": f"KE KONTROLE · {maybe_replies}× Hezké, ale…",
                    "unrated": 0,
                    "total_replies": total_replies,
                }
            return {
                "level": "GREEN",
                "color": "#16a34a",
                "bg": "#f0fdf4",
                "border": "#86efac",
                "badge": "VŠE OK · Vyřešeno",
                "unrated": 0,
                "total_replies": total_replies,
            }

        tl_treetino = _eval_lead_quest("brand = 'Treetino' AND portal != 'web_radar'")
        tl_radar = _eval_lead_quest("portal = 'web_radar'")
        tl_wattino = _eval_lead_quest("brand = 'Wattino'")

        # HR oddělení
        hr_unrated = cursor.execute(
            "SELECT COUNT(*) FROM hr_candidates WHERE status = 'REPLIED' AND (reply_rating IS NULL OR reply_rating = '')"
        ).fetchone()[0]
        hr_maybe = cursor.execute(
            "SELECT COUNT(*) FROM hr_candidates WHERE reply_rating = 'MAYBE'"
        ).fetchone()[0]
        if hr_unrated > 0:
            tl_hr = {
                "level": "RED",
                "color": "#dc2626",
                "bg": "#fef2f2",
                "border": "#fca5a5",
                "badge": f"HOŘÍ · {hr_unrated} odpovědi obchodníků",
                "unrated": hr_unrated,
            }
        elif hr_maybe > 0:
            tl_hr = {
                "level": "ORANGE",
                "color": "#ea580c",
                "bg": "#fff7ed",
                "border": "#fdba74",
                "badge": f"KE KONTROLE · {hr_maybe}× k dořešení",
                "unrated": 0,
            }
        else:
            tl_hr = {
                "level": "GREEN",
                "color": "#16a34a",
                "bg": "#f0fdf4",
                "border": "#86efac",
                "badge": "VŠE OK · Vyřešeno",
                "unrated": 0,
            }

        # Sociální sítě
        soc_pending = cursor.execute(
            "SELECT COUNT(*) FROM social_posts WHERE status = 'READY_FOR_APPROVAL'"
        ).fetchone()[0]
        if soc_pending > 0:
            tl_social = {
                "level": "ORANGE",
                "color": "#ea580c",
                "bg": "#fff7ed",
                "border": "#fdba74",
                "badge": f"KE SCHVÁLENÍ · {soc_pending} postů čeká",
                "unrated": soc_pending,
            }
        else:
            tl_social = {
                "level": "GREEN",
                "color": "#16a34a",
                "bg": "#f0fdf4",
                "border": "#86efac",
                "badge": "VŠE OK · Plán schválen",
                "unrated": 0,
            }

        tl_grants = {
            "level": "GREEN",
            "color": "#16a34a",
            "bg": "#f0fdf4",
            "border": "#86efac",
            "badge": "VŠE OK · Připraveno",
            "unrated": 0,
        }

        conn.close()
        return {
            "VZ_TREETINO": tl_treetino,
            "RADAR": tl_radar,
            "WATTINO": tl_wattino,
            "HR": tl_hr,
            "SOCIAL": tl_social,
            "GRANTS": tl_grants,
        }
