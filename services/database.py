"""
Database service — PostgreSQL via psycopg2.
Handle koneksi, query, dan semua operasi DB.
"""

import os
import psycopg2
import psycopg2.extras
from datetime import datetime, date
from dotenv import load_dotenv

load_dotenv()

_DB_CONFIG = {
    "host":     os.getenv("DB_HOST", "localhost"),
    "port":     int(os.getenv("DB_PORT", "5432")),
    "dbname":   os.getenv("DB_NAME", "maikel_bot"),
    "user":     os.getenv("DB_USER", "maikel"),
    "password": os.getenv("DB_PASSWORD", "maikel123"),
}


def get_conn():
    return psycopg2.connect(**_DB_CONFIG)


def _serialize(row: dict) -> dict:
    """Convert datetime fields ke string agar JSON serializable."""
    result = {}
    for k, v in row.items():
        if isinstance(v, (datetime, date)):
            result[k] = v.isoformat()
        else:
            result[k] = v
    return result


def _execute(sql: str, params=None, fetch: str = None):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            if fetch == "one":
                row = cur.fetchone()
                return _serialize(dict(row)) if row else None
            elif fetch == "all":
                rows = cur.fetchall()
                return [_serialize(dict(r)) for r in rows] if rows else []
            conn.commit()
            return None


# ── Chat History ──────────────────────────────────────────

def save_message(session_id: str, role: str, content: str, module: str = None):
    _execute(
        "INSERT INTO chat_history (session_id, role, content, module) VALUES (%s, %s, %s, %s)",
        (session_id, role, content, module),
    )


def load_history(session_id: str, limit: int = 20, module: str = None) -> list:
    """
    Load chat history untuk session tertentu.
    Jika module diisi, hanya ambil history dengan module tersebut.
    """
    if module:
        rows = _execute(
            """
            SELECT role, content, created_at FROM chat_history
            WHERE session_id = %s AND module = %s
            ORDER BY created_at DESC LIMIT %s
            """,
            (session_id, module, limit),
            fetch="all",
        )
    else:
        rows = _execute(
            """
            SELECT role, content, created_at FROM chat_history
            WHERE session_id = %s
            ORDER BY created_at DESC LIMIT %s
            """,
            (session_id, limit),
            fetch="all",
        )

    if not rows:
        return []
    return [{"role": r["role"], "content": r["content"], "timestamp": r["created_at"]}
            for r in reversed(rows)]


def clear_history(session_id: str, module: str = None):
    """
    Hapus history untuk session tertentu.
    Jika module diisi, hanya hapus history dengan module tersebut.
    """
    if module:
        _execute(
            "DELETE FROM chat_history WHERE session_id = %s AND module = %s",
            (session_id, module),
        )
    else:
        _execute(
            "DELETE FROM chat_history WHERE session_id = %s",
            (session_id,),
        )


# ── Auth Log ──────────────────────────────────────────────

def log_auth(session_id: str, event: str, detail: str = "", ip: str = ""):
    _execute(
        "INSERT INTO auth_log (session_id, event, detail, ip_address) VALUES (%s, %s, %s, %s)",
        (session_id, event, detail, ip),
    )


def get_auth_logs(limit: int = 20) -> list:
    rows = _execute(
        "SELECT session_id, event, detail, created_at FROM auth_log ORDER BY created_at DESC LIMIT %s",
        (limit,), fetch="all",
    )
    return rows if rows else []


# ── Session Management ────────────────────────────────────

def get_or_create_session(session_id: str) -> dict:
    row = _execute("SELECT * FROM sessions WHERE session_id = %s", (session_id,), fetch="one")
    if row:
        return row
    _execute(
        "INSERT INTO sessions (session_id, authenticated, login_attempts) VALUES (%s, false, 0)",
        (session_id,),
    )
    return get_or_create_session(session_id)


def update_session(session_id: str, **kwargs):
    allowed = {"authenticated", "login_attempts", "locked_until", "user_id"}
    fields  = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return
    set_clause = ", ".join(f"{k} = %s" for k in fields)
    _execute(
        f"UPDATE sessions SET {set_clause}, updated_at = NOW() WHERE session_id = %s",
        list(fields.values()) + [session_id],
    )


# ── User Management ───────────────────────────────────────

def get_user(username: str) -> dict:
    return _execute("SELECT * FROM users WHERE username = %s", (username,), fetch="one")


def list_users() -> list:
    rows = _execute(
        "SELECT id, username, display_name, role, is_active, created_at, last_seen FROM users ORDER BY id",
        fetch="all",
    )
    return rows if rows else []


# ── Health check ──────────────────────────────────────────

def ping() -> bool:
    try:
        _execute("SELECT 1")
        return True
    except Exception:
        return False