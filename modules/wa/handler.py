"""
WA Command Handler — rule-based, support keyword dan menu angka.
Dipanggil dari webhook Fonnte atau Baileys.

Role:
  guru     → jadwal, slot kosong, booking
  admin/operator/owner → semua + pending, approve, reject, sesi
  teknisi  → status lab, sesi aktif
  unknown  → pesan tidak terdaftar
"""

from services.identity import get_identity, is_admin, is_guru, is_teknisi, is_known
from services.laravel_api import (
    get_jadwal_hari_ini, get_jadwal_minggu_ini,
    get_booking_pending, get_booking_hari_ini,
    get_sesi_aktif, get_labs, get_lab_slots,
    approve_booking, reject_booking,
)
from datetime import datetime
import re

# ── Hari dalam bahasa Indonesia ───────────────────────────
HARI = {
    "Monday": "Senin", "Tuesday": "Selasa", "Wednesday": "Rabu",
    "Thursday": "Kamis", "Friday": "Jumat", "Saturday": "Sabtu", "Sunday": "Minggu"
}


def handle(phone: str, text: str) -> str:
    """Entry point utama — identifikasi user lalu route command."""
    text    = text.strip()
    identity = get_identity(phone)
    role     = identity.get("role", "unknown")
    name     = identity.get("name", "")

    print(f"[wa] {phone} ({role}): {text}")

    # User tidak terdaftar
    if not is_known(identity):
        return (
            f"❌ Maaf, nomor Anda tidak terdaftar di sistem.\n"
            f"Hubungi admin untuk mendaftarkan nomor WA Anda."
        )

    # Normalize input
    text_lower = text.lower().strip()

    # ── Menu / Help ───────────────────────────────────────
    if text_lower in ("menu", "help", "halo", "hai", "hi", "start", "mulai", "0"):
        return _menu(identity)

    # ── Route berdasarkan role ────────────────────────────
    if is_guru(identity):
        return _handle_guru(text_lower, text, identity)

    if is_admin(identity):
        return _handle_admin(text_lower, text, identity)

    if is_teknisi(identity):
        return _handle_teknisi(text_lower, text, identity)

    return _menu(identity)


# ── MENU ──────────────────────────────────────────────────

def _menu(identity: dict) -> str:
    role = identity.get("role", "unknown")
    name = identity.get("name", "")

    if role == "guru":
        return (
            f"Halo {name}!\n\n"
            f"Menu Guru:\n"
            f"1. Jadwal hari ini\n"
            f"2. Jadwal minggu ini\n"
            f"3. Slot kosong hari ini\n"
            f"4. Slot kosong minggu ini\n"
            f"5. Booking lab\n"
            f"6. Status booking saya\n\n"
            f"Ketik angka atau keyword"
        )

    if role in ("admin", "operator", "owner"):
        return (
            f"Halo {name}!\n\n"
            f"Menu Admin:\n"
            f"1. Jadwal hari ini\n"
            f"2. Jadwal minggu ini\n"
            f"3. Booking pending\n"
            f"4. Booking hari ini\n"
            f"5. Sesi aktif\n"
            f"6. Setuju [id] - approve booking\n"
            f"7. Tolak [id] - tolak booking\n\n"
            f"Ketik angka atau keyword"
        )

    if role == "teknisi":
        return (
            f"Halo {name}!\n\n"
            f"Menu Teknisi:\n"
            f"1. Sesi aktif\n"
            f"2. Status lab\n\n"
            f"Ketik angka atau keyword"
        )

    return "Role tidak dikenali. Hubungi admin."


# ── HANDLER GURU ──────────────────────────────────────────

