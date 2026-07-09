"""
Lab control endpoints — dipanggil oleh Laravel MikroTikService.

Endpoints:
  GET  /api/lab/status/{lab_id}
  GET  /api/lab/devices/{lab_id}
  POST /api/lab/internet
  GET  /api/nat/rules
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from services.mikrotik_api import MikrotikAPI
from services.database import _execute

router = APIRouter()


# ── Ambil config dari database ────────────────────────────

def _get_lab_config(lab_id: int) -> dict | None:
    """Ambil config lab + router dari database."""
    row = _execute(
        """
        SELECT lr.*, r.host, r.port, r.username, r.password
        FROM lab_router lr
        JOIN routers r ON r.name = lr.router_name
        WHERE lr.lab_id = %s AND lr.is_active = true AND r.is_active = true
        """,
        (lab_id,), fetch="one"
    )
    return dict(row) if row else None


def _get_client_from_config(config: dict) -> MikrotikAPI:
    """Buat MikrotikAPI client dari config database."""
    return MikrotikAPI(
        host=config["host"],
        port=config["port"],
        username=config["username"],
        password=config.get("password", ""),
        timeout=10,
    )


# ── Helpers ───────────────────────────────────────────────

def _get_nat_rule(api: MikrotikAPI, nat_comment: str) -> dict | None:
    rules = api.query("/ip/firewall/nat/print")
    for rule in rules:
        if rule.get("comment", "").upper() == nat_comment.upper():
            return rule
    return None


def _get_dhcp_leases(api: MikrotikAPI, dhcp_server: str) -> list:
    leases = api.query("/ip/dhcp-server/lease/print")
    result = []
    for lease in leases:
        if lease.get("server", "") != dhcp_server:
            continue
        result.append({
            "ip":       lease.get("address", "-"),
            "mac":      lease.get("mac-address", "-"),
            "hostname": lease.get("host-name", "Unknown"),
            "active":   lease.get("status", "") == "bound",
            "status":   lease.get("status", "-"),
        })
    return result


# ── GET /api/lab/status/{lab_id} ──────────────────────────

@router.get("/api/lab/status/{lab_id}")
async def lab_status(lab_id: int):
    config = _get_lab_config(lab_id)
    if not config:
        return JSONResponse(
            status_code=404,
            content={"success": False, "error": f"Lab ID {lab_id} tidak ditemukan di database"},
        )
    try:
        with _get_client_from_config(config) as api:
            rule = _get_nat_rule(api, config["nat_comment"])

        if rule is None:
            return JSONResponse(content={
                "success": False,
                "error":   f"NAT rule '{config['nat_comment']}' tidak ditemukan",
            })

        nat_online = rule.get("disabled", "false") != "true"

        return JSONResponse(content={
            "success":     True,
            "lab_id":      lab_id,
            "lab_name":    config["lab_name"],
            "status":      "online" if nat_online else "offline",
            "nat_enabled": nat_online,
        })

    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


# ── GET /api/lab/devices/{lab_id} ─────────────────────────

@router.get("/api/lab/devices/{lab_id}")
async def lab_devices(lab_id: int):
    config = _get_lab_config(lab_id)
    if not config:
        return JSONResponse(
            status_code=404,
            content={"success": False, "error": f"Lab ID {lab_id} tidak ditemukan di database"},
        )
    try:
        with _get_client_from_config(config) as api:
            devices = _get_dhcp_leases(api, config["dhcp_server"])

        active_count = sum(1 for d in devices if d["active"])

        return JSONResponse(content={
            "success":  True,
            "lab_id":   lab_id,
            "lab_name": config["lab_name"],
            "total":    len(devices),
            "active":   active_count,
            "devices":  devices,
        })

    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


# ── POST /api/lab/internet ────────────────────────────────

class InternetToggleRequest(BaseModel):
    lab_id: int
    action: str  # "on" | "off"

@router.post("/api/lab/internet")
async def lab_internet_toggle(req: InternetToggleRequest):
    config = _get_lab_config(req.lab_id)
    if not config:
        return JSONResponse(
            status_code=404,
            content={"success": False, "error": f"Lab ID {req.lab_id} tidak ditemukan di database"},
        )

    if req.action not in ("on", "off"):
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Action harus 'on' atau 'off'"},
        )

    try:
        with _get_client_from_config(config) as api:
            rule = _get_nat_rule(api, config["nat_comment"])
            if rule is None:
                return JSONResponse(content={
                    "success": False,
                    "error":   f"NAT rule '{config['nat_comment']}' tidak ditemukan",
                })

            rule_id  = rule.get(".id")
            disabled = "yes" if req.action == "off" else "no"
            api.query("/ip/firewall/nat/set", [f"=.id={rule_id}", f"=disabled={disabled}"])

        msg = f"Internet {config['lab_name']} berhasil di{'hidupkan' if req.action == 'on' else 'matikan'}"
        print(f"[lab] {msg}")

        return JSONResponse(content={
            "success":  True,
            "lab_id":   req.lab_id,
            "lab_name": config["lab_name"],
            "action":   req.action,
            "status":   "online" if req.action == "on" else "offline",
            "message":  msg,
        })

    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


# ── GET /api/nat/rules ────────────────────────────────────

@router.get("/api/nat/rules")
async def nat_rules():
    """Ambil semua NAT rules dari router lab utama."""
    row = _execute(
        "SELECT * FROM routers WHERE type = 'lab' AND is_active = true LIMIT 1",
        fetch="one"
    )
    if not row:
        return JSONResponse(content={"success": False, "error": "Router lab tidak ditemukan"})

    config = dict(row)
    try:
        with MikrotikAPI(
            host=config["host"],
            port=config["port"],
            username=config["username"],
            password=config.get("password", ""),
            timeout=10,
        ) as api:
            rules = api.query("/ip/firewall/nat/print")

        result = [{
            "id":          rule.get(".id", "-"),
            "chain":       rule.get("chain", "-"),
            "action":      rule.get("action", "-"),
            "comment":     rule.get("comment", ""),
            "disabled":    rule.get("disabled", "false") == "true",
            "src_address": rule.get("src-address", ""),
        } for rule in rules]

        return JSONResponse(content={
            "success": True,
            "total":   len(result),
            "rules":   result,
        })

    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )