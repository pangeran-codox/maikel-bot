"""
Mikrotik Alert Monitor — background task yang jalan periodik.

Monitoring:
1. Cek IP publik router (ISP 1 & ISP 2) via TCP connect
2. Cek CPU & RAM via Mikrotik API (kalau router reachable)
3. Cek interface down

Offline detection:
- Cek TCP ke public_ip:port (ISP 1) dan public_ip2:port (ISP 2)
- Kalau keduanya gagal → internet mati total
- Kalau salah satu gagal → ISP tertentu mati
- Netwatch tetap jalan untuk deteksi realtime

Tidak kirim alert yang sama berulang (cooldown 30 menit).
Grace period 3 menit saat startup.
"""

import time
import socket
import threading
from datetime import datetime

# ── Config ────────────────────────────────────────────────
CHECK_INTERVAL  = 600      # Cek setiap 10 menit
CPU_THRESHOLD   = 80
RAM_THRESHOLD   = 80
COOLDOWN        = 1800     # 30 menit
STARTUP_GRACE   = 180      # 3 menit grace period
TCP_TIMEOUT     = 5        # Timeout TCP connect check

# ── State ─────────────────────────────────────────────────
_start_time  = time.time()
_alert_state : dict = {}
_prev_status : dict = {}


def _should_alert(router_name: str, alert_type: str) -> bool:
    now       = time.time()
    last_sent = _alert_state.get(router_name, {}).get(alert_type, 0)
    return (now - last_sent) >= COOLDOWN


def _mark_alerted(router_name: str, alert_type: str):
    if router_name not in _alert_state:
        _alert_state[router_name] = {}
    _alert_state[router_name][alert_type] = time.time()


def _clear_alert(router_name: str, alert_type: str):
    if router_name in _alert_state:
        _alert_state[router_name].pop(alert_type, None)


def _get_prev(router_name: str, key: str):
    return _prev_status.get(router_name, {}).get(key)


def _set_prev(router_name: str, key: str, value):
    if router_name not in _prev_status:
        _prev_status[router_name] = {}
    _prev_status[router_name][key] = value


def _send_alert(message: str):
    try:
        from services.identity import get_owner_phones
        from services.baileys import send_wa

        phones = get_owner_phones()
        if not phones:
            print("[alert] Tidak ada owner phone terdaftar")
            return

        for phone in phones:
            try:
                send_wa(phone, message)
                print(f"[alert] Notif terkirim ke {phone}")
            except Exception as e:
                print(f"[alert] Gagal kirim ke {phone}: {e}")

    except Exception as e:
        print(f"[alert] Error send alert: {e}")


# ── Public IP Check ───────────────────────────────────────

def _tcp_check(host: str, port: int) -> bool:
    """Cek apakah host:port reachable via TCP."""
    try:
        sock = socket.create_connection((host, port), timeout=TCP_TIMEOUT)
        sock.close()
        return True
    except Exception:
        return False


