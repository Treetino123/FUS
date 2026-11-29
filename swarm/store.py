"""SQLite WAL storage for Multi-Workspace Swarm OS (workspaces, agents, decisions, artifacts, messages)."""
import json
import os
import re
import secrets
import sqlite3
import string
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SWARM_DB = str(BASE_DIR / "swarm.db")

_lock = threading.Lock()

DEFAULT_AGENTS = [
    {
        "codename": "scout",
        "display_name": "Scout",
        "role": "EU Tenders & B2B Sales Closer",
        "track": "AI Assistants & Work",
        "agent_type": "treetino_scout",
        "instructions": "Scan live EU TED tenders for solar & wind projects and prepare bilingual Treetino bid drafts.",
        "action_mode": "DRAFT",
        "keywords": ["scout", "tender", "ted", "sales", "bid", "offer", "solar", "wind", "treetino", "wattino"],
        "status": "ACTIVE",
        "heartbeat_sec": 900,
        "daily_action_limit": 20,
        "config": {"countries": ["CZ", "DE", "AT", "NL", "PL"], "limit": 5},
    },
    {
        "codename": "relay",
        "display_name": "Relay",
        "role": "Telegram Chief of Staff",
        "track": "Best Telegram Integration",
        "agent_type": "telegram_triage",
        "instructions": "Triage incoming Telegram messages and draft executive replies.",
        "action_mode": "SEND",
        "keywords": ["relay", "telegram", "message", "team", "reply", "broadcast", "tell"],
        "status": "ACTIVE",
        "heartbeat_sec": 300,
        "daily_action_limit": 100,
        "config": {"auto_draft_replies": True, "tone": "concise"},
    },
    {
        "codename": "pulse",
        "display_name": "Pulse",
        "role": "Treasury & Crypto Guardrail (Optional)",
        "track": "Crypto & DeFi",
        "agent_type": "pulse_builtin",
        "instructions": "Watch key crypto assets and alert on significant 24h swings.",
        "action_mode": "SAVE",
        "keywords": ["pulse", "crypto", "defi", "eth", "btc", "bitcoin", "ethereum", "sol", "mantle"],
        "status": "PAUSED",
        "heartbeat_sec": 300,
        "daily_action_limit": 30,
        "config": {"coins": ["bitcoin", "ethereum", "solana", "mantle"], "alert_pct": 5.0},
    },
    {
        "codename": "ticker",
        "display_name": "Ticker",
        "role": "Energy Equities Guardrail (Optional)",
        "track": "Exchanges & Stocks",
        "agent_type": "ticker_builtin",
        "instructions": "Watch key clean-energy stocks and alert on meaningful daily moves.",
        "action_mode": "SAVE",
        "keywords": ["ticker", "stock", "stocks", "equity", "enph", "fslr", "tsla", "spy", "market"],
        "status": "PAUSED",
        "heartbeat_sec": 600,
        "daily_action_limit": 25,
        "config": {"symbols": ["ENPH", "FSLR", "TSLA", "SPY"], "alert_pct": 3.0},
    },
    {
        "codename": "wire",
        "display_name": "Wire",
        "role": "News & Intel Briefing Editor",
        "track": "Messaging & News",
        "agent_type": "news_watcher",
        "instructions": "Track European solar energy and AI agent headlines and save concise briefs.",
        "action_mode": "SAVE",
        "keywords": ["wire", "news", "brief", "headline", "rss", "intel", "digest"],
        "status": "ACTIVE",
        "heartbeat_sec": 600,
        "daily_action_limit": 30,
        "config": {"topics": ["EU solar energy", "AI agents"], "feeds": []},
    },
]

ACTION_MODE_VERBS = {
    "SAVE": "Save",
    "DRAFT": "Draft",
    "SEND": "Send",
    "WEBHOOK": "Run",
}


def _gen_pairing_code(length: int = 6) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def _slugify_codename(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (name or "helper").lower()).strip("_")
    return (slug[:24] or "helper")


