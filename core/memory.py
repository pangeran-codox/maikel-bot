"""
Memory module — abstraksi storage percakapan.
Backend: PostgreSQL (primary) dengan fallback ke JSON.
"""

import json
import os
from datetime import datetime
from config.settings import MEMORY_BACKEND, MEMORY_DIR, MAX_HISTORY_MESSAGES


# ── PostgreSQL backend ────────────────────────────────────
def _use_db() -> bool:
    return MEMORY_BACKEND == "postgres"


def _db():
    from services.database import save_message, load_history, clear_history, log_auth, get_auth_logs
    return save_message, load_history, clear_history


# ── JSON backend (fallback) ───────────────────────────────
def _get_path(session_id: str) -> str:
    os.makedirs(MEMORY_DIR, exist_ok=True)
    return os.path.join(MEMORY_DIR, f"{session_id}.json")


def _json_load(session_id: str) -> list:
    path = _get_path(session_id)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def _json_save(session_id: str, history: list):
    path = _get_path(session_id)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


# ── Public API ────────────────────────────────────────────
def load(session_id: str) -> list:
    """Load conversation history."""
    if _use_db():
        try:
            from services.database import load_history
            return load_history(session_id, limit=MAX_HISTORY_MESSAGES)
        except Exception as e:
            print(f"[memory] DB error, fallback JSON: {e}")
    return _json_load(session_id)


def save(session_id: str, history: list):
    """Save full history (JSON mode only)."""
    if not _use_db():
        if len(history) > MAX_HISTORY_MESSAGES:
            history = history[-MAX_HISTORY_MESSAGES:]
        _json_save(session_id, history)


def append(session_id: str, role: str, content: str, module: str = None) -> list:
    """Tambah satu pesan ke history."""
    if _use_db():
        try:
            from services.database import save_message
            save_message(session_id, role, content, module)
            return load(session_id)
        except Exception as e:
            print(f"[memory] DB error, fallback JSON: {e}")

    # JSON fallback
    history = _json_load(session_id)
    history.append({
        "role":      role,
        "content":   content,
        "timestamp": datetime.now().isoformat(),
    })
    if len(history) > MAX_HISTORY_MESSAGES:
        history = history[-MAX_HISTORY_MESSAGES:]
    _json_save(session_id, history)
    return history


def clear(session_id: str):
    """Hapus semua history session."""
    if _use_db():
        try:
            from services.database import clear_history
            clear_history(session_id)
            return
        except Exception as e:
            print(f"[memory] DB error, fallback JSON: {e}")

    path = _get_path(session_id)
    if os.path.exists(path):
        os.remove(path)


def to_api_format(history: list) -> list:
    """Convert history ke format API (hanya role & content)."""
    return [
        {"role": m["role"], "content": m["content"]}
        for m in history
        if m["role"] in ("user", "assistant")
    ]


def list_sessions() -> list:
    """List semua session."""
    if _use_db():
        try:
            from services.database import _execute
            rows = _execute(
                "SELECT DISTINCT session_id FROM chat_history ORDER BY session_id",
                fetch="all"
            )
            return [r["session_id"] for r in rows] if rows else []
        except Exception:
            pass
    if not os.path.exists(MEMORY_DIR):
        return []
    return [f.replace(".json", "") for f in os.listdir(MEMORY_DIR) if f.endswith(".json")]