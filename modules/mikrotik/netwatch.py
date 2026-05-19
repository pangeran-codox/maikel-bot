"""
Mikrotik Netwatch Handler — proses event up/down dari Mikrotik.
Dipanggil dari endpoint POST /api/mikrotik/netwatch di api.py.

Payload yang didukung:
{
    "router": "ucupnet",
    "host":   "8.8.8.8",
    "status": "down",
    "isp":    "ISP 1",          ← opsional
    "label":  "ISP 1 - Primary" ← opsional
}
"""

from datetime import datetime
import time
import threading

# Track status sebelumnya
# {router_name: {host: "up"/"down"}}
_last_status: dict = {}

NETWATCH_SILENCE_THRESHOLD = 600
NETWATCH_SILENCE_CHECK_INTERVAL = 60

_monitor_start_ts: float = time.time()
_last_event_ts: dict = {}
_silence_alerted: dict = {}
_silence_thread: threading.Thread | None = None
_silence_lock = threading.Lock()


def start_silence_monitor():
    global _silence_thread
    if _silence_thread and _silence_thread.is_alive():
        return
    t = threading.Thread(target=_silence_loop, daemon=True)
    t.start()
    _silence_thread = t


def _silence_loop():
    while True:
        try:
            now = time.time()
            try:
                from services.router_manager import get_all_routers
                routers = get_all_routers(active_only=True)
            except Exception as e:
                print(f"[netwatch] Error ambil router list: {e}")
                routers = []

            now_str = datetime.now().strftime("%d/%m/%Y %H:%M:%S")

            for router in routers:
                router_name = router.get("name") or "unknown"
                location = router.get("location", "-")
                with _silence_lock:
                    last_ts = _last_event_ts.get(router_name, _monitor_start_ts)
                    alerted = _silence_alerted.get(router_name, False)

                if (now - last_ts) >= NETWATCH_SILENCE_THRESHOLD and not alerted:
                    msg = (
                        f"🔴 *ALERT: Netwatch Router Tidak Masuk!*\n\n"
                        f"🏷 Router  : {router_name}\n"
                        f"📍 Lokasi  : {location}\n"
                        f"🕐 Waktu   : {now_str}\n\n"
                        f"Tidak ada koneksi/event Netwatch dari router ini selama 10 menit.\n"
                        f"Cek apakah router offline atau endpoint netwatch tidak terjangkau dari router."
                    )
                    _send_to_owner(msg)
                    with _silence_lock:
                        _silence_alerted[router_name] = True
        except Exception as e:
            print(f"[netwatch] Error silence monitor: {e}")

        time.sleep(NETWATCH_SILENCE_CHECK_INTERVAL)


def _mark_netwatch_seen(router_name: str, host: str, status: str):
    now = time.time()
    send_recovery = False
    with _silence_lock:
        _last_event_ts[router_name] = now
        if _silence_alerted.get(router_name):
            _silence_alerted[router_name] = False
            send_recovery = True

    if send_recovery:
        now_str = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        msg = (
            f"🟢 *RECOVERY: Netwatch Kembali!*\n\n"
            f"🏷 Router  : {router_name}\n"
            f"🌐 Host    : {host}\n"
            f"📶 Status  : {status}\n"
            f"🕐 Waktu   : {now_str}\n\n"
            f"Event Netwatch dari Mikrotik sudah diterima kembali."
        )
        _send_to_owner(msg)


def handle_netwatch(router_name: str, host: str, status: str,
                    isp: str = None, label: str = None):
    """Proses event netwatch dari Mikrotik."""
    now_str = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    prev    = _last_status.get(router_name, {}).get(host)

    print(f"[netwatch] {router_name} | {host} | {status} | isp={isp} (sebelumnya: {prev})")

    _mark_netwatch_seen(router_name, host, status)

    if prev == status:
        print(f"[netwatch] Skip notif — status tidak berubah (status={status})")
        return

    # Update state
    if router_name not in _last_status:
        _last_status[router_name] = {}
    _last_status[router_name][host] = status

    # Ambil info router dari DB
    location = _get_router_location(router_name)

    if status == "down":
        _notify_down(router_name, host, location, now_str, prev, isp, label)
    elif status == "up":
        _notify_up(router_name, host, location, now_str, prev, isp, label)


def _notify_down(router_name: str, host: str, location: str, now_str: str,
                 prev: str, isp: str = None, label: str = None):
    """Kirim notif down."""

    if isp:
        # Notif ISP down
        is_primary = "1" in isp or "primary" in (label or "").lower()
        failover   = "Failover ke ISP 2 otomatis aktif" if is_primary else "Tidak ada failover — cek koneksi segera!"
        msg = (
            f"🔴 *ALERT: {label or isp} Down!*\n\n"
            f"🏷 Router  : {router_name}\n"
            f"📍 Lokasi  : {location}\n"
            f"📡 ISP     : {label or isp}\n"
            f"🌐 Host    : {host}\n"
            f"🕐 Waktu   : {now_str}\n\n"
            f"⚠️ {failover}"
        )
    else:
        # Notif host/router down biasa
        is_router = (host == _get_router_host(router_name))
        if is_router:
            msg = (
                f"🔴 *ALERT: Router Offline!*\n\n"
                f"🏷 Router  : {router_name}\n"
                f"📍 Lokasi  : {location}\n"
                f"🌐 Host    : {host}\n"
                f"🕐 Waktu   : {now_str}\n\n"
                f"⚠️ Router tidak dapat dijangkau!\n"
                f"Segera cek kondisi perangkat."
            )
        else:
            msg = (
                f"🔴 *ALERT: Host Down!*\n\n"
                f"🏷 Router  : {router_name}\n"
                f"📍 Lokasi  : {location}\n"
                f"🌐 Host    : {host}\n"
                f"🕐 Waktu   : {now_str}\n\n"
                f"Host tidak merespons ping dari router."
            )

    _send_to_owner(msg)


def _notify_up(router_name: str, host: str, location: str, now_str: str,
               prev: str, isp: str = None, label: str = None):
    """Kirim notif up — hanya kalau sebelumnya down."""
    if prev != "down":
        print(f"[netwatch] Skip notif UP — sebelumnya bukan down (prev={prev})")
        return

    if isp:
        # Recovery ISP
        msg = (
            f"🟢 *RECOVERY: {label or isp} Online!*\n\n"
            f"🏷 Router  : {router_name}\n"
            f"📍 Lokasi  : {location}\n"
            f"📡 ISP     : {label or isp}\n"
            f"🌐 Host    : {host}\n"
            f"🕐 Waktu   : {now_str}\n\n"
            f"✅ Koneksi sudah pulih kembali."
        )
    else:
        is_router = (host == _get_router_host(router_name))
        if is_router:
            msg = (
                f"🟢 *RECOVERY: Router Online!*\n\n"
                f"🏷 Router  : {router_name}\n"
                f"📍 Lokasi  : {location}\n"
                f"🌐 Host    : {host}\n"
                f"🕐 Waktu   : {now_str}\n\n"
                f"✅ Router sudah online kembali."
            )
        else:
            msg = (
                f"🟢 *RECOVERY: Host Online!*\n\n"
                f"🏷 Router  : {router_name}\n"
                f"📍 Lokasi  : {location}\n"
                f"🌐 Host    : {host}\n"
                f"🕐 Waktu   : {now_str}\n\n"
                f"✅ Host sudah merespons kembali."
            )

    _send_to_owner(msg)


def _get_router_location(router_name: str) -> str:
    try:
        from services.router_manager import get_router
        router = get_router(router_name)
        return router.get("location", "-") if router else "-"
    except Exception:
        return "-"


def _get_router_host(router_name: str) -> str:
    try:
        from services.router_manager import get_router
        router = get_router(router_name)
        return router.get("host", "") if router else ""
    except Exception:
        return ""


def _send_to_owner(message: str):
    try:
        from services.identity import get_owner_phones
        from services.baileys import send_wa

        phones = get_owner_phones()
        if not phones:
            print("[netwatch] Tidak ada owner phone terdaftar")
            return

        for phone in phones:
            try:
                send_wa(phone, message)
                print(f"[netwatch] Notif terkirim ke {phone}")
            except Exception as e:
                print(f"[netwatch] Gagal kirim ke {phone}: {e}")

    except Exception as e:
        print(f"[netwatch] Error send notif: {e}")