class SwarmStore:
    def __init__(self, db_path: Optional[str] = None, seed_defaults: bool = True):
        self.db_path = db_path or os.getenv("SWARM_DB_PATH", DEFAULT_SWARM_DB)
        self.seed_defaults = seed_defaults
        self.init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    def _table_columns(self, cur: sqlite3.Cursor, table: str) -> set[str]:
        rows = cur.execute(f"PRAGMA table_info({table})").fetchall()
        return {r["name"] for r in rows}

    def _ensure_column(self, cur: sqlite3.Cursor, table: str, col: str, ddl: str):
        if col not in self._table_columns(cur, table):
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")

    def _migrate_legacy_unique_tables(self, cur: sqlite3.Cursor):
        """Migrates legacy single-workspace agents/decisions tables to workspace-scoped UNIQUE constraints."""
        agents_sql_row = cur.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='agents'"
        ).fetchone()
        if agents_sql_row and "workspace_id" not in (agents_sql_row["sql"] or ""):
            cur.execute("ALTER TABLE agents RENAME TO agents_legacy")
            cur.execute("""
                CREATE TABLE agents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id TEXT NOT NULL DEFAULT 'default',
                    codename TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    track TEXT NOT NULL DEFAULT 'Custom',
                    agent_type TEXT NOT NULL DEFAULT 'builtin',
                    instructions TEXT DEFAULT '',
                    action_mode TEXT NOT NULL DEFAULT 'SAVE',
                    keywords_json TEXT DEFAULT '[]',
                    status TEXT DEFAULT 'ACTIVE',
                    heartbeat_sec INTEGER DEFAULT 300,
                    daily_action_limit INTEGER DEFAULT 25,
                    actions_today INTEGER DEFAULT 0,
                    actions_day TEXT DEFAULT '',
                    last_heartbeat_at TEXT,
                    last_summary TEXT DEFAULT '',
                    config_json TEXT DEFAULT '{}',
                    UNIQUE(workspace_id, codename)
                )
            """)
            cur.execute("""
                INSERT INTO agents
                (id, workspace_id, codename, display_name, role, track, agent_type, instructions,
                 action_mode, keywords_json, status, heartbeat_sec, daily_action_limit,
                 actions_today, actions_day, last_heartbeat_at, last_summary, config_json)
                SELECT id, 'default', codename, display_name, role, track,
                       CASE codename
                         WHEN 'scout' THEN 'treetino_scout'
                         WHEN 'relay' THEN 'telegram_triage'
                         WHEN 'pulse' THEN 'pulse_builtin'
                         WHEN 'ticker' THEN 'ticker_builtin'
                         WHEN 'wire' THEN 'news_watcher'
                         ELSE 'news_watcher'
                       END,
                       '',
                       CASE codename
                         WHEN 'scout' THEN 'DRAFT'
                         WHEN 'relay' THEN 'SEND'
                         ELSE 'SAVE'
                       END,
                       '[]',
                       status, heartbeat_sec, daily_action_limit, actions_today, actions_day,
                       last_heartbeat_at, last_summary, config_json
                FROM agents_legacy
            """)
            cur.execute("DROP TABLE agents_legacy")

        dec_sql_row = cur.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='decisions'"
        ).fetchone()
        if dec_sql_row and "workspace_id" not in (dec_sql_row["sql"] or ""):
            cur.execute("ALTER TABLE decisions RENAME TO decisions_legacy")
            cur.execute("""
                CREATE TABLE decisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id TEXT NOT NULL DEFAULT 'default',
                    external_key TEXT,
                    agent_codename TEXT NOT NULL,
                    priority TEXT DEFAULT 'NORMAL',
                    headline TEXT NOT NULL,
                    hud_lines_json TEXT DEFAULT '[]',
                    full_detail TEXT DEFAULT '',
                    proposed_action_type TEXT DEFAULT 'APPROVE_ACTION',
                    action_verb TEXT DEFAULT 'Approve',
                    action_mode TEXT DEFAULT 'SAVE',
                    proposed_payload_json TEXT DEFAULT '{}',
                    status TEXT DEFAULT 'PENDING',
                    telegram_message_id INTEGER,
                    resolved_via TEXT DEFAULT '',
                    resolution_note TEXT DEFAULT '',
                    undo_until TEXT DEFAULT '',
                    previous_status TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    resolved_at TEXT,
                    UNIQUE(workspace_id, external_key)
                )
            """)
            cur.execute("""
                INSERT INTO decisions
                (id, workspace_id, external_key, agent_codename, priority, headline, hud_lines_json,
                 full_detail, proposed_action_type, action_verb, action_mode, proposed_payload_json,
                 status, telegram_message_id, resolved_via, resolution_note, created_at, resolved_at)
                SELECT id, 'default', external_key, agent_codename, priority, headline, hud_lines_json,
                       full_detail, proposed_action_type, 'Approve', 'SAVE', proposed_payload_json,
                       status, telegram_message_id, resolved_via, resolution_note, created_at, resolved_at
                FROM decisions_legacy
            """)
            cur.execute("DROP TABLE decisions_legacy")

    def init_db(self):
        with _lock:
            conn = self._connect()
            cur = conn.cursor()

            self._migrate_legacy_unique_tables(cur)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS workspaces (
                    workspace_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL DEFAULT 'My Team',
                    pairing_code TEXT UNIQUE NOT NULL,
                    webhook_token TEXT UNIQUE NOT NULL,
                    telegram_chat_id TEXT DEFAULT '',
                    telegram_bot_token TEXT DEFAULT '',
                    focus_mode INTEGER DEFAULT 0,
                    snooze_until TEXT DEFAULT '',
                    quiet_start TEXT DEFAULT '22:00',
                    quiet_end TEXT DEFAULT '07:30',
                    glasses_wearing INTEGER DEFAULT 1,
                    glasses_battery INTEGER DEFAULT -1,
                    onboarded INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS agents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id TEXT NOT NULL DEFAULT 'default',
                    codename TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    track TEXT NOT NULL DEFAULT 'Custom',
                    agent_type TEXT NOT NULL DEFAULT 'news_watcher',
                    instructions TEXT DEFAULT '',
                    action_mode TEXT NOT NULL DEFAULT 'SAVE',
                    keywords_json TEXT DEFAULT '[]',
                    status TEXT DEFAULT 'ACTIVE',
                    heartbeat_sec INTEGER DEFAULT 300,
                    daily_action_limit INTEGER DEFAULT 25,
                    actions_today INTEGER DEFAULT 0,
                    actions_day TEXT DEFAULT '',
                    last_heartbeat_at TEXT,
                    last_summary TEXT DEFAULT '',
                    config_json TEXT DEFAULT '{}',
                    UNIQUE(workspace_id, codename)
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS decisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id TEXT NOT NULL DEFAULT 'default',
                    external_key TEXT,
                    agent_codename TEXT NOT NULL,
                    priority TEXT DEFAULT 'NORMAL',
                    headline TEXT NOT NULL,
                    hud_lines_json TEXT DEFAULT '[]',
                    full_detail TEXT DEFAULT '',
                    proposed_action_type TEXT DEFAULT 'APPROVE_ACTION',
                    action_verb TEXT DEFAULT 'Approve',
                    action_mode TEXT DEFAULT 'SAVE',
                    proposed_payload_json TEXT DEFAULT '{}',
                    status TEXT DEFAULT 'PENDING',
                    telegram_message_id INTEGER,
                    resolved_via TEXT DEFAULT '',
                    resolution_note TEXT DEFAULT '',
                    undo_until TEXT DEFAULT '',
                    previous_status TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    resolved_at TEXT,
                    UNIQUE(workspace_id, external_key)
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id TEXT NOT NULL DEFAULT 'default',
                    agent_codename TEXT NOT NULL,
                    sender TEXT NOT NULL,
                    content TEXT NOT NULL,
                    channel TEXT DEFAULT 'SWARM',
                    telegram_message_id INTEGER,
                    created_at TEXT NOT NULL
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS artifacts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id TEXT NOT NULL DEFAULT 'default',
                    decision_id INTEGER,
                    agent_codename TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'SAVED_BRIEF',
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source_url TEXT DEFAULT '',
                    metadata_json TEXT DEFAULT '{}',
                    status TEXT DEFAULT 'READY',
                    created_at TEXT NOT NULL
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    email TEXT UNIQUE,
                    password_hash TEXT DEFAULT '',
                    full_name TEXT NOT NULL,
                    role_title TEXT DEFAULT '',
                    bio_context TEXT DEFAULT '',
                    avatar_color TEXT DEFAULT '#2563eb',
                    even_uid TEXT UNIQUE,
                    workspace_id TEXT UNIQUE NOT NULL,
                    created_at TEXT NOT NULL,
                    last_login_at TEXT DEFAULT ''
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    workspace_id TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

            # Safe additive migrations for columns that might not exist yet
            self._ensure_column(cur, "messages", "workspace_id", "TEXT NOT NULL DEFAULT 'default'")
            self._ensure_column(cur, "decisions", "action_verb", "TEXT DEFAULT 'Approve'")
            self._ensure_column(cur, "decisions", "action_mode", "TEXT DEFAULT 'SAVE'")
            self._ensure_column(cur, "decisions", "undo_until", "TEXT DEFAULT ''")
            self._ensure_column(cur, "decisions", "previous_status", "TEXT DEFAULT ''")
            self._ensure_column(cur, "agents", "agent_type", "TEXT NOT NULL DEFAULT 'news_watcher'")
            self._ensure_column(cur, "agents", "instructions", "TEXT DEFAULT ''")
            self._ensure_column(cur, "agents", "action_mode", "TEXT NOT NULL DEFAULT 'SAVE'")
            self._ensure_column(cur, "agents", "keywords_json", "TEXT DEFAULT '[]'")

            cur.execute("CREATE INDEX IF NOT EXISTS idx_agents_ws ON agents(workspace_id)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_decisions_ws_status ON decisions(workspace_id, status)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_decisions_agent ON decisions(agent_codename)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_messages_ws_created ON messages(workspace_id, created_at)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_artifacts_ws_kind ON artifacts(workspace_id, kind)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")

            # Ensure default workspace exists
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            existing_default = cur.execute(
                "SELECT workspace_id FROM workspaces WHERE workspace_id = 'default'"
            ).fetchone()
            if not existing_default:
                cur.execute(
                    """
                    INSERT INTO workspaces
                    (workspace_id, display_name, pairing_code, webhook_token, onboarded, created_at)
                    VALUES ('default', 'Treetino Demo', ?, ?, ?, ?)
                    """,
                    (_gen_pairing_code(), secrets.token_urlsafe(18), 1 if self.seed_defaults else 0, now),
                )

            if self.seed_defaults:
                today = datetime.now().strftime("%Y-%m-%d")
                for ag in DEFAULT_AGENTS:
                    cur.execute(
                        """
                        INSERT OR IGNORE INTO agents
                        (workspace_id, codename, display_name, role, track, agent_type, instructions,
                         action_mode, keywords_json, status, heartbeat_sec, daily_action_limit,
                         actions_today, actions_day, config_json)
                        VALUES ('default', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                        """,
                        (
                            ag["codename"],
                            ag["display_name"],
                            ag["role"],
                            ag["track"],
                            ag["agent_type"],
                            ag["instructions"],
                            ag["action_mode"],
                            json.dumps(ag["keywords"], ensure_ascii=False),
                            ag["status"],
                            ag["heartbeat_sec"],
                            ag["daily_action_limit"],
                            today,
                            json.dumps(ag["config"], ensure_ascii=False),
                        ),
                    )
            conn.commit()
            conn.close()

    # ---------- Row Mappers ----------

    def _row_to_workspace(self, r: sqlite3.Row) -> Dict[str, Any]:
        d = dict(r)
        d["focus_mode"] = bool(d.get("focus_mode"))
        d["glasses_wearing"] = bool(d.get("glasses_wearing", 1))
        d["onboarded"] = bool(d.get("onboarded"))
        d["telegram_connected"] = bool((d.get("telegram_chat_id") or "").strip())
        # Never leak raw custom bot token to UI
        d["has_custom_bot_token"] = bool((d.get("telegram_bot_token") or "").strip())
        return d

    def _row_to_agent(self, r: sqlite3.Row) -> Dict[str, Any]:
        d = dict(r)
        d["config"] = json.loads(d.pop("config_json", "{}") or "{}")
        d["keywords"] = json.loads(d.pop("keywords_json", "[]") or "[]")
        return d

    def _row_to_decision(self, r: sqlite3.Row) -> Dict[str, Any]:
        d = dict(r)
        d["hud_lines"] = json.loads(d.pop("hud_lines_json", "[]") or "[]")
        d["proposed_payload"] = json.loads(d.pop("proposed_payload_json", "{}") or "{}")
        return d

    def _row_to_artifact(self, r: sqlite3.Row) -> Dict[str, Any]:
        d = dict(r)
        d["metadata"] = json.loads(d.pop("metadata_json", "{}") or "{}")
        return d

    # ---------- Workspace CRUD ----------

    def ensure_workspace(self, workspace_id: str, display_name: Optional[str] = None) -> Dict[str, Any]:
        ws_id = (workspace_id or "default").strip()[:64] or "default"
        with _lock:
            conn = self._connect()
            row = conn.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
            if row:
                conn.close()
                return self._row_to_workspace(row)
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            # Retry pairing_code collision just in case
            for _ in range(5):
                code = _gen_pairing_code()
                token = secrets.token_urlsafe(18)
                try:
                    conn.execute(
                        """
                        INSERT INTO workspaces
                        (workspace_id, display_name, pairing_code, webhook_token, onboarded, created_at)
                        VALUES (?, ?, ?, ?, 0, ?)
                        """,
                        (ws_id, (display_name or "My Team")[:60], code, token, now),
                    )
                    conn.commit()
                    break
                except sqlite3.IntegrityError:
                    continue
            row = conn.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
            conn.close()
            return self._row_to_workspace(row)

    def get_workspace(self, workspace_id: str = "default") -> Dict[str, Any]:
        return self.ensure_workspace(workspace_id)

    def list_workspaces(self) -> List[Dict[str, Any]]:
        conn = self._connect()
        rows = conn.execute("SELECT * FROM workspaces ORDER BY created_at ASC").fetchall()
        conn.close()
        return [self._row_to_workspace(r) for r in rows]

    def get_workspace_by_pairing_code(self, code: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        row = conn.execute(
            "SELECT * FROM workspaces WHERE UPPER(pairing_code) = UPPER(?)", ((code or "").strip(),)
        ).fetchone()
        conn.close()
        return self._row_to_workspace(row) if row else None

    def get_workspace_by_chat_id(self, chat_id: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        row = conn.execute(
            "SELECT * FROM workspaces WHERE telegram_chat_id = ?", (str(chat_id).strip(),)
        ).fetchone()
        conn.close()
        return self._row_to_workspace(row) if row else None

    def get_workspace_by_webhook_token(self, token: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        row = conn.execute(
            "SELECT * FROM workspaces WHERE webhook_token = ?", ((token or "").strip(),)
        ).fetchone()
        conn.close()
        return self._row_to_workspace(row) if row else None

    def update_workspace(self, workspace_id: str, **fields: Any) -> Dict[str, Any]:
        self.ensure_workspace(workspace_id)
        allowed = {
            "display_name",
            "telegram_chat_id",
            "telegram_bot_token",
            "focus_mode",
            "snooze_until",
            "quiet_start",
            "quiet_end",
            "glasses_wearing",
            "glasses_battery",
            "onboarded",
        }
        updates = {}
        for k, v in fields.items():
            if k in allowed and v is not None:
                if k in ("focus_mode", "glasses_wearing", "onboarded"):
                    updates[k] = 1 if v else 0
                else:
                    updates[k] = v
        if updates:
            with _lock:
                conn = self._connect()
                clause = ", ".join(f"{k} = ?" for k in updates)
                conn.execute(
                    f"UPDATE workspaces SET {clause} WHERE workspace_id = ?",
                    (*updates.values(), workspace_id),
                )
                conn.commit()
                row = conn.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (workspace_id,)).fetchone()
                conn.close()
                return self._row_to_workspace(row)
        return self.get_workspace(workspace_id)

    # ---------- Agent CRUD ----------

    def list_agents(self, workspace_id: str = "default") -> List[Dict[str, Any]]:
        conn = self._connect()
        rows = conn.execute(
            "SELECT * FROM agents WHERE workspace_id = ? ORDER BY id ASC", (workspace_id,)
        ).fetchall()
        conn.close()
        return [self._row_to_agent(r) for r in rows]

    def list_all_agents(self) -> List[Dict[str, Any]]:
        conn = self._connect()
        rows = conn.execute("SELECT * FROM agents ORDER BY id ASC").fetchall()
        conn.close()
        return [self._row_to_agent(r) for r in rows]

    def get_agent(self, codename: str, workspace_id: str = "default") -> Optional[Dict[str, Any]]:
        conn = self._connect()
        row = conn.execute(
            "SELECT * FROM agents WHERE workspace_id = ? AND codename = ?",
            (workspace_id, codename.lower()),
        ).fetchone()
        conn.close()
        return self._row_to_agent(row) if row else None

    def create_agent(
        self,
        display_name: str,
        role: str = "Personal Helper",
        agent_type: str = "news_watcher",
        instructions: str = "",
        action_mode: str = "SAVE",
        heartbeat_sec: int = 900,
        daily_action_limit: int = 10,
        status: str = "ACTIVE",
        keywords: Optional[List[str]] = None,
        config: Optional[Dict[str, Any]] = None,
        codename: Optional[str] = None,
        track: str = "Custom",
        workspace_id: str = "default",
    ) -> Dict[str, Any]:
        self.ensure_workspace(workspace_id)
        base_code = _slugify_codename(codename or display_name)
        today = datetime.now().strftime("%Y-%m-%d")
        norm_mode = (action_mode or "SAVE").upper()
        if norm_mode not in ACTION_MODE_VERBS:
            norm_mode = "SAVE"
        kws = list(dict.fromkeys([base_code, display_name.lower()] + [str(k).lower() for k in (keywords or []) if k]))

        with _lock:
            conn = self._connect()
            final_code = base_code
            suffix = 2
            while conn.execute(
                "SELECT 1 FROM agents WHERE workspace_id = ? AND codename = ?", (workspace_id, final_code)
            ).fetchone():
                final_code = f"{base_code}_{suffix}"
                suffix += 1
            conn.execute(
                """
                INSERT INTO agents
                (workspace_id, codename, display_name, role, track, agent_type, instructions,
                 action_mode, keywords_json, status, heartbeat_sec, daily_action_limit,
                 actions_today, actions_day, config_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    workspace_id,
                    final_code,
                    display_name.strip()[:40],
                    role.strip()[:80],
                    track.strip()[:40],
                    agent_type.strip()[:32],
                    instructions.strip()[:500],
                    norm_mode,
                    json.dumps(kws, ensure_ascii=False),
                    status.upper(),
                    max(30, int(heartbeat_sec)),
                    max(1, int(daily_action_limit)),
                    today,
                    json.dumps(config or {}, ensure_ascii=False),
                ),
            )
            conn.execute("UPDATE workspaces SET onboarded = 1 WHERE workspace_id = ?", (workspace_id,))
            conn.commit()
            row = conn.execute(
                "SELECT * FROM agents WHERE workspace_id = ? AND codename = ?", (workspace_id, final_code)
            ).fetchone()
            conn.close()
            return self._row_to_agent(row)

    def update_agent(self, codename: str, workspace_id: str = "default", **fields: Any) -> Optional[Dict[str, Any]]:
        existing = self.get_agent(codename, workspace_id=workspace_id)
        if not existing:
            return None
        updates: Dict[str, Any] = {}
        if fields.get("display_name") is not None:
            updates["display_name"] = str(fields["display_name"]).strip()[:40]
        if fields.get("role") is not None:
            updates["role"] = str(fields["role"]).strip()[:80]
        if fields.get("instructions") is not None:
            updates["instructions"] = str(fields["instructions"]).strip()[:500]
        if fields.get("action_mode") is not None:
            m = str(fields["action_mode"]).upper()
            if m in ACTION_MODE_VERBS:
                updates["action_mode"] = m
        if fields.get("heartbeat_sec") is not None:
            updates["heartbeat_sec"] = max(30, int(fields["heartbeat_sec"]))
        if fields.get("daily_action_limit") is not None:
            new_limit = max(1, int(fields["daily_action_limit"]))
            updates["daily_action_limit"] = new_limit
            if existing["status"] == "BUDGET_EXCEEDED" and existing["actions_today"] < new_limit:
                updates["status"] = "ACTIVE"
        if fields.get("status") is not None:
            updates["status"] = str(fields["status"]).upper()
        if fields.get("keywords") is not None:
            updates["keywords_json"] = json.dumps(
                [str(k).lower() for k in fields["keywords"] if k], ensure_ascii=False
            )
        if fields.get("config") is not None:
            merged = dict(existing.get("config") or {})
            merged.update(fields["config"])
            updates["config_json"] = json.dumps(merged, ensure_ascii=False)

        if not updates:
            return existing

        with _lock:
            conn = self._connect()
            clause = ", ".join(f"{k} = ?" for k in updates)
            conn.execute(
                f"UPDATE agents SET {clause} WHERE workspace_id = ? AND codename = ?",
                (*updates.values(), workspace_id, codename.lower()),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM agents WHERE workspace_id = ? AND codename = ?", (workspace_id, codename.lower())
            ).fetchone()
            conn.close()
            return self._row_to_agent(row) if row else None

    def delete_agent(self, codename: str, workspace_id: str = "default") -> bool:
        with _lock:
            conn = self._connect()
            cur = conn.execute(
                "DELETE FROM agents WHERE workspace_id = ? AND codename = ?",
                (workspace_id, codename.lower()),
            )
            conn.commit()
            deleted = cur.rowcount > 0
            conn.close()
            return deleted

    def clear_workspace_agents(self, workspace_id: str = "default"):
        with _lock:
            conn = self._connect()
            conn.execute("DELETE FROM agents WHERE workspace_id = ?", (workspace_id,))
            conn.execute("DELETE FROM decisions WHERE workspace_id = ?", (workspace_id,))
            conn.commit()
            conn.close()

    def set_agent_status(
        self, codename: str, status: str, last_summary: Optional[str] = None, workspace_id: str = "default"
    ) -> Optional[Dict[str, Any]]:
        with _lock:
            conn = self._connect()
            if last_summary is not None:
                conn.execute(
                    "UPDATE agents SET status = ?, last_summary = ? WHERE workspace_id = ? AND codename = ?",
                    (status, last_summary, workspace_id, codename.lower()),
                )
            else:
                conn.execute(
                    "UPDATE agents SET status = ? WHERE workspace_id = ? AND codename = ?",
                    (status, workspace_id, codename.lower()),
                )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM agents WHERE workspace_id = ? AND codename = ?", (workspace_id, codename.lower())
            ).fetchone()
            conn.close()
            return self._row_to_agent(row) if row else None

    def record_heartbeat(
        self, codename: str, summary: str = "", workspace_id: str = "default"
    ) -> Optional[Dict[str, Any]]:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with _lock:
            conn = self._connect()
            conn.execute(
                "UPDATE agents SET last_heartbeat_at = ?, last_summary = ? WHERE workspace_id = ? AND codename = ?",
                (now, summary, workspace_id, codename.lower()),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM agents WHERE workspace_id = ? AND codename = ?", (workspace_id, codename.lower())
            ).fetchone()
            conn.close()
            return self._row_to_agent(row) if row else None

    def consume_budget(self, codename: str, units: int = 1, workspace_id: str = "default") -> bool:
        """Enforces daily interruption/action cap. Returns False if cap reached."""
        today = datetime.now().strftime("%Y-%m-%d")
        with _lock:
            conn = self._connect()
            row = conn.execute(
                "SELECT * FROM agents WHERE workspace_id = ? AND codename = ?", (workspace_id, codename.lower())
            ).fetchone()
            if not row:
                conn.close()
                return False
            actions_today = row["actions_today"] if row["actions_day"] == today else 0
            limit = row["daily_action_limit"]
            if actions_today + units > limit:
                conn.execute(
                    """
                    UPDATE agents
                    SET status = 'BUDGET_EXCEEDED', actions_today = ?, actions_day = ?,
                        last_summary = ?
                    WHERE workspace_id = ? AND codename = ?
                    """,
                    (actions_today, today, f"Paused until tomorrow ({actions_today}/{limit} daily limit)", workspace_id, codename.lower()),
                )
                conn.commit()
                conn.close()
                return False
            conn.execute(
                "UPDATE agents SET actions_today = ?, actions_day = ? WHERE workspace_id = ? AND codename = ?",
                (actions_today + units, today, workspace_id, codename.lower()),
            )
            conn.commit()
            conn.close()
            return True

    # ---------- Decision Cards ----------

    def create_decision(
        self,
        agent_codename: str,
        headline: str,
        hud_lines: List[str],
        full_detail: str = "",
        priority: str = "NORMAL",
        proposed_action_type: str = "APPROVE_ACTION",
        proposed_payload: Optional[Dict[str, Any]] = None,
        external_key: Optional[str] = None,
        action_verb: Optional[str] = None,
        action_mode: Optional[str] = None,
        workspace_id: str = "default",
    ) -> tuple[Dict[str, Any], bool]:
        """Creates a decision card (deduplicated by workspace_id + external_key). Returns (decision, created)."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        mode = (action_mode or "SAVE").upper()
        verb = (action_verb or ACTION_MODE_VERBS.get(mode, "Approve"))[:16]
        with _lock:
            conn = self._connect()
            if external_key:
                existing = conn.execute(
                    "SELECT * FROM decisions WHERE workspace_id = ? AND external_key = ?",
                    (workspace_id, external_key),
                ).fetchone()
                if existing:
                    conn.close()
                    return self._row_to_decision(existing), False

            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO decisions
                (workspace_id, external_key, agent_codename, priority, headline, hud_lines_json, full_detail,
                 proposed_action_type, action_verb, action_mode, proposed_payload_json, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
                """,
                (
                    workspace_id,
                    external_key,
                    agent_codename.lower(),
                    priority.upper(),
                    headline[:48],
                    json.dumps([line[:56] for line in hud_lines[:3]], ensure_ascii=False),
                    full_detail,
                    proposed_action_type,
                    verb,
                    mode,
                    json.dumps(proposed_payload or {}, ensure_ascii=False),
                    now,
                ),
            )
            decision_id = cur.lastrowid
            conn.commit()
            row = conn.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,)).fetchone()
            conn.close()
            return self._row_to_decision(row), True

    def get_decision(self, decision_id: int, workspace_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        if workspace_id:
            row = conn.execute(
                "SELECT * FROM decisions WHERE id = ? AND workspace_id = ?", (decision_id, workspace_id)
            ).fetchone()
        else:
            row = conn.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,)).fetchone()
        conn.close()
        return self._row_to_decision(row) if row else None

    def list_decisions(
        self, status: Optional[str] = None, limit: int = 30, workspace_id: str = "default"
    ) -> List[Dict[str, Any]]:
        conn = self._connect()
        if status:
            rows = conn.execute(
                """
                SELECT * FROM decisions WHERE workspace_id = ? AND status = ?
                ORDER BY CASE priority WHEN 'URGENT' THEN 0 WHEN 'HIGH' THEN 1 ELSE 2 END, id DESC
                LIMIT ?
                """,
                (workspace_id, status.upper(), limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM decisions WHERE workspace_id = ?
                ORDER BY CASE status WHEN 'PENDING_UNDO' THEN 0 WHEN 'PENDING' THEN 1 ELSE 2 END,
                         CASE priority WHEN 'URGENT' THEN 0 WHEN 'HIGH' THEN 1 ELSE 2 END,
                         id DESC
                LIMIT ?
                """,
                (workspace_id, limit),
            ).fetchall()
        conn.close()
        return [self._row_to_decision(r) for r in rows]

    def set_decision_telegram_id(self, decision_id: int, tg_message_id: int):
        with _lock:
            conn = self._connect()
            conn.execute(
                "UPDATE decisions SET telegram_message_id = ? WHERE id = ?",
                (tg_message_id, decision_id),
            )
            conn.commit()
            conn.close()

    def mark_decision_pending_undo(
        self, decision_id: int, via: str, undo_until_iso: str, note: str = ""
    ) -> Optional[Dict[str, Any]]:
        with _lock:
            conn = self._connect()
            conn.execute(
                """
                UPDATE decisions
                SET previous_status = status, status = 'PENDING_UNDO', resolved_via = ?,
                    resolution_note = ?, undo_until = ?
                WHERE id = ?
                """,
                (via, note, undo_until_iso, decision_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,)).fetchone()
            conn.close()
            return self._row_to_decision(row) if row else None

    def resolve_decision(
        self,
        decision_id: int,
        status: str,
        via: str,
        note: str = "",
    ) -> Optional[Dict[str, Any]]:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with _lock:
            conn = self._connect()
            conn.execute(
                """
                UPDATE decisions
                SET previous_status = status, status = ?, resolved_via = ?, resolution_note = ?,
                    undo_until = '', resolved_at = ?
                WHERE id = ?
                """,
                (status.upper(), via, note, now, decision_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,)).fetchone()
            conn.close()
            return self._row_to_decision(row) if row else None

    def reopen_decision(self, decision_id: int, note: str = "Undone by user") -> Optional[Dict[str, Any]]:
        with _lock:
            conn = self._connect()
            conn.execute(
                """
                UPDATE decisions
                SET status = 'PENDING', undo_until = '', resolution_note = ?, resolved_at = NULL
                WHERE id = ?
                """,
                (note, decision_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,)).fetchone()
            conn.close()
            return self._row_to_decision(row) if row else None

    def get_latest_undoable_decision(self, workspace_id: str = "default") -> Optional[Dict[str, Any]]:
        conn = self._connect()
        row = conn.execute(
            """
            SELECT * FROM decisions
            WHERE workspace_id = ? AND status IN ('PENDING_UNDO', 'REJECTED', 'APPROVED')
            ORDER BY CASE status WHEN 'PENDING_UNDO' THEN 0 ELSE 1 END, id DESC
            LIMIT 1
            """,
            (workspace_id,),
        ).fetchone()
        conn.close()
        return self._row_to_decision(row) if row else None

    # ---------- Artifacts (Real Drafts & Saved Briefs) ----------

    def create_artifact(
        self,
        agent_codename: str,
        kind: str,
        title: str,
        content: str,
        source_url: str = "",
        decision_id: Optional[int] = None,
        metadata: Optional[Dict[str, Any]] = None,
        status: str = "READY",
        workspace_id: str = "default",
    ) -> Dict[str, Any]:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with _lock:
            conn = self._connect()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO artifacts
                (workspace_id, decision_id, agent_codename, kind, title, content,
                 source_url, metadata_json, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    workspace_id,
                    decision_id,
                    agent_codename.lower(),
                    kind.upper(),
                    title[:160],
                    content,
                    source_url[:500],
                    json.dumps(metadata or {}, ensure_ascii=False),
                    status.upper(),
                    now,
                ),
            )
            aid = cur.lastrowid
            conn.commit()
            row = conn.execute("SELECT * FROM artifacts WHERE id = ?", (aid,)).fetchone()
            conn.close()
            return self._row_to_artifact(row)

    def list_artifacts(
        self, workspace_id: str = "default", kind: Optional[str] = None, limit: int = 40
    ) -> List[Dict[str, Any]]:
        conn = self._connect()
        if kind:
            rows = conn.execute(
                "SELECT * FROM artifacts WHERE workspace_id = ? AND kind = ? ORDER BY id DESC LIMIT ?",
                (workspace_id, kind.upper(), limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM artifacts WHERE workspace_id = ? ORDER BY id DESC LIMIT ?",
                (workspace_id, limit),
            ).fetchall()
        conn.close()
        return [self._row_to_artifact(r) for r in rows]

    def update_artifact(
        self, artifact_id: int, workspace_id: str = "default", status: Optional[str] = None, content: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        updates = {}
        if status is not None:
            updates["status"] = status.upper()
        if content is not None:
            updates["content"] = content
        if not updates:
            return None
        with _lock:
            conn = self._connect()
            clause = ", ".join(f"{k} = ?" for k in updates)
            conn.execute(
                f"UPDATE artifacts SET {clause} WHERE id = ? AND workspace_id = ?",
                (*updates.values(), artifact_id, workspace_id),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM artifacts WHERE id = ? AND workspace_id = ?", (artifact_id, workspace_id)
            ).fetchone()
            conn.close()
            return self._row_to_artifact(row) if row else None

    # ---------- Activity Log / Messages ----------

    def add_message(
        self,
        agent_codename: str,
        sender: str,
        content: str,
        channel: str = "SWARM",
        telegram_message_id: Optional[int] = None,
        workspace_id: str = "default",
    ) -> Dict[str, Any]:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with _lock:
            conn = self._connect()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO messages (workspace_id, agent_codename, sender, content, channel, telegram_message_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (workspace_id, agent_codename.lower(), sender, content, channel, telegram_message_id, now),
            )
            msg_id = cur.lastrowid
            conn.commit()
            row = conn.execute("SELECT * FROM messages WHERE id = ?", (msg_id,)).fetchone()
            conn.close()
            return dict(row)

    def list_messages(self, limit: int = 40, workspace_id: str = "default") -> List[Dict[str, Any]]:
        conn = self._connect()
        rows = conn.execute(
            "SELECT * FROM messages WHERE workspace_id = ? ORDER BY id DESC LIMIT ?",
            (workspace_id, limit),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    # ---------- User Profiles & Sessions ----------

    def _row_to_user(self, r: sqlite3.Row) -> Dict[str, Any]:
        d = dict(r)
        d["has_password"] = bool((d.pop("password_hash", "") or "").strip())
        return d

    def create_user(
        self,
        full_name: str,
        email: str,
        password_hash: str,
        role_title: str = "",
        bio_context: str = "",
        avatar_color: str = "#2563eb",
    ) -> Dict[str, Any]:
        """Creates a new user profile + brand-new clean-slate workspace (0 agents, onboarded=0)."""
        norm_email = (email or "").strip().lower()
        name = (full_name or "").strip()[:80]
        if not name:
            raise ValueError("Please enter your name.")
        if not norm_email or "@" not in norm_email:
            raise ValueError("Please enter a valid email address.")

        user_id = f"usr_{secrets.token_hex(6)}"
        workspace_id = f"ws_{secrets.token_hex(5)}"
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        palette = ["#2563eb", "#059669", "#7c3aed", "#d97706", "#db2777", "#0891b2"]
        color = avatar_color if re.fullmatch(r"#[0-9a-fA-F]{6}", avatar_color or "") else secrets.choice(palette)

        with _lock:
            conn = self._connect()
            existing = conn.execute("SELECT 1 FROM users WHERE email = ?", (norm_email,)).fetchone()
            if existing:
                conn.close()
                raise ValueError("An account with that email already exists. Try signing in instead.")

            # Create dedicated fresh workspace
            for _ in range(5):
                try:
                    conn.execute(
                        """
                        INSERT INTO workspaces
                        (workspace_id, display_name, pairing_code, webhook_token, onboarded, created_at)
                        VALUES (?, ?, ?, ?, 0, ?)
                        """,
                        (workspace_id, f"{name}'s Team"[:60], _gen_pairing_code(), secrets.token_urlsafe(18), now),
                    )
                    break
                except sqlite3.IntegrityError:
                    continue

            conn.execute(
                """
                INSERT INTO users
                (user_id, email, password_hash, full_name, role_title, bio_context, avatar_color,
                 workspace_id, created_at, last_login_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    norm_email,
                    password_hash,
                    name,
                    (role_title or "").strip()[:80],
                    (bio_context or "").strip()[:400],
                    color,
                    workspace_id,
                    now,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
            conn.close()
            return self._row_to_user(row)

    def get_user_with_hash_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        row = conn.execute("SELECT * FROM users WHERE email = ?", ((email or "").strip().lower(),)).fetchone()
        conn.close()
        return dict(row) if row else None

    def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        conn.close()
        return self._row_to_user(row) if row else None

    def get_user_by_workspace(self, workspace_id: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        row = conn.execute("SELECT * FROM users WHERE workspace_id = ?", (workspace_id,)).fetchone()
        conn.close()
        return self._row_to_user(row) if row else None

    def get_or_create_even_user(self, even_uid: str, full_name: str = "Even User") -> Dict[str, Any]:
        """Seamless zero-password account for Even Realities G2 WebView users."""
        uid_key = str(even_uid or "").strip()[:64]
        if not uid_key:
            raise ValueError("Missing Even user ID.")
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with _lock:
            conn = self._connect()
            row = conn.execute("SELECT * FROM users WHERE even_uid = ?", (uid_key,)).fetchone()
            if row:
                conn.execute("UPDATE users SET last_login_at = ? WHERE user_id = ?", (now, row["user_id"]))
                conn.commit()
                updated = conn.execute("SELECT * FROM users WHERE user_id = ?", (row["user_id"],)).fetchone()
                conn.close()
                return self._row_to_user(updated)

            user_id = f"usr_{secrets.token_hex(6)}"
            workspace_id = f"even_{re.sub(r'[^a-zA-Z0-9_-]', '', uid_key)[:32]}"
            name = (full_name or "Even User").strip()[:80] or "Even User"
            existing_ws = conn.execute("SELECT 1 FROM workspaces WHERE workspace_id = ?", (workspace_id,)).fetchone()
            if not existing_ws:
                conn.execute(
                    """
                    INSERT INTO workspaces
                    (workspace_id, display_name, pairing_code, webhook_token, onboarded, created_at)
                    VALUES (?, ?, ?, ?, 0, ?)
                    """,
                    (workspace_id, f"{name}'s Team"[:60], _gen_pairing_code(), secrets.token_urlsafe(18), now),
                )
            conn.execute(
                """
                INSERT INTO users
                (user_id, email, password_hash, full_name, role_title, bio_context, avatar_color,
                 even_uid, workspace_id, created_at, last_login_at)
                VALUES (?, NULL, '', ?, '', '', '#059669', ?, ?, ?, ?)
                """,
                (user_id, name, uid_key, workspace_id, now, now),
            )
            conn.commit()
            created = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
            conn.close()
            return self._row_to_user(created)

    def touch_user_login(self, user_id: str):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with _lock:
            conn = self._connect()
            conn.execute("UPDATE users SET last_login_at = ? WHERE user_id = ?", (now, user_id))
            conn.commit()
            conn.close()

    def create_session(self, user_id: str, workspace_id: str, token_hash: str, expires_at: str):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with _lock:
            conn = self._connect()
            conn.execute(
                "INSERT INTO sessions (token_hash, user_id, workspace_id, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
                (token_hash, user_id, workspace_id, expires_at, now),
            )
            conn.commit()
            conn.close()

    def get_session_user(self, token_hash: str) -> Optional[Dict[str, Any]]:
        if not token_hash:
            return None
        conn = self._connect()
        row = conn.execute(
            """
            SELECT u.*, s.expires_at FROM sessions s
            JOIN users u ON u.user_id = s.user_id
            WHERE s.token_hash = ?
            """,
            (token_hash,),
        ).fetchone()
        conn.close()
        if not row:
            return None
        try:
            if datetime.fromisoformat(row["expires_at"]) < datetime.now():
                self.revoke_session(token_hash)
                return None
        except Exception:
            pass
        d = dict(row)
        d.pop("expires_at", None)
        d["has_password"] = bool((d.pop("password_hash", "") or "").strip())
        return d

    def revoke_session(self, token_hash: str):
        if not token_hash:
            return
        with _lock:
            conn = self._connect()
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            conn.commit()
            conn.close()

    def update_user_profile(
        self,
        user_id: str,
        full_name: Optional[str] = None,
        role_title: Optional[str] = None,
        bio_context: Optional[str] = None,
        avatar_color: Optional[str] = None,
        password_hash: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        updates: Dict[str, Any] = {}
        if full_name is not None and full_name.strip():
            updates["full_name"] = full_name.strip()[:80]
        if role_title is not None:
            updates["role_title"] = role_title.strip()[:80]
        if bio_context is not None:
            updates["bio_context"] = bio_context.strip()[:400]
        if avatar_color is not None and re.fullmatch(r"#[0-9a-fA-F]{6}", avatar_color.strip()):
            updates["avatar_color"] = avatar_color.strip()
        if password_hash is not None:
            updates["password_hash"] = password_hash
        if not updates:
            return self.get_user(user_id)
        with _lock:
            conn = self._connect()
            clause = ", ".join(f"{k} = ?" for k in updates)
            conn.execute(f"UPDATE users SET {clause} WHERE user_id = ?", (*updates.values(), user_id))
            if "full_name" in updates:
                u = conn.execute("SELECT workspace_id FROM users WHERE user_id = ?", (user_id,)).fetchone()
                if u:
                    conn.execute(
                        "UPDATE workspaces SET display_name = ? WHERE workspace_id = ?",
                        (f"{updates['full_name']}'s Team"[:60], u["workspace_id"]),
                    )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
            conn.close()
            return self._row_to_user(row) if row else None

    def reset_workspace_clean(self, workspace_id: str) -> Dict[str, Any]:
        """Wipes all agents, decisions, artifacts, and messages in a workspace back to a fresh setup state."""
        with _lock:
            conn = self._connect()
            conn.execute("DELETE FROM agents WHERE workspace_id = ?", (workspace_id,))
            conn.execute("DELETE FROM decisions WHERE workspace_id = ?", (workspace_id,))
            conn.execute("DELETE FROM artifacts WHERE workspace_id = ?", (workspace_id,))
            conn.execute("DELETE FROM messages WHERE workspace_id = ?", (workspace_id,))
            conn.execute(
                """
                UPDATE workspaces
                SET onboarded = 0, focus_mode = 0, snooze_until = ''
                WHERE workspace_id = ?
                """,
                (workspace_id,),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (workspace_id,)).fetchone()
            conn.close()
            return self._row_to_workspace(row)

    def delete_user_account(self, user_id: str) -> bool:
        """Permanently deletes a user profile, all active sessions, and their entire workspace."""
        with _lock:
            conn = self._connect()
            row = conn.execute("SELECT workspace_id FROM users WHERE user_id = ?", (user_id,)).fetchone()
            if not row:
                conn.close()
                return False
            ws_id = row["workspace_id"]
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM agents WHERE workspace_id = ?", (ws_id,))
            conn.execute("DELETE FROM decisions WHERE workspace_id = ?", (ws_id,))
            conn.execute("DELETE FROM artifacts WHERE workspace_id = ?", (ws_id,))
            conn.execute("DELETE FROM messages WHERE workspace_id = ?", (ws_id,))
            conn.execute("DELETE FROM workspaces WHERE workspace_id = ?", (ws_id,))
            conn.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
            conn.commit()
            conn.close()
            return True
