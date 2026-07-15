"""
Tool registry dan tool map untuk decision engine.
"""

from typing import Any, Callable, Dict, List, Optional


# ── Tool Registry ─────────────────────────────────────────
TOOLS: Dict[str, Dict[str, Any]] = {
    "get_resource": {
        "description": "Resource router: CPU, RAM, uptime, storage, board name, versi ROS.",
        "keywords":    ["cpu", "ram", "memory", "uptime", "spesifikasi", "board", "versi", "ros", "kapasitas", "kuat", "beban"],
    },
    "get_interfaces": {
        "description": "Interface jaringan: status running/down, bandwidth TX/RX real-time.",
        "keywords":    ["interface", "bandwidth", "traffic", "down", "up", "mati", "nyala", "putus", "ether", "wlan", "kecepatan", "speed"],
    },
    "get_pppoe_active": {
        "description": "PPPoE session aktif: nama user, IP, uptime koneksi.",
        "keywords":    ["pppoe", "ppp", "user aktif", "pelanggan aktif", "online", "session", "koneksi aktif"],
    },
    "get_arp_table": {
        "description": "ARP table & IP address: perangkat terhubung, MAC address.",
        "keywords":    ["arp", "mac", "perangkat", "device", "terhubung", "siapa saja", "ip tabel"],
    },
    "get_ip_addresses": {
        "description": "IP address yang terpasang di router.",
        "keywords":    ["ip address", "subnet", "network", "alamat ip"],
    },
    "get_full_summary": {
        "description": "Semua data sekaligus: resource, interface, PPPoE, ARP, IP.",
        "keywords":    ["summary", "laporan", "semua", "keseluruhan", "status", "kondisi", "cek semua", "monitor"],
    },
    "get_all_routers_summary": {
        "description": "Summary semua router Mikrotik sekaligus: status online/offline, CPU, RAM, user aktif, interface down.",
        "keywords":    ["semua router", "semua mikrotik", "semua cabang", "overview", "laporan semua", "status semua router"],
    },
    "get_routers_list": {
        "description": "Daftar semua router Mikrotik yang terdaftar di sistem.",
        "keywords":    ["daftar router", "list router", "router apa saja", "mikrotik mana saja"],
    },
    "add_router": {
        "description": "Tambah router Mikrotik baru ke database. Butuh: name, host, port, username, password, location, description.",
        "keywords":    ["tambah router", "daftarkan router", "tambah mikrotik", "router baru", "daftarkan mikrotik"],
    },
    "update_router": {
        "description": "Update data router yang sudah ada: lokasi, password, host, port, deskripsi, dll.",
        "keywords":    ["update router", "ganti lokasi", "ubah router", "edit router", "update mikrotik", "ganti password router", "ubah host"],
    },
    "delete_router": {
        "description": "Hapus (nonaktifkan) router dari database.",
        "keywords":    ["hapus router", "delete router", "nonaktifkan router", "remove mikrotik"],
    },
    "none": {
        "description": "Tidak perlu data Mikrotik — pertanyaan umum atau data sudah ada di history.",
        "keywords":    [],
    },
}


def get_tool_map(active_router: Optional[str], session_id: Optional[str], user_input: str) -> Dict[str, Callable[..., Any]]:
    """
    Dapatkan tool map dengan router aktif yang sudah diset.
    """
    from modules.mikrotik import service
    from services.router_manager import get_all_routers, set_active_router
    from .router_crud import _handle_add_router, _handle_update_router, _handle_delete_router

    def _wrap(fn: Callable[[Optional[str]], Any]) -> Callable[[], Any]:
        """Wrap fungsi service agar pakai router aktif."""
        def wrapped() -> Any:
            return fn(active_router)
        return wrapped

    return {
        "get_resource":            _wrap(service.get_resource),
        "get_interfaces":          _wrap(service.get_interfaces),
        "get_pppoe_active":        _wrap(service.get_pppoe_active),
        "get_arp_table":           _wrap(service.get_arp_table),
        "get_ip_addresses":        _wrap(service.get_ip_addresses),
        "get_full_summary":        _wrap(service.get_full_summary),
        "get_all_routers_summary": service.get_all_routers_summary,
        "get_routers_list":        lambda: get_all_routers(),
        "add_router":              lambda: _handle_add_router(user_input),
        "update_router":           lambda: _handle_update_router(user_input),
        "delete_router":           lambda: _handle_delete_router(user_input),
    }
