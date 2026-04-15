"""
Auth module — proteksi akses data Mikrotik.
Log autentikasi disimpan ke PostgreSQL.
"""

import hashlib
from datetime import datetime, timedelta
from dotenv import load_dotenv
import os

load_dotenv()

_BOT_PASSWORD    = os.getenv("BOT_PASSWORD", "admin123")
_MAX_ATTEMPTS    = int(os.getenv("AUTH_MAX_ATTEMPTS", "3"))
_LOCKOUT_MINUTES = int(os.getenv("AUTH_LOCKOUT_MINUTES", "5"))

# In-memory session store
_sessions: dict = {}


def _hash(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def _log(session_id: str, event: str, detail: str = ""):
    """Log ke PostgreSQL, fallback ke console kalau DB error."""
    try:
        from services.database import log_auth
        log_auth(session_id, event, detail)
    except Exception as e:
        print(f"[auth] Log error: {e} | {event} {detail}")


def _get_session(session_id: str) -> dict:
    if session_id not in _sessions:
        _sessions[session_id] = {
            "authenticated": False,
            "attempts":      0,
            "locked_until":  None,
        }
    return _sessions[session_id]


def is_authenticated(session_id: str) -> bool:
    return _get_session(session_id)["authenticated"]


def is_locked(session_id: str) -> bool:
    session = _get_session(session_id)
    if not session["locked_until"]:
        return False
    if datetime.now() < session["locked_until"]:
        return True
    session["locked_until"] = None
    session["attempts"]     = 0
    return False


def remaining_lockout(session_id: str) -> int:
    session = _get_session(session_id)
    if not session["locked_until"]:
        return 0
    remaining = (session["locked_until"] - datetime.now()).total_seconds()
    return max(0, int(remaining))


def authenticate(session_id: str, password_input: str) -> dict:
    if is_locked(session_id):
        sisa = remaining_lockout(session_id)
        _log(session_id, "BLOCKED", f"Masih terkunci {sisa} detik")
        return {
            "success": False,
            "locked":  True,
            "message": f"⛔ Akses dikunci. Coba lagi dalam {sisa} detik.",
        }

    session = _get_session(session_id)

    if _hash(password_input.strip()) == _hash(_BOT_PASSWORD):
        session["authenticated"] = True
        session["attempts"]      = 0
        session["locked_until"]  = None
        _log(session_id, "LOGIN_SUCCESS")
        return {
            "success": True,
            "locked":  False,
            "message": "✅ Password benar! Silakan ulangi pertanyaanmu.",
        }
    else:
        session["attempts"] += 1
        attempts_left = _MAX_ATTEMPTS - session["attempts"]
        _log(session_id, "LOGIN_FAILED", f"Percobaan ke-{session['attempts']}")

        if session["attempts"] >= _MAX_ATTEMPTS:
            session["locked_until"] = datetime.now() + timedelta(minutes=_LOCKOUT_MINUTES)
            _log(session_id, "LOCKED", f"Dikunci {_LOCKOUT_MINUTES} menit")
            return {
                "success": False,
                "locked":  True,
                "message": f"⛔ Password salah 3x. Akses dikunci {_LOCKOUT_MINUTES} menit.",
            }

        return {
            "success": False,
            "locked":  False,
            "message": f"❌ Password salah. Sisa percobaan: {attempts_left}x.",
        }


def logout(session_id: str):
    if session_id in _sessions:
        _sessions[session_id]["authenticated"] = False
    _log(session_id, "LOGOUT")


def get_auth_logs(limit: int = 20) -> list:
    """Ambil log dari PostgreSQL."""
    try:
        from services.database import get_auth_logs as db_logs
        return db_logs(limit)
    except Exception:
        return []