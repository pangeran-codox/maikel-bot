"""
Router Manager — kelola daftar Mikrotik dari PostgreSQL.
Support: list, get, add, update, delete, switch aktif.
"""

from services.database import _execute


# ── CRUD Router ───────────────────────────────────────────
def get_all_routers(active_only: bool = True) -> list:
    """Ambil semua router dari database."""
    sql = """
        SELECT id, name, host, port, username, password,
               location, description, is_active, type,
               NULLIF(BTRIM(public_ip), '') AS public_ip,
               NULLIF(BTRIM(public_ip2), '') AS public_ip2
        FROM routers
    """
    if active_only:
        sql += " WHERE is_active = true"
    sql += " ORDER BY id"
    rows = _execute(sql, fetch="all")
    return [dict(r) for r in rows] if rows else []


def get_router(name: str) -> dict:
    """Ambil satu router by name."""
    row = _execute(
        """
        SELECT id, name, host, port, username, password,
               location, description, is_active, type,
               NULLIF(BTRIM(public_ip), '') AS public_ip,
               NULLIF(BTRIM(public_ip2), '') AS public_ip2
        FROM routers WHERE name = %s AND is_active = true
        """,
        (name,), fetch="one"
    )
    return dict(row) if row else None


def add_router(name: str, host: str, port: int, username: str,
               password: str, location: str = "", description: str = "",
               public_ip: str = "", public_ip2: str = "") -> dict:
    """Tambah router baru."""
    _execute(
        """
        INSERT INTO routers (name, host, port, username, password, location, description, public_ip, public_ip2)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (name, host, port, username, password, location, description, public_ip, public_ip2)
    )
    return get_router(name)


def update_router(name: str, **kwargs) -> dict:
    """Update field router."""
    allowed = {"host", "port", "username", "password", "location", "description",
               "is_active", "public_ip", "public_ip2"}
    fields  = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return get_router(name)
    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values     = list(fields.values()) + [name]
    _execute(
        f"UPDATE routers SET {set_clause}, updated_at = NOW() WHERE name = %s",
        values
    )
    return get_router(name)


def delete_router(name: str) -> bool:
    """Soft delete router (set is_active = false)."""
    _execute(
        "UPDATE routers SET is_active = false WHERE name = %s",
        (name,)
    )
    return True


# ── Session Router (switch aktif) ─────────────────────────
def get_active_router(session_id: str) -> str | None:
    """Ambil router yang sedang aktif untuk session ini. None = semua."""
    row = _execute(
        "SELECT active_router FROM session_router WHERE session_id = %s",
        (session_id,), fetch="one"
    )
    return row["active_router"] if row else None


def set_active_router(session_id: str, router_name: str | None):
    """Set router aktif untuk session. None = semua router."""
    _execute(
        """
        INSERT INTO session_router (session_id, active_router, updated_at)
        VALUES (%s, %s, NOW())
        ON CONFLICT (session_id) DO UPDATE
        SET active_router = EXCLUDED.active_router, updated_at = NOW()
        """,
        (session_id, router_name)
    )


def clear_active_router(session_id: str):
    """Reset ke mode semua router."""
    set_active_router(session_id, None)


# ── Koneksi test ──────────────────────────────────────────
def test_router_connection(name: str) -> dict:
    """Test koneksi ke router."""
    router = get_router(name)
    if not router:
        return {"success": False, "error": f"Router '{name}' tidak ditemukan"}

    try:
        from services.mikrotik_api import MikrotikAPI
        with MikrotikAPI(
            host=router["host"],
            port=router["port"],
            username=router["username"],
            password=router["password"],
            timeout=5,
        ) as api:
            data   = api.query("/system/resource/print")
            uptime = data[0].get("uptime", "-") if data else "-"
        return {"success": True, "uptime": uptime, "router": name}
    except Exception as e:
        return {"success": False, "error": str(e), "router": name}