def _handle_guru(text_lower: str, text_orig: str, identity: dict) -> str:

    # Jadwal hari ini
    if text_lower in ("1", "jadwal hari ini", "jadwal", "jadwal today"):
        return _jadwal_hari_ini()

    # Jadwal minggu ini
    if text_lower in ("2", "jadwal minggu ini", "jadwal minggu", "jadwal seminggu"):
        return _jadwal_minggu_ini()

    # Slot kosong hari ini
    if text_lower in ("3", "slot kosong hari ini", "slot kosong", "slot", "kosong hari ini"):
        return _slot_kosong_hari_ini()

    # Slot kosong minggu ini
    if text_lower in ("4", "slot kosong minggu ini", "slot minggu", "kosong minggu"):
        return _slot_kosong_minggu_ini()

    # Booking
    if text_lower in ("5", "booking", "booking lab", "pesan lab"):
        return _info_booking()

    # Status booking saya
    if text_lower in ("6", "status booking", "booking saya", "status"):
        return _booking_hari_ini_guru(identity)

    # Default
    return (
        f"❓ Perintah tidak dikenali.\n"
        f"Ketik *menu* untuk melihat daftar perintah."
    )


# ── HANDLER ADMIN ─────────────────────────────────────────

def _handle_admin(text_lower: str, text_orig: str, identity: dict) -> str:

    # Jadwal hari ini
    if text_lower in ("1", "jadwal hari ini", "jadwal", "jadwal today"):
        return _jadwal_hari_ini()

    # Jadwal minggu ini
    if text_lower in ("2", "jadwal minggu ini", "jadwal minggu", "jadwal seminggu"):
        return _jadwal_minggu_ini()

    # Booking pending
    if text_lower in ("3", "pending", "booking pending", "antrian"):
        return _booking_pending()

    # Booking hari ini
    if text_lower in ("4", "booking hari ini", "booking today"):
        return _booking_hari_ini()

    # Sesi aktif
    if text_lower in ("5", "sesi", "sesi aktif", "sesi lab"):
        return _sesi_aktif()

    # Approve: "setuju 5" atau "approve 5"
    match = re.match(r'^(setuju|approve|acc)\s+(\d+)$', text_lower)
    if match:
        booking_id = int(match.group(2))
        return _approve_booking(booking_id, identity)

    # Reject: "tolak 5 alasan" atau "reject 5"
    match = re.match(r'^(tolak|reject|deny)\s+(\d+)(?:\s+(.+))?$', text_lower)
    if match:
        booking_id = int(match.group(2))
        alasan     = match.group(3) or "Ditolak oleh admin"
        return _reject_booking(booking_id, alasan, identity)

    # Default
    return (
        f"❓ Perintah tidak dikenali.\n"
        f"Ketik *menu* untuk melihat daftar perintah."
    )


# ── HANDLER TEKNISI ───────────────────────────────────────

def _handle_teknisi(text_lower: str, text_orig: str, identity: dict) -> str:

    if text_lower in ("1", "sesi", "sesi aktif"):
        return _sesi_aktif()

    if text_lower in ("2", "status lab", "lab"):
        return "🔧 Fitur status lab sedang dalam pengembangan."

    return (
        f"❓ Perintah tidak dikenali.\n"
        f"Ketik *menu* untuk melihat daftar perintah."
    )


# ── FUNGSI DATA ───────────────────────────────────────────

def _jadwal_hari_ini() -> str:
    try:
        data  = get_jadwal_hari_ini()
        items = data.get("data", [])
        hari  = HARI.get(data.get("day", ""), data.get("day", ""))
        tgl   = data.get("date", "")

        if not items:
            return f"📅 Tidak ada jadwal untuk hari ini ({hari}, {tgl})."

        lines = [f"📅 *Jadwal {hari}, {tgl}*\n"]
        for s in items:
            lines.append(
                f"🏫 *{s['lab_name']}*\n"
                f"   👤 {s['teacher_name']}\n"
                f"   👥 {s['class_name']} — {s['subject']}\n"
                f"   🕐 {s['start_time']}–{s['end_time']}\n"
            )
        return "\n".join(lines)

    except Exception as e:
        return f"❌ Gagal ambil jadwal: {e}"


def _jadwal_minggu_ini() -> str:
    try:
        data  = get_jadwal_minggu_ini()
        items = data.get("data", [])

        if not items:
            return "📅 Tidak ada jadwal minggu ini."

        # Kelompokkan per hari
        per_hari = {}
        for s in items:
            hari = HARI.get(s["day"], s["day"])
            per_hari.setdefault(hari, []).append(s)

        urutan = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"]
        lines  = ["📅 *Jadwal Minggu Ini*\n"]

        for hari in urutan:
            if hari not in per_hari:
                continue
            lines.append(f"*— {hari} —*")
            for s in per_hari[hari]:
                lines.append(
                    f"🏫 {s['lab_name']} | {s['start_time']}–{s['end_time']}\n"
                    f"   {s['teacher_name']} · {s['class_name']}"
                )
            lines.append("")

        return "\n".join(lines)

    except Exception as e:
        return f"❌ Gagal ambil jadwal: {e}"


def _slot_kosong_hari_ini() -> str:
    try:
        labs_data = get_labs()
        labs      = labs_data.get("data", [])
        today     = datetime.now().strftime("%d/%m/%Y")
        hari      = HARI.get(datetime.now().strftime("%A"), "")

        lines = [f"🟢 *Slot Kosong Hari Ini ({hari}, {today})*\n"]
        ada_kosong = False

        for lab in labs:
            slots_data = get_lab_slots(lab["id"], today)
            slots      = slots_data.get("data", [])
            kosong     = [s for s in slots if s["available"]]

            if kosong:
                ada_kosong = True
                lines.append(f"🏫 *{lab['name']}*")
                for s in kosong:
                    lines.append(f"   ✅ {s['name']} ({s['start_time']}–{s['end_time']})")
                lines.append("")

        if not ada_kosong:
            return f"😔 Tidak ada slot kosong hari ini ({today})."

        return "\n".join(lines)

    except Exception as e:
        return f"❌ Gagal ambil slot kosong: {e}"


def _slot_kosong_minggu_ini() -> str:
    try:
        labs_data = get_labs()
        labs      = labs_data.get("data", [])

        # Generate tanggal Senin-Sabtu minggu ini
        today    = datetime.now()
        monday   = today - __import__('datetime').timedelta(days=today.weekday())
        tanggals = []
        for i in range(6):
            d = monday + __import__('datetime').timedelta(days=i)
            tanggals.append((d.strftime("%d/%m/%Y"), HARI.get(d.strftime("%A"), "")))

        lines      = ["🟢 *Slot Kosong Minggu Ini*\n"]
        ada_kosong = False

        for tgl, hari in tanggals:
            slot_lines = []
            for lab in labs:
                slots_data = get_lab_slots(lab["id"], tgl)
                slots      = slots_data.get("data", [])
                kosong     = [s for s in slots if s["available"]]
                if kosong:
                    ada_kosong = True
                    slot_lines.append(f"  🏫 *{lab['name']}*")
                    for s in kosong:
                        slot_lines.append(f"     ✅ {s['name']} ({s['start_time']}–{s['end_time']})")

            if slot_lines:
                lines.append(f"*— {hari}, {tgl} —*")
                lines.extend(slot_lines)
                lines.append("")

        if not ada_kosong:
            return "😔 Tidak ada slot kosong minggu ini."

        return "\n".join(lines)

    except Exception as e:
        return f"❌ Gagal ambil slot kosong: {e}"


def _booking_pending() -> str:
    try:
        data  = get_booking_pending()
        items = data.get("data", [])

        if not items:
            return "✅ Tidak ada booking yang menunggu persetujuan."

        lines = [f"📋 *Booking Pending ({data.get('total', 0)})*\n"]
        for b in items:
            lines.append(
                f"🔖 *#{b['id']}* — {b['lab_name']}\n"
                f"   👤 {b['teacher_name']} ({b['teacher_phone']})\n"
                f"   📅 {b['booking_date']} | {b['start_time']}–{b['end_time']}\n"
                f"   👥 {b['class_name']} — {b['subject_name']}\n"
                f"   ✅ Balas: *setuju {b['id']}*\n"
                f"   ❌ Balas: *tolak {b['id']}*\n"
            )
        return "\n".join(lines)

    except Exception as e:
        return f"❌ Gagal ambil booking pending: {e}"


