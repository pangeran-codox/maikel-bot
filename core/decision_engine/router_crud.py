"""
Handler CRUD router (add/update/delete).
"""

import re
from typing import Any, Callable, Dict, List, Optional, Tuple, Union


def _parse_router_from_input(user_input: str) -> Dict[str, Any]:
    def extract(patterns: List[str], default: str = "") -> str:
        for pat in patterns:
            m = re.search(pat, user_input, re.IGNORECASE)
            if m:
                return m.group(1).strip()
        return default
    port_raw = extract([r"port[:\s:]+(\d+)"], "8728")
    try:
        port = int(port_raw)
    except Exception:
        port = 8728
    return {
        "name":        extract([r"nama[:\s:]+(\S+)", r"router[\s:]+(\S+)", r"name[\s:]+(\S+)"]),
        "host":        extract([r"host[\s:]+([\d.]+)", r"ip[\s:]+([\d.]+)"]),
        "port":        port,
        "username":    extract([r"user(?:name)?[\s:]+(\S+)", r"login[\s:]+(\S+)"], "admin"),
        "password":    extract([r"pass(?:word)?[\s:]+(\S+)", r"sandi[\s:]+(\S+)"]),
        "location":    extract([r"lokasi[\s:]+([^,]+)", r"location[\s:]+([^,]+)"]).strip(),
        "description": extract([r"deskripsi[\s:]+([^,]+)", r"keterangan[\s:]+([^,]+)"]).strip(),
    }


def _parse_update_fields(user_input: str) -> Tuple[str, Dict[str, Any]]:
    router_name = ""
    for pat in [r"router[\s:]+(\S+)", r"mikrotik[\s:]+(\S+)"]:
        m = re.search(pat, user_input, re.IGNORECASE)
        if m:
            router_name = m.group(1).strip()
            break
    fields = {}
    checks = [
        ("location",    [r"lokasi.+?(?:jadi|menjadi|ke)[\s:]+([^,]+)",
                         r"(?:ganti|ubah).+lokasi.+(?:jadi|menjadi|ke)[\s:]+([^,]+)"]),
        ("password",    [r"pass(?:word)?.+?(?:jadi|menjadi|ke)[\s:]+(\S+)"]),
        ("host",        [r"host.+?(?:jadi|menjadi|ke)[\s:]+([\d.]+)"]),
        ("port",        [r"port.+?(?:jadi|menjadi|ke)[\s:]+(\d+)"]),
        ("username",    [r"user(?:name)?.+?(?:jadi|menjadi|ke)[\s:]+(\S+)"]),
        ("description", [r"deskripsi.+?(?:jadi|menjadi|ke)[\s:]+([^,]+)"]),
        ("is_active",   [r"(aktifkan|nonaktifkan|enable|disable)"]),
    ]
    for field, patterns in checks:
        for pat in patterns:
            m = re.search(pat, user_input, re.IGNORECASE)
            if m:
                val = m.group(1).strip()
                if field == "is_active":
                    fields[field] = val.lower() in ["aktifkan", "enable"]
                elif field == "port":
                    fields[field] = int(val)
                else:
                    fields[field] = val
                break
    return router_name, fields


def _handle_add_router(user_input: str) -> Dict[str, Any]:
    from services.router_manager import add_router, get_router
    params  = _parse_router_from_input(user_input)
    missing = []
    if not params["name"]:     missing.append("nama")
    if not params["host"]:     missing.append("host/IP")
    if not params["password"]: missing.append("password")
    if missing:
        return {"status": "error", "message": f"Data kurang: {', '.join(missing)}",
                "example": "tambah router rt02 host 192.168.2.1 port 8728 password admin123 lokasi RT 02"}
    if get_router(params["name"]):
        return {"status": "error", "message": f"Router '{params['name']}' sudah ada."}
    result = add_router(**params)
    return {"status": "success", "message": f"Router '{params['name']}' berhasil ditambahkan!", "router": result}


def _handle_update_router(user_input: str) -> Dict[str, Any]:
    from services.router_manager import update_router, get_router, get_all_routers
    router_name, fields = _parse_update_fields(user_input)
    if not router_name:
        routers = get_all_routers()
        if len(routers) == 1:
            router_name = routers[0]["name"]
        else:
            return {"status": "error", "message": "Sebutkan nama router yang mau diupdate.",
                    "routers": [r["name"] for r in routers]}
    if not get_router(router_name):
        return {"status": "error", "message": f"Router '{router_name}' tidak ditemukan."}
    if not fields:
        return {"status": "error", "message": "Tidak ada field yang diupdate.",
                "example": "ganti lokasi router main jadi Rumah"}
    result = update_router(router_name, **fields)
    return {"status": "success", "message": f"Router '{router_name}' berhasil diupdate!",
            "updated": fields, "router": result}


def _handle_delete_router(user_input: str) -> Dict[str, Any]:
    from services.router_manager import delete_router, get_router
    router_name = ""
    for pat in [r"router[\s:]+(\S+)", r"hapus[\s]+(\S+)", r"delete[\s]+(\S+)"]:
        m = re.search(pat, user_input, re.IGNORECASE)
        if m:
            router_name = m.group(1).strip()
            break
    if not router_name:
        return {"status": "error", "message": "Sebutkan nama router yang mau dihapus."}
    if not get_router(router_name):
        return {"status": "error", "message": f"Router '{router_name}' tidak ditemukan."}
    delete_router(router_name)
    return {"status": "success", "message": f"Router '{router_name}' berhasil dinonaktifkan."}
