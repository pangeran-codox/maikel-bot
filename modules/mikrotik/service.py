"""
Mikrotik monitoring service — support multi-router.
"""

from services.mikrotik_api import MikrotikAPI


def _get_client(router: dict) -> MikrotikAPI:
    """Buat client dari dict router."""
    return MikrotikAPI(
        host=router["host"],
        port=router["port"],
        username=router["username"],
        password=router["password"],
        timeout=router.get("timeout", 10),
    )


def _get_default_router() -> dict:
    """
    Ambil router pertama (by id) dari database sebagai default.
    Fallback ke env hanya kalau DB benar-benar kosong/error.
    """
    try:
        from services.router_manager import get_all_routers
        routers = get_all_routers(active_only=True)
        if routers:
            return routers[0]
    except Exception as e:
        print(f"[service] Warning: gagal ambil router dari DB: {e}")

    # Fallback ke env — hanya kalau DB kosong/tidak tersedia
    from modules.mikrotik.config import (
        MIKROTIK_HOST, MIKROTIK_PORT,
        MIKROTIK_USER, MIKROTIK_PASSWORD,
        MIKROTIK_TIMEOUT,
    )
    print("[service] WARNING: pakai config .env sebagai fallback router")
    return {
        "name":     "main",
        "host":     MIKROTIK_HOST,
        "port":     MIKROTIK_PORT,
        "username": MIKROTIK_USER,
        "password": MIKROTIK_PASSWORD,
        "timeout":  MIKROTIK_TIMEOUT,
    }


def _resolve_router(router_name: str = None) -> dict:
    """
    Resolve router dari DB berdasarkan nama.
    Kalau nama tidak diberikan, ambil router default (pertama di DB).
    """
    if router_name:
        try:
            from services.router_manager import get_router
            router = get_router(router_name)
            if router:
                return router
            print(f"[service] Router '{router_name}' tidak ditemukan di DB, pakai default")
        except Exception as e:
            print(f"[service] Warning: gagal ambil router '{router_name}': {e}")
    return _get_default_router()


# ── Single Router Queries ─────────────────────────────────
def _bytes_to_human(bps: int) -> str:
    if bps >= 1_000_000:
        return f"{bps / 1_000_000:.2f} Mbps"
    elif bps >= 1_000:
        return f"{bps / 1_000:.1f} Kbps"
    return f"{bps} bps"


def get_resource(router_name: str = None) -> dict:
    router = _resolve_router(router_name)
    with _get_client(router) as api:
        data = api.query("/system/resource/print")
    if not data:
        return {}
    r         = data[0]
    total_mem = int(r.get("total-memory", 0))
    free_mem  = int(r.get("free-memory", 0))
    used_mem  = total_mem - free_mem
    total_hdd = int(r.get("total-hdd-space", 0))
    free_hdd  = int(r.get("free-hdd-space", 0))
    return {
        "router":        router["name"],
        "uptime":        r.get("uptime", "-"),
        "cpu_load":      r.get("cpu-load", "0") + "%",
        "cpu_count":     r.get("cpu-count", "1"),
        "cpu_frequency": r.get("cpu-frequency", "-") + " MHz",
        "ram_total_mb":  round(total_mem / 1024 / 1024, 1),
        "ram_used_mb":   round(used_mem / 1024 / 1024, 1),
        "ram_free_mb":   round(free_mem / 1024 / 1024, 1),
        "ram_pct":       round((used_mem / total_mem) * 100, 1) if total_mem else 0,
        "storage_total": round(total_hdd / 1024 / 1024, 1),
        "storage_free":  round(free_hdd / 1024 / 1024, 1),
        "board_name":    r.get("board-name", "-"),
        "ros_version":   r.get("version", "-"),
        "architecture":  r.get("architecture-name", "-"),
    }