def _booking_hari_ini() -> str:
    try:
        data  = get_booking_hari_ini()
        items = data.get("data", [])
        tgl   = data.get("date", "")

        if not items:
            return f"📋 Tidak ada booking hari ini ({tgl})."

        STATUS = {"pending": "⏳", "approved": "✅", "rejected": "❌"}
        lines  = [f"📋 *Booking Hari Ini ({tgl})*\n"]
        for b in items:
            icon = STATUS.get(b["status"], "❓")
            lines.append(
                f"{icon} *{b['lab_name']}* — {b['start_time']}–{b['end_time']}\n"
                f"   👤 {b['teacher_name']} | {b['class_name']}\n"
            )
        return "\n".join(lines)

    except Exception as e:
        return f"❌ Gagal ambil booking: {e}"


def _booking_hari_ini_guru(identity: dict) -> str:
    try:
        data  = get_booking_hari_ini()
        items = data.get("data", [])
        name  = identity.get("name", "").lower()

        milik = [b for b in items if b.get("teacher_name", "").lower() == name]

        if not milik:
            return "📋 Anda tidak memiliki booking hari ini."

        lines = ["📋 *Booking Anda Hari Ini*\n"]
        STATUS = {"pending": "⏳ Menunggu", "approved": "✅ Disetujui", "rejected": "❌ Ditolak"}
        for b in milik:
            lines.append(
                f"🏫 *{b['lab_name']}*\n"
                f"   🕐 {b['start_time']}–{b['end_time']}\n"
                f"   👥 {b['class_name']} — {b['subject_name']}\n"
                f"   Status: {STATUS.get(b['status'], b['status'])}\n"
            )
        return "\n".join(lines)

    except Exception as e:
        return f"❌ Gagal ambil booking: {e}"


def _sesi_aktif() -> str:
    try:
        data  = get_sesi_aktif()
        items = data.get("data", [])

        if not items:
            return "🔕 Tidak ada sesi lab yang sedang aktif."

        lines = [f"🟢 *Sesi Lab Aktif ({data.get('total', 0)})*\n"]
        for s in items:
            checkin = "✅ Sudah check-in" if s["checked_in"] else "⏳ Belum check-in"
            lines.append(
                f"🏫 *{s['lab_name']}*\n"
                f"   👤 {s['teacher_name']}\n"
                f"   🕐 {s['session_start']}–{s['session_end']}\n"
                f"   ⏱ Sisa: {s['sisa_menit']} menit\n"
                f"   {checkin}\n"
            )
        return "\n".join(lines)

    except Exception as e:
        return f"❌ Gagal ambil sesi: {e}"


def _approve_booking(booking_id: int, identity: dict) -> str:
    try:
        phone  = identity.get("phone", "")
        result = approve_booking(booking_id, phone)

        if not result.get("success"):
            return f"❌ Gagal approve booking #{booking_id}: {result.get('message', '')}"

        return (
            f"✅ *Booking #{booking_id} Disetujui!*\n\n"
            f"👤 Guru: {result.get('teacher_name', '-')}\n"
            f"🏫 Lab: {result.get('lab_name', '-')}\n"
            f"🔑 Token: {result.get('session_token', '-')}"
        )

    except Exception as e:
        return f"❌ Error approve booking: {e}"


def _reject_booking(booking_id: int, alasan: str, identity: dict) -> str:
    try:
        phone  = identity.get("phone", "")
        result = reject_booking(booking_id, phone, alasan)

        if not result.get("success"):
            return f"❌ Gagal tolak booking #{booking_id}: {result.get('message', '')}"

        return (
            f"❌ *Booking #{booking_id} Ditolak*\n\n"
            f"👤 Guru: {result.get('teacher_name', '-')}\n"
            f"📝 Alasan: {alasan}"
        )

    except Exception as e:
        return f"❌ Error tolak booking: {e}"


def _info_booking() -> str:
    return (
        f"📝 *Cara Booking Lab via Web:*\n\n"
        f"1. Buka: maikel.wazzgroup.com\n"
        f"2. Pilih lab dan klik slot kosong\n"
        f"3. Isi form booking\n"
        f"4. Tunggu persetujuan admin via WA\n\n"
        f"_Notifikasi akan dikirim ke WA Anda_"
    )