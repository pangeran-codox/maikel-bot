"""
Identity service — identifikasi user berdasarkan nomor WA.
Cache session di memory agar tidak hit Laravel setiap pesan.
"""

import os
from services.laravel_api import identify_user

# Cache in-memory: {phone: {role, name, id, source, ...}}
_identity_cache: dict = {}


def normalize_phone(phone: str) -> str:
    """Normalisasi nomor WA dari format Fonnte/Baileys."""
    # Hapus @s.whatsapp.net atau @g.us
    phone = phone.split("@")[0]
    # Hapus karakter non-angka
    phone = "".join(filter(str.isdigit, phone))
    # Konversi 08xx → 628xx
    if phone.startswith("0"):
        phone = "62" + phone[1:]
    elif phone.startswith("8"):
        phone = "62" + phone
    return phone


def get_identity(phone: str, use_cache: bool = True) -> dict:
    """
    Ambil identitas user dari cache atau Laravel API.
    Return dict dengan keys: found, role, name, id, phone
    """
    phone = normalize_phone(phone)

    # Cek cache dulu
    if use_cache and phone in _identity_cache:
        return _identity_cache[phone]

    # Hit Laravel API
    try:
        result = identify_user(phone)
    except Exception as e:
        print(f"[identity] Error hit Laravel: {e}")
        return _unknown(phone)

    if not result.get("found"):
        identity = _unknown(phone)
    else:
        identity = {
            "found":  True,
            "phone":  phone,
            "id":     result.get("id"),
            "name":   result.get("name", "Unknown"),
            "role":   result.get("role", "unknown"),
            "source": result.get("source", "unknown"),
        }

    # Simpan ke cache
    _identity_cache[phone] = identity
    print(f"[identity] {phone} → {identity.get('role', 'unknown')} ({identity.get('name', '-')})")
    return identity


def clear_cache(phone: str = None):
    """Clear cache untuk satu nomor atau semua."""
    if phone:
        phone = normalize_phone(phone)
        _identity_cache.pop(phone, None)
    else:
        _identity_cache.clear()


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