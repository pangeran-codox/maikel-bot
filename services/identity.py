"""
Identity service — identifikasi user berdasarkan nomor WA.

Priority:
  1. PostgreSQL lokal (users table) → owner/admin bot
  2. Laravel API                    → guru, teknisi, dll
  3. Unknown

Cache session di memory agar tidak hit DB/API setiap pesan.
"""

import os
from services.laravel_api import identify_user
from services.database import _execute

# Cache in-memory: {phone: identity_dict}
_identity_cache: dict = {}


def normalize_phone(phone: str) -> str:
    """
    Normalisasi nomor WA dari format Fonnte/Baileys.
    Return string kosong jika nomor tidak valid (LID, format aneh, dll).
    """
    original = phone

    # Jika mengandung @lid → ini LID, bukan nomor HP
    if "@lid" in original:
        print(f"[identity] WARNING: LID terdeteksi ({original}), skip")
        return ""

    # Hapus @s.whatsapp.net atau @g.us
    phone = phone.split("@")[0]

    # Hapus karakter non-angka
    phone = "".join(filter(str.isdigit, phone))

    # Konversi 08xx → 628xx
    if phone.startswith("0"):
        phone = "62" + phone[1:]
    elif phone.startswith("8"):
        phone = "62" + phone

    # Validasi: nomor Indonesia valid = 10-15 digit, awali 62
    if not phone.startswith("62") or not (10 <= len(phone) <= 15):
        print(f"[identity] WARNING: nomor tidak valid ({phone}), skip")
        return ""

    return phone


def get_identity(phone: str, use_cache: bool = True) -> dict:
    """
    Ambil identitas user.
    Cek PostgreSQL lokal dulu, kalau tidak ada baru hit Laravel API.
    """
    phone = normalize_phone(phone)

    # Tolak nomor tidak valid
    if not phone:
        return _unknown("invalid")

    # Cek cache
    if use_cache and phone in _identity_cache:
        return _identity_cache[phone]

    # 1. Cek PostgreSQL lokal (owner/admin bot)
    identity = _get_from_local_db(phone)

    # 2. Kalau tidak ada, hit Laravel API
    if not identity:
        identity = _get_from_laravel(phone)

    # Simpan ke cache
    _identity_cache[phone] = identity
    print(f"[identity] {phone} → {identity.get('role', 'unknown')} ({identity.get('name', '-')}) [{identity.get('source', '-')}]")
    return identity


def _get_from_local_db(phone: str) -> dict | None:
    """Cek tabel users di PostgreSQL lokal."""
    try:
        row = _execute(
            "SELECT id, username, display_name, role, phone FROM users WHERE phone = %s AND is_active = true",
            (phone,),
            fetch="one",
        )
        if row:
            return {
                "found":  True,
                "phone":  phone,
                "id":     row["id"],
                "name":   row["display_name"] or row["username"],
                "role":   row["role"],
                "source": "local_db",
            }
    except Exception as e:
        print(f"[identity] Error cek local DB: {e}")
    return None


def _get_from_laravel(phone: str) -> dict:
    """Hit Laravel API untuk identify user."""
    try:
        result = identify_user(phone)
        if result.get("found"):
            return {
                "found":  True,
                "phone":  phone,
                "id":     result.get("id"),
                "name":   result.get("name", "Unknown"),
                "role":   result.get("role", "unknown"),
                "source": "laravel",
            }
    except Exception as e:
        print(f"[identity] Error hit Laravel: {e}")
    return _unknown(phone)


def get_owner_phones() -> list[str]:
    """Ambil semua nomor HP owner dari PostgreSQL lokal."""
    try:
        rows = _execute(
            "SELECT phone FROM users WHERE role = 'owner' AND is_active = true AND phone IS NOT NULL",
            fetch="all",
        )
        return [r["phone"] for r in rows] if rows else []
    except Exception as e:
        print(f"[identity] Error get owner phones: {e}")
        return []


def get_admin_phones() -> list[str]:
    """Ambil semua nomor HP owner + admin dari PostgreSQL lokal."""
    try:
        rows = _execute(
            "SELECT phone FROM users WHERE role IN ('owner', 'admin') AND is_active = true AND phone IS NOT NULL",
            fetch="all",
        )
        return [r["phone"] for r in rows] if rows else []
    except Exception as e:
        print(f"[identity] Error get admin phones: {e}")
        return []


def clear_cache(phone: str = None):
    """Clear cache untuk satu nomor atau semua."""
    if phone:
        phone = normalize_phone(phone)
        _identity_cache.pop(phone, None)
    else:
        _identity_cache.clear()


def is_owner(identity: dict) -> bool:
    return identity.get("role") == "owner"

def is_admin(identity: dict) -> bool:
    return identity.get("role") in ("admin", "operator", "owner")

def is_guru(identity: dict) -> bool:
    return identity.get("role") == "guru"

def is_teknisi(identity: dict) -> bool:
    return identity.get("role") == "teknisi"

def is_known(identity: dict) -> bool:
    return identity.get("found", False)


def _unknown(phone: str) -> dict:
    return {
        "found":  False,
        "phone":  phone,
        "id":     None,
        "name":   "Unknown",
        "role":   "unknown",
        "source": None,
    }