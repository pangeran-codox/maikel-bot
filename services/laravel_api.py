"""
Laravel API service — komunikasi dengan BotController Laravel.
"""

import os
import requests
from dotenv import load_dotenv

load_dotenv()

LARAVEL_URL = os.getenv("LARAVEL_API_URL", "http://170.1.0.5")
BOT_TOKEN   = os.getenv("BOT_TOKEN", "")
TIMEOUT     = 10


def _headers() -> dict:
    return {
        "Accept":        "application/json",
        "Content-Type":  "application/json",
        "Authorization": f"Bearer {BOT_TOKEN}",
    }


def _get(path: str, params: dict = None) -> dict:
    try:
        resp = requests.get(
            f"{LARAVEL_URL}{path}",
            params=params,
            headers=_headers(),
            timeout=TIMEOUT,
        )
        return resp.json()
    except Exception as e:
        print(f"[laravel_api] GET {path} error: {e}")
        return {"success": False, "error": str(e)}


def _post(path: str, data: dict = None) -> dict:
    try:
        resp = requests.post(
            f"{LARAVEL_URL}{path}",
            json=data or {},
            headers=_headers(),
            timeout=TIMEOUT,
        )
        return resp.json()
    except Exception as e:
        print(f"[laravel_api] POST {path} error: {e}")
        return {"success": False, "error": str(e)}


# ── Identity ──────────────────────────────────────────────
def identify_user(phone: str) -> dict:
    return _post("/api/bot/identify", {"phone": phone})


# ── Jadwal ────────────────────────────────────────────────
def get_jadwal_hari_ini() -> dict:
    return _get("/api/bot/jadwal/hari-ini")

def get_jadwal_minggu_ini() -> dict:
    return _get("/api/bot/jadwal/minggu-ini")


# ── Booking ───────────────────────────────────────────────
def get_booking_pending() -> dict:
    return _get("/api/bot/booking/pending")

def get_booking_hari_ini() -> dict:
    return _get("/api/bot/booking/hari-ini")

def create_booking(phone: str, lab_id: int, tanggal: str, slot_id: int, class_name: str, subject: str) -> dict:
    return _post("/api/bot/booking/create", {
        "phone":      phone,
        "lab_id":     lab_id,
        "tanggal":    tanggal,
        "slot_id":    slot_id,
        "class_name": class_name,
        "subject":    subject,
    })

def approve_booking(booking_id: int, approver_phone: str) -> dict:
    return _post(f"/api/bot/booking/{booking_id}/approve", {
        "approver_phone": approver_phone,
    })

def reject_booking(booking_id: int, approver_phone: str, alasan: str = "") -> dict:
    return _post(f"/api/bot/booking/{booking_id}/reject", {
        "approver_phone": approver_phone,
        "alasan":         alasan or "Ditolak oleh admin",
    })


# ── Labs ──────────────────────────────────────────────────
def get_labs() -> dict:
    return _get("/api/bot/labs")

def get_lab_slots(lab_id: int, tanggal: str) -> dict:
    """tanggal format: dd/mm/yyyy"""
    return _get(f"/api/bot/labs/{lab_id}/slots", params={"tanggal": tanggal})


# ── Sesi ──────────────────────────────────────────────────
def get_sesi_aktif() -> dict:
    return _get("/api/bot/sesi/aktif")