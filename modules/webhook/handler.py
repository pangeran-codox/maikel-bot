"""
Webhook handler — terima event dari Laravel dan kirim notifikasi WA.

Event yang didukung:
- lab_session_created  → kirim link token ke guru
- booking_pending      → notif ke admin saja
"""

import os
from services.baileys import send_wa, send_wa_multi, get_admin_phones

LARAVEL_BASE_URL = os.getenv("LARAVEL_BASE_URL", "http://maikel.wazzgroup.com")


def handle(payload: dict) -> dict:
    event = payload.get("event", "")

    if event == "lab_session_created":
        return _handle_lab_session_created(payload)
    elif event == "booking_pending":
        return _handle_booking_pending(payload)
    else:
        print(f"[webhook] Event tidak dikenal: {event}")
        return {"success": False, "message": f"Event '{event}' tidak dikenal"}


def _handle_lab_session_created(payload: dict) -> dict:
    """Booking diapprove — kirim link token ke guru saja."""
    teacher_name  = payload.get("teacher_name", "Guru")
    teacher_phone = payload.get("teacher_phone", "")
    lab_name      = payload.get("lab_name", "Lab")
    session_start = payload.get("session_start", "-")
    session_end   = payload.get("session_end", "-")
    token         = payload.get("token", "")
    link          = payload.get("link", f"{LARAVEL_BASE_URL}/lab/{token}")

    results = []

    if teacher_phone:
        msg_guru = (
            f"Booking Lab Disetujui!\n\n"
            f"Halo {teacher_name},\n"
            f"Booking Anda telah disetujui.\n\n"
            f"Lab     : {lab_name}\n"
            f"Mulai   : {session_start}\n"
            f"Selesai : {session_end}\n\n"
            f"Link Kontrol Lab:\n"
            f"{link}\n\n"
            f"Link ini hanya bisa digunakan saat sesi dimulai."
        )
        result_guru = send_wa(teacher_phone, msg_guru)
        results.append({"to": "guru", "phone": teacher_phone, "result": result_guru})
        print(f"[webhook] Notif guru → {teacher_phone}")
    else:
        print(f"[webhook] teacher_phone kosong, skip notif guru")

    return {
        "success": True,
        "event":   "lab_session_created",
        "results": results,
    }


def _handle_booking_pending(payload: dict) -> dict:
    """Booking baru masuk — notif ke admin saja."""
    teacher_name  = payload.get("teacher_name", "Guru")
    teacher_phone = payload.get("teacher_phone", "-")
    lab_name      = payload.get("lab_name", "Lab")
    tanggal       = payload.get("booking_date", "-")
    slots         = payload.get("slots", "-")
    class_name    = payload.get("class_name", "-")
    subject_name  = payload.get("subject_name", "-")
    total_slots   = payload.get("total_slots", 1)
    booking_ids   = payload.get("booking_ids", [])

    ids_str  = ", ".join(str(i) for i in booking_ids) if booking_ids else "-"
    first_id = booking_ids[0] if booking_ids else "-"

    admin_phones = get_admin_phones()
    if not admin_phones:
        return {"success": False, "message": "Tidak ada admin phone terdaftar"}

    msg = (
        f"Booking Baru - Perlu Persetujuan\n\n"
        f"Guru     : {teacher_name}\n"
        f"HP       : {teacher_phone}\n"
        f"Lab      : {lab_name}\n"
        f"Tanggal  : {tanggal}\n"
        f"Waktu    : {slots}\n"
        f"Kelas    : {class_name}\n"
        f"Mapel    : {subject_name}\n"
        f"Slot     : {total_slots} slot\n"
        f"ID       : {ids_str}\n\n"
        f"Balas: setuju {first_id} atau tolak {first_id} [alasan]"
    )

    results = send_wa_multi(admin_phones, msg)
    print(f"[webhook] Notif pending → admin {admin_phones}")

    return {
        "success": True,
        "event":   "booking_pending",
        "results": results,
    }