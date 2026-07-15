"""Test semua endpoint Laravel API."""
from services.laravel_api import (
    identify_user,
    get_jadwal_hari_ini,
    get_jadwal_minggu_ini,
    get_booking_pending,
    get_booking_hari_ini,
    get_labs,
    get_sesi_aktif,
)

OWNER_PHONE = "6281217574441"

tests = [
    ("identify_user (owner)",  lambda: identify_user(OWNER_PHONE)),
    ("get_jadwal_hari_ini",    get_jadwal_hari_ini),
    ("get_jadwal_minggu_ini",  get_jadwal_minggu_ini),
    ("get_booking_pending",    get_booking_pending),
    ("get_booking_hari_ini",   get_booking_hari_ini),
    ("get_labs",               get_labs),
    ("get_sesi_aktif",         get_sesi_aktif),
]

print(f"\n{'='*55}")
print("  TEST LARAVEL API ENDPOINTS")
print(f"{'='*55}")

for name, fn in tests:
    try:
        result = fn()
        ok = (
            result.get("success")
            or result.get("found")
            or ("data" in result)
        )
        status = "✅ OK  " if ok else "⚠️ WARN"
        # Tampilkan info singkat
        if "data" in result:
            count = len(result["data"]) if isinstance(result["data"], list) else "-"
            detail = f"data: {count} items"
        elif "found" in result:
            detail = f"found={result['found']}, role={result.get('role', '-')}"
        elif "error" in result:
            detail = f"error: {result['error']}"
        else:
            detail = str(list(result.keys()))
        print(f"  [{status}] {name:<30} {detail}")
    except Exception as e:
        print(f"  [❌ ERR] {name:<30} {e}")

print(f"{'='*55}\n")
