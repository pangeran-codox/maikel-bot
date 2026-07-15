"""
Baileys WhatsApp service — kirim notifikasi WA via wweb.js HTTP API.
Pengganti Fonnte khusus untuk Lab Management System.
"""

import os
import requests
from dotenv import load_dotenv

load_dotenv()

BAILEYS_URL = os.getenv("BAILEYS_URL", "http://baileys:3002")


def send_wa(phone: str, message: str) -> dict:
    """
    Kirim pesan WA ke satu nomor HP.
    phone: format 628xxxxxxxxx (tanpa +)
    """
    # Normalisasi nomor
    phone = phone.strip().replace("+", "").replace("-", "").replace(" ", "")
    if phone.startswith("0"):
        phone = "62" + phone[1:]
    if not phone.startswith("62"):
        phone = "62" + phone

    try:
        resp = requests.post(
            f"{BAILEYS_URL}/send",
            json={
                "target":  phone,
                "message": message,
            },
            timeout=15,
        )
        result = resp.json()
        if result.get("success"):
            print(f"[baileys] ✅ Pesan terkirim ke {phone}")
        else:
            print(f"[baileys] ❌ Gagal kirim ke {phone}: {result}")
        return result
    except Exception as e:
        print(f"[baileys] Error kirim ke {phone}: {e}")
        return {"success": False, "error": str(e)}


def send_wa_group(group_id: str, message: str) -> dict:
    """
    Kirim pesan WA ke grup.
    group_id: format 120363xxxxxxxx@g.us
    """
    try:
        resp = requests.post(
            f"{BAILEYS_URL}/send",
            json={
                "groupId": group_id,
                "message": message,
            },
            timeout=15,
        )
        result = resp.json()
        if result.get("success"):
            print(f"[baileys] ✅ Pesan terkirim ke grup {group_id}")
        else:
            print(f"[baileys] ❌ Gagal kirim ke grup {group_id}: {result}")
        return result
    except Exception as e:
        print(f"[baileys] Error kirim ke grup {group_id}: {e}")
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
        print(f"[baileys] Warning: gagal ambil admin phones dari DB: {e}")

    # Fallback ke .env kalau DB tidak tersedia
    raw = os.getenv("ADMIN_PHONES", "")
    return [p.strip() for p in raw.split(",") if p.strip()]


def is_connected() -> bool:
    """Cek apakah wweb.js bridge sedang online."""
    try:
        resp = requests.get(f"{BAILEYS_URL}/", timeout=5)
        data = resp.json()
        return data.get("connected", False)
    except Exception:
        return False