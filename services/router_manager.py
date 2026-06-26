"""
Router Manager — kelola daftar Mikrotik dari PostgreSQL.

ip_type:
  none   → tidak ada IP publik
  single → 1 IP publik, 1 ISP
  subnet → 1 ISP, banyak IP satu subnet
  dual   → 2 ISP berbeda

monitor_mode:
  active  → bot polling saja
  passive → tunggu Netwatch saja
  both    → polling + terima Netwatch
"""

from services.database import _execute


def get_all_routers(active_only: bool = True) -> list:
    sql = """
        SELECT id, name, host, port, username, password,
               location, description, is_active, type,
               public_ip, public_ip2, monitor_mode,
               ip_type, isp1_name, isp2_name
        FROM routers
    """
    if active_only:
        sql += " WHERE is_active = true"
    sql += " ORDER BY id"
    rows = _execute(sql, fetch="all")
    return [dict(r) for r in rows] if rows else []


def get_router(name: str) -> dict:
    row = _execute(
        """
        SELECT id, name, host, port, username, password,
               location, description, is_active, type,
               public_ip, public_ip2, monitor_mode,
               ip_type, isp1_name, isp2_name
        FROM routers WHERE name = %s AND is_active = true
        """,
        (name,), fetch="one"
    )
    return dict(row) if row else None


def add_router(name: str, host: str, port: int, username: str,
               password: str, location: str = "", description: str = "",
               public_ip: str = None, public_ip2: str = None,
               monitor_mode: str = "both", ip_type: str = "none",
               isp1_name: str = None, isp2_name: str = None) -> dict:
    _execute(
        """
        INSERT INTO routers (name, host, port, username, password,
                             location, description, public_ip, public_ip2,
                             monitor_mode, ip_type, isp1_name, isp2_name)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (name, host, port, username, password,
         location, description, public_ip, public_ip2,
         monitor_mode, ip_type, isp1_name, isp2_name)
    )
    return get_router(name)


def update_router(name: str, **kwargs) -> dict:
    allowed = {"host", "port", "username", "password", "location", "description",
               "is_active", "public_ip", "public_ip2", "monitor_mode",
               "ip_type", "isp1_name", "isp2_name"}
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
    _execute("UPDATE routers SET is_active = false WHERE name = %s", (name,))
    return True


def get_active_router(session_id: str) -> str | None:
    row = _execute(
        "SELECT active_router FROM session_router WHERE session_id = %s",
        (session_id,), fetch="one"
    )
    return row["active_router"] if row else None


def set_active_router(session_id: str, router_name: str | None):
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
    set_active_router(session_id, None)


def test_router_connection(name: str) -> dict:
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