def _check_public_ip(router: dict):
    """Cek konektivitas ISP via IP publik."""
    name       = router["name"]
    location   = router.get("location", "-")
    port       = router.get("port", 8728)
    def _norm_ip(v):
        v = (v or "").strip()
        if not v or v.lower() in {"null", "none"}:
            return None
        return v

    public_ip  = _norm_ip(router.get("public_ip"))
    public_ip2 = _norm_ip(router.get("public_ip2"))
    now_str    = datetime.now().strftime("%d/%m/%Y %H:%M")

    if not public_ip and not public_ip2:
        return  # Tidak ada IP publik yang dikonfigurasi, skip

    isp1_ok = _tcp_check(public_ip, port)  if public_ip  else None
    isp2_ok = _tcp_check(public_ip2, port) if public_ip2 else None

    print(f"[alert] {name} ISP1={isp1_ok} ISP2={isp2_ok}")

    # ── Internet mati total ───────────────────────────────
    if public_ip and public_ip2:
        both_down = (not isp1_ok and not isp2_ok)
        prev_both = _get_prev(name, "both_down")

        if both_down:
            if prev_both != True and _should_alert(name, "both_down"):
                _mark_alerted(name, "both_down")
                _send_alert(
                    f"🔴 *ALERT: Internet Mati Total!*\n\n"
                    f"🏷 Router  : {name}\n"
                    f"📍 Lokasi  : {location}\n"
                    f"🕐 Waktu   : {now_str}\n"
                    f"📡 ISP 1   : {public_ip} ❌\n"
                    f"📡 ISP 2   : {public_ip2} ❌\n\n"
                    f"Kedua ISP tidak dapat dijangkau!"
                )
            _set_prev(name, "both_down", True)
            # Kalau keduanya mati, tidak perlu cek per-ISP
            return
        else:
            if prev_both == True:
                print(f"[alert] {name} internet pulih kembali")
                _clear_alert(name, "both_down")
                _send_alert(
                    f"🟢 *RECOVERY: Internet Pulih!*\n\n"
                    f"🏷 Router  : {name}\n"
                    f"📍 Lokasi  : {location}\n"
                    f"🕐 Waktu   : {now_str}\n\n"
                    f"✅ Koneksi internet sudah kembali normal."
                )
            _set_prev(name, "both_down", False)

    # ── ISP 1 ─────────────────────────────────────────────
    if public_ip and isp1_ok is not None:
        prev_isp1 = _get_prev(name, "isp1_down")

        if not isp1_ok:
            if prev_isp1 != True and _should_alert(name, "isp1_down"):
                _mark_alerted(name, "isp1_down")
                _send_alert(
                    f"🔴 *ALERT: ISP 1 Down!*\n\n"
                    f"🏷 Router  : {name}\n"
                    f"📍 Lokasi  : {location}\n"
                    f"📡 ISP 1   : {public_ip}:{port}\n"
                    f"🕐 Waktu   : {now_str}\n\n"
                    f"⚠️ Failover ke ISP 2 otomatis aktif."
                )
            _set_prev(name, "isp1_down", True)
        else:
            if prev_isp1 == True:
                _clear_alert(name, "isp1_down")
                _send_alert(
                    f"🟢 *RECOVERY: ISP 1 Online!*\n\n"
                    f"🏷 Router  : {name}\n"
                    f"📍 Lokasi  : {location}\n"
                    f"📡 ISP 1   : {public_ip}:{port}\n"
                    f"🕐 Waktu   : {now_str}\n\n"
                    f"✅ ISP 1 sudah online kembali."
                )
            _set_prev(name, "isp1_down", False)

    # ── ISP 2 ─────────────────────────────────────────────
    if public_ip2 and isp2_ok is not None:
        prev_isp2 = _get_prev(name, "isp2_down")

        if not isp2_ok:
            if prev_isp2 != True and _should_alert(name, "isp2_down"):
                _mark_alerted(name, "isp2_down")
                _send_alert(
                    f"🔴 *ALERT: ISP 2 Down!*\n\n"
                    f"🏷 Router  : {name}\n"
                    f"📍 Lokasi  : {location}\n"
                    f"📡 ISP 2   : {public_ip2}:{port}\n"
                    f"🕐 Waktu   : {now_str}\n\n"
                    f"⚠️ ISP 2 backup tidak dapat dijangkau!"
                )
            _set_prev(name, "isp2_down", True)
        else:
            if prev_isp2 == True:
                _clear_alert(name, "isp2_down")
                _send_alert(
                    f"🟢 *RECOVERY: ISP 2 Online!*\n\n"
                    f"🏷 Router  : {name}\n"
                    f"📍 Lokasi  : {location}\n"
                    f"📡 ISP 2   : {public_ip2}:{port}\n"
                    f"🕐 Waktu   : {now_str}\n\n"
                    f"✅ ISP 2 sudah online kembali."
                )
            _set_prev(name, "isp2_down", False)


# ── Resource & Interface Check ────────────────────────────

def _check_router_resource(router: dict):
    """Cek CPU, RAM, dan interface via Mikrotik API."""
    name     = router["name"]
    location = router.get("location", "-")
    now_str  = datetime.now().strftime("%d/%m/%Y %H:%M")

    try:
        from modules.mikrotik.service import get_resource
        resource = get_resource(name)

        # Clear offline state kalau sebelumnya offline
        if _get_prev(name, "api_offline") == True:
            print(f"[alert] {name} API kembali reachable")
            _set_prev(name, "api_offline", False)

        # CPU
        cpu_load = int(resource.get("cpu_load", "0%").replace("%", ""))
        prev_cpu = _get_prev(name, "cpu_high")

        if cpu_load > CPU_THRESHOLD:
            if prev_cpu != True and _should_alert(name, "cpu"):
                _mark_alerted(name, "cpu")
                _send_alert(
                    f"⚠️ *ALERT: CPU Tinggi!*\n\n"
                    f"🏷 Router  : {name}\n"
                    f"📍 Lokasi  : {location}\n"
                    f"🕐 Waktu   : {now_str}\n"
                    f"🔥 CPU     : {cpu_load}% (threshold: {CPU_THRESHOLD}%)\n"
                    f"⏱ Uptime  : {resource.get('uptime', '-')}"
                )
            _set_prev(name, "cpu_high", True)
        else:
            if prev_cpu == True:
                print(f"[alert] {name} CPU normal ({cpu_load}%)")
            _clear_alert(name, "cpu")
            _set_prev(name, "cpu_high", False)

        # RAM
        ram_pct  = resource.get("ram_pct", 0)
        prev_ram = _get_prev(name, "ram_high")

        if ram_pct > RAM_THRESHOLD:
            if prev_ram != True and _should_alert(name, "ram"):
                _mark_alerted(name, "ram")
                _send_alert(
                    f"⚠️ *ALERT: RAM Tinggi!*\n\n"
                    f"🏷 Router  : {name}\n"
                    f"📍 Lokasi  : {location}\n"
                    f"🕐 Waktu   : {now_str}\n"
                    f"💾 RAM     : {ram_pct}% "
                    f"({resource.get('ram_used_mb', '-')} / {resource.get('ram_total_mb', '-')} MB)\n"
                    f"⏱ Uptime  : {resource.get('uptime', '-')}"
                )
            _set_prev(name, "ram_high", True)
        else:
            if prev_ram == True:
                print(f"[alert] {name} RAM normal ({ram_pct}%)")
            _clear_alert(name, "ram")
            _set_prev(name, "ram_high", False)

    except Exception as e:
        print(f"[alert] {name} API tidak reachable: {str(e)[:80]}")
        _set_prev(name, "api_offline", True)
        return

    # Interface
    try:
        from modules.mikrotik.service import get_interfaces
        interfaces  = get_interfaces(name)
        down_ifaces = sorted([
            i["name"] for i in interfaces
            if not i["running"] and not i["disabled"]
        ])
        prev_down = _get_prev(name, "down_ifaces") or []
        new_down  = [i for i in down_ifaces if i not in prev_down]

        if new_down and _should_alert(name, "interface_down"):
            _mark_alerted(name, "interface_down")
            iface_list = "\n".join(f"   • {i}" for i in new_down)
            _send_alert(
                f"⚠️ *ALERT: Interface Down!*\n\n"
                f"🏷 Router  : {name}\n"
                f"📍 Lokasi  : {location}\n"
                f"🕐 Waktu   : {now_str}\n"
                f"🔌 Interface down baru:\n{iface_list}"
            )

        recovered = [i for i in prev_down if i not in down_ifaces]
        if recovered:
            print(f"[alert] {name} interface recovered: {recovered}")
            _clear_alert(name, "interface_down")

        _set_prev(name, "down_ifaces", down_ifaces)

    except Exception as e:
        print(f"[alert] Error cek interface {name}: {e}")


# ── Monitor Loop ──────────────────────────────────────────

def _monitor_loop():
    print("[alert] 🟢 Mikrotik monitor started")
    print(f"[alert] Grace period {STARTUP_GRACE}s, lalu cek tiap {CHECK_INTERVAL}s")
    time.sleep(STARTUP_GRACE)

    while True:
        try:
            from services.router_manager import get_all_routers
            routers = get_all_routers(active_only=True)

            if not routers:
                print("[alert] Tidak ada router aktif")
            else:
                print(f"[alert] Cek {len(routers)} router... ({datetime.now().strftime('%H:%M:%S')})")
                for router in routers:
                    _check_public_ip(router)
                    _check_router_resource(router)

        except Exception as e:
            print(f"[alert] Error monitor loop: {e}")

        time.sleep(CHECK_INTERVAL)


def start_monitor():
    thread = threading.Thread(target=_monitor_loop, daemon=True, name="mikrotik-monitor")
    thread.start()
    print("[alert] 🚀 Mikrotik alert monitor berjalan di background")
    return thread
