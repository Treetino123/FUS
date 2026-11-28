"""SQLite WAL storage for Paperclip-style Org State (agents, decisions, messages)."""
import json
import os
import sqlite3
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
        "status": "ACTIVE",
        "heartbeat_sec": 30,
        "daily_action_limit": 100,
        "config": {"auto_draft_replies": True},
    },
    {
        "codename": "pulse",
        "display_name": "Pulse",
        "role": "Treasury & Crypto Plugin (Optional)",
        "track": "Crypto & DeFi",
        "status": "PAUSED",
        "heartbeat_sec": 300,
        "daily_action_limit": 30,
        "config": {"coins": ["bitcoin", "ethereum", "solana", "mantle"], "alert_pct": 5.0},
    },
    {
        "codename": "ticker",
        "display_name": "Ticker",
        "role": "Energy Equities Plugin (Optional)",
        "track": "Exchanges & Stocks",
        "status": "PAUSED",
        "heartbeat_sec": 600,
        "daily_action_limit": 25,
        "config": {"symbols": ["ENPH", "FSLR", "TSLA", "SPY"]},
    },
    {
        "codename": "wire",
        "display_name": "Wire",
        "role": "News & Intel Briefing Editor",
        "track": "Messaging & News",
        "status": "ACTIVE",
        "heartbeat_sec": 600,
        "daily_action_limit": 30,
        "config": {"topics": ["EU solar energy", "AI agents"]},
    },
]