def get_interfaces(router_name: str = None) -> list:
    router = _resolve_router(router_name)
    with _get_client(router) as api:
        ifaces = api.query("/interface/print")

    result = []
    for iface in ifaces:
        name        = iface.get("name", "")
        is_running  = iface.get("running", "false") == "true"
        is_disabled = iface.get("disabled", "false") == "true"
        tx_bps = rx_bps = 0

        if is_running and not is_disabled:
            try:
                with _get_client(router) as api:
                    traffic = api.query("/interface/monitor-traffic",
                                        [f"=interface={name}", "=once="])
                if traffic:
                    tx_bps = int(traffic[0].get("tx-bits-per-second", 0))
                    rx_bps = int(traffic[0].get("rx-bits-per-second", 0))
            except Exception:
                pass

        result.append({
            "router":   router["name"],
            "name":     name,
            "type":     iface.get("type", "-"),
            "running":  is_running,
            "disabled": is_disabled,
            "comment":  iface.get("comment", ""),
            "mac":      iface.get("mac-address", "-"),
            "tx":       _bytes_to_human(tx_bps),
            "rx":       _bytes_to_human(rx_bps),
        })
    return result


def get_pppoe_active(router_name: str = None) -> list:
    router = _resolve_router(router_name)
    with _get_client(router) as api:
        data = api.query("/ppp/active/print")
    return [{
        "router":    router["name"],
        "name":      s.get("name", "-"),
        "service":   s.get("service", "-"),
        "caller_id": s.get("caller-id", "-"),
        "address":   s.get("address", "-"),
        "uptime":    s.get("uptime", "0s"),
    } for s in data]


def get_arp_table(router_name: str = None) -> list:
    router = _resolve_router(router_name)
    with _get_client(router) as api:
        data = api.query("/ip/arp/print")
    return [{
        "router":    router["name"],
        "ip":        e.get("address", "-"),
        "mac":       e.get("mac-address", "-"),
        "interface": e.get("interface", "-"),
        "status":    "dynamic" if e.get("dynamic") == "true" else "static",
    } for e in data]


def get_ip_addresses(router_name: str = None) -> list:
    router = _resolve_router(router_name)
    with _get_client(router) as api:
        data = api.query("/ip/address/print")
    return [{
        "router":    router["name"],
        "address":   e.get("address", "-"),
        "network":   e.get("network", "-"),
        "interface": e.get("interface", "-"),
        "disabled":  e.get("disabled", "false") == "true",
    } for e in data]


def get_full_summary(router_name: str = None) -> dict:
    summary = {}
    errors  = []
    checks  = [
        ("resource",     get_resource),
        ("interfaces",   get_interfaces),
        ("pppoe_active", get_pppoe_active),
        ("arp_table",    get_arp_table),
        ("ip_addresses", get_ip_addresses),
    ]
    for key, fn in checks:
        try:
            summary[key] = fn(router_name)
        except Exception as e:
            summary[key] = None
            errors.append(f"{key}: {str(e)}")
    summary["errors"] = errors
    return summary


# ── Multi Router Queries ──────────────────────────────────
def get_all_routers_summary() -> list:
    """Ambil summary semua router sekaligus (parallel-ish)."""
    try:
        from services.router_manager import get_all_routers
        routers = get_all_routers()
    except Exception:
        routers = [_get_default_router()]

    results = []
    for router in routers:
        try:
            resource = get_resource(router["name"])
            pppoe    = get_pppoe_active(router["name"])
            ifaces   = get_interfaces(router["name"])
            down_ifaces = [i for i in ifaces if not i["running"] and not i["disabled"]]
            results.append({
                "router":       router["name"],
                "location":     router.get("location", "-"),
                "status":       "online",
                "uptime":       resource.get("uptime", "-"),
                "cpu_load":     resource.get("cpu_load", "-"),
                "ram_pct":      resource.get("ram_pct", 0),
                "active_users": len(pppoe),
                "down_interfaces": [i["name"] for i in down_ifaces],
                "has_critical": resource.get("ram_pct", 0) > 80 or
                                int(resource.get("cpu_load", "0%").replace("%","")) > 80 or
                                len(down_ifaces) > 0,
            })
        except Exception as e:
            results.append({
                "router":   router["name"],
                "location": router.get("location", "-"),
                "status":   "offline",
                "error":    str(e),
            })
    return results