"""
Fonnte WhatsApp service — kirim notifikasi WA.
"""

import os
import requests
from dotenv import load_dotenv

load_dotenv()

FONNTE_TOKEN = os.getenv("FONNTE_TOKEN", "")
FONNTE_URL   = os.getenv("FONNTE_URL", "https://api.fonnte.com/send")


def send_wa(phone: str, message: str) -> dict:
    """
    Kirim pesan WA ke satu nomor.
    phone: format 628xxxxxxxxx (tanpa +)
    """
    if not FONNTE_TOKEN:
        print(f"[fonnte] FONNTE_TOKEN belum diset!")
        return {"success": False, "error": "Token tidak ada"}

    try:
        resp = requests.post(
            FONNTE_URL,
            data={
                "target":  phone,
                "message": message,
                "countryCode": "62",
            },
            headers={"Authorization": FONNTE_TOKEN},
            timeout=15,
        )
        result = resp.json()
        if result.get("status"):
            print(f"[fonnte] ✅ Pesan terkirim ke {phone}")
        else:
            print(f"[fonnte] ❌ Gagal kirim ke {phone}: {result}")
        return result
    except Exception as e:
        print(f"[fonnte] Error: {e}")
        return {"success": False, "error": str(e)}


def send_wa_multi(phones: list, message: str) -> list:
    """Kirim WA ke banyak nomor sekaligus."""
    results = []
    for phone in phones:
        phone = phone.strip()
        if phone:
            results.append(send_wa(phone, message))
    return results


def get_admin_phones() -> list:
    """Ambil daftar nomor admin dari database (role owner + admin)."""
    try:
        from services.identity import get_admin_phones as _db_admin_phones
        phones = _db_admin_phones()
        if phones:
            return phones
    except Exception as e:
        print(f"[fonnte] Warning: gagal ambil admin phones dari DB: {e}")

    # Fallback ke .env kalau DB tidak tersedia
    raw = os.getenv("ADMIN_PHONES", "")
    return [p.strip() for p in raw.split(",") if p.strip()]