class SwarmStore:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or os.getenv("SWARM_DB_PATH", DEFAULT_SWARM_DB)
        self.init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    def init_db(self):
        with _lock:
            conn = self._connect()
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS agents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    codename TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    track TEXT NOT NULL,
                    status TEXT DEFAULT 'ACTIVE',
                    heartbeat_sec INTEGER DEFAULT 300,
                    daily_action_limit INTEGER DEFAULT 25,
                    actions_today INTEGER DEFAULT 0,
                    actions_day TEXT DEFAULT '',
                    last_heartbeat_at TEXT,
                    last_summary TEXT DEFAULT '',
                    config_json TEXT DEFAULT '{}'
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS decisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    external_key TEXT UNIQUE,
                    agent_codename TEXT NOT NULL,
                    priority TEXT DEFAULT 'NORMAL',
                    headline TEXT NOT NULL,
                    hud_lines_json TEXT DEFAULT '[]',
                    full_detail TEXT DEFAULT '',
                    proposed_action_type TEXT DEFAULT 'APPROVE_ACTION',
                    proposed_payload_json TEXT DEFAULT '{}',
                    status TEXT DEFAULT 'PENDING',
                    telegram_message_id INTEGER,
                    resolved_via TEXT DEFAULT '',
                    resolution_note TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    resolved_at TEXT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    agent_codename TEXT NOT NULL,
                    sender TEXT NOT NULL,
                    content TEXT NOT NULL,
                    channel TEXT DEFAULT 'SWARM',
                    telegram_message_id INTEGER,
                    created_at TEXT NOT NULL
                )
            """)
            cur.execute("CREATE INDEX IF NOT EXISTS idx_decisions_status ON decisions(status)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_decisions_agent ON decisions(agent_codename)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created_at)")

            today = datetime.now().strftime("%Y-%m-%d")
            for ag in DEFAULT_AGENTS:
                cur.execute(
                    """
                    INSERT OR IGNORE INTO agents
                    (codename, display_name, role, track, status, heartbeat_sec, daily_action_limit, actions_today, actions_day, config_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        ag["codename"],
                        ag["display_name"],
                        ag["role"],
                        ag["track"],
                        ag["status"],
                        ag["heartbeat_sec"],
                        ag["daily_action_limit"],
                        today,
                        json.dumps(ag["config"], ensure_ascii=False),
                    ),
                )
            conn.commit()
            conn.close()

    def _row_to_agent(self, r: sqlite3.Row) -> Dict[str, Any]:
        d = dict(r)
        d["config"] = json.loads(d.pop("config_json", "{}") or "{}")
        return d

    def _row_to_decision(self, r: sqlite3.Row) -> Dict[str, Any]:
        d = dict(r)
        d["hud_lines"] = json.loads(d.pop("hud_lines_json", "[]") or "[]")
        d["proposed_payload"] = json.loads(d.pop("proposed_payload_json", "{}") or "{}")
        return d

    def list_agents(self) -> List[Dict[str, Any]]:
        conn = self._connect()
        rows = conn.execute("SELECT * FROM agents ORDER BY id ASC").fetchall()
        conn.close()
        return [self._row_to_agent(r) for r in rows]

    def get_agent(self, codename: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        row = conn.execute("SELECT * FROM agents WHERE codename = ?", (codename.lower(),)).fetchone()
        conn.close()
        return self._row_to_agent(row) if row else None

    def set_agent_status(self, codename: str, status: str, last_summary: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with _lock:
            conn = self._connect()
            if last_summary is not None:
                conn.execute(
                    "UPDATE agents SET status = ?, last_summary = ? WHERE codename = ?",
                    (status, last_summary, codename.lower()),
                )
            else:
                conn.execute(
                    "UPDATE agents SET status = ? WHERE codename = ?",
                    (status, codename.lower()),
                )
            conn.commit()
            row = conn.execute("SELECT * FROM agents WHERE codename = ?", (codename.lower(),)).fetchone()
            conn.close()
            return self._row_to_agent(row) if row else None

    def record_heartbeat(self, codename: str, summary: str = "") -> Optional[Dict[str, Any]]:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with _lock:
            conn = self._connect()
            conn.execute(
                "UPDATE agents SET last_heartbeat_at = ?, last_summary = ? WHERE codename = ?",
                (now, summary, codename.lower()),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM agents WHERE codename = ?", (codename.lower(),)).fetchone()
            conn.close()
            return self._row_to_agent(row) if row else None

    def consume_budget(self, codename: str, units: int = 1) -> bool:
        """Enforces Paperclip daily action budget. Returns False if budget exceeded."""
        today = datetime.now().strftime("%Y-%m-%d")
        with _lock:
            conn = self._connect()
            row = conn.execute("SELECT * FROM agents WHERE codename = ?", (codename.lower(),)).fetchone()
            if not row:
                conn.close()
                return False
            actions_today = row["actions_today"] if row["actions_day"] == today else 0
            limit = row["daily_action_limit"]
            if actions_today + units > limit:
                conn.execute(
                    "UPDATE agents SET status = 'BUDGET_EXCEEDED', actions_today = ?, actions_day = ? WHERE codename = ?",
                    (actions_today, today, codename.lower()),
                )
                conn.commit()
                conn.close()
                return False
            conn.execute(
                "UPDATE agents SET actions_today = ?, actions_day = ? WHERE codename = ?",
                (actions_today + units, today, codename.lower()),
            )
            conn.commit()
            conn.close()
            return True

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
    ) -> tuple[Dict[str, Any], bool]:
        """Creates a decision card (deduplicated by external_key). Returns (decision, created)."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with _lock:
            conn = self._connect()
            if external_key:
                existing = conn.execute(
                    "SELECT * FROM decisions WHERE external_key = ?", (external_key,)
                ).fetchone()
                if existing:
                    conn.close()
                    return self._row_to_decision(existing), False

            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO decisions
                (external_key, agent_codename, priority, headline, hud_lines_json, full_detail,
                 proposed_action_type, proposed_payload_json, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
                """,
                (
                    external_key,
                    agent_codename.lower(),
                    priority.upper(),
                    headline[:48],
                    json.dumps([line[:52] for line in hud_lines[:3]], ensure_ascii=False),
                    full_detail,
                    proposed_action_type,
                    json.dumps(proposed_payload or {}, ensure_ascii=False),
                    now,
                ),
            )
            decision_id = cur.lastrowid
            conn.commit()
            row = conn.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,)).fetchone()
            conn.close()
            return self._row_to_decision(row), True

    def get_decision(self, decision_id: int) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        row = conn.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,)).fetchone()
        conn.close()
        return self._row_to_decision(row) if row else None

    def list_decisions(self, status: Optional[str] = None, limit: int = 30) -> List[Dict[str, Any]]:
        conn = self._connect()
        if status:
            rows = conn.execute(
                """
                SELECT * FROM decisions WHERE status = ?
                ORDER BY CASE priority WHEN 'URGENT' THEN 0 WHEN 'HIGH' THEN 1 ELSE 2 END, id DESC
                LIMIT ?
                """,
                (status.upper(), limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM decisions
                ORDER BY CASE status WHEN 'PENDING' THEN 0 ELSE 1 END,
                         CASE priority WHEN 'URGENT' THEN 0 WHEN 'HIGH' THEN 1 ELSE 2 END,
                         id DESC
                LIMIT ?
                """,
                (limit,),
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
                SET status = ?, resolved_via = ?, resolution_note = ?, resolved_at = ?
                WHERE id = ?
                """,
                (status.upper(), via, note, now, decision_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,)).fetchone()
            conn.close()
            return self._row_to_decision(row) if row else None

    def add_message(
        self,
        agent_codename: str,
        sender: str,
        content: str,
        channel: str = "SWARM",
        telegram_message_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with _lock:
            conn = self._connect()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO messages (agent_codename, sender, content, channel, telegram_message_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (agent_codename.lower(), sender, content, channel, telegram_message_id, now),
            )
            msg_id = cur.lastrowid
            conn.commit()
            row = conn.execute("SELECT * FROM messages WHERE id = ?", (msg_id,)).fetchone()
            conn.close()
            return dict(row)

    def list_messages(self, limit: int = 40) -> List[Dict[str, Any]]:
        conn = self._connect()
        rows = conn.execute("SELECT * FROM messages ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]
