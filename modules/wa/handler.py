"""
WA Command Handler — rule-based + AI mode session-based.
Dipanggil dari webhook Fonnte atau Baileys.

Role:
  guru     → jadwal, slot kosong, booking
  admin/operator/owner → semua + pending, approve, reject, sesi
  teknisi  → status lab, sesi aktif
  unknown  → pesan tidak terdaftar

AI Mode:
  Trigger : user ketik "bang"
  Stop    : user ketik "stop" atau "berhenti"
  Selama AI mode aktif → Groq jawab dengan data REAL dari sistem
  Groq TIDAK boleh mengarang data
"""

from services.identity import get_identity, is_admin, is_guru, is_teknisi, is_known
from services.laravel_api import (
    get_jadwal_hari_ini, get_jadwal_minggu_ini,
    get_booking_pending, get_booking_hari_ini,
    get_sesi_aktif, get_labs, get_lab_slots,
    approve_booking, reject_booking,
)
from datetime import datetime, timedelta
import re

# ── Hari dalam bahasa Indonesia ───────────────────────────
HARI = {
    "Monday": "Senin", "Tuesday": "Selasa", "Wednesday": "Rabu",
    "Thursday": "Kamis", "Friday": "Jumat", "Saturday": "Sabtu", "Sunday": "Minggu"
}

# ── AI Mode State ─────────────────────────────────────────
_ai_mode: dict = {}

AI_TRIGGERS = ("bang", "bang!", "hei bang", "hai bang")
AI_STOPS    = ("stop", "berhenti", "cukup", "keluar", "exit", "selesai")

AI_SYSTEM_PROMPT = """Kamu adalah asisten bot WhatsApp bernama "Bang" untuk sistem Lab Management dan monitoring Mikrotik.

ATURAN WAJIB:
1. Jawab HANYA berdasarkan DATA REAL yang disediakan di bawah — JANGAN PERNAH mengarang data
2. Jika data tidak tersedia atau kosong, katakan "Data tidak tersedia saat ini"
3. Hanya jawab topik: jadwal lab, booking lab, sesi lab, monitoring Mikrotik
4. Jika pertanyaan di luar topik, tolak sopan dan arahkan ke topik yang relevan
5. Jangan bocorkan password, token, atau data sensitif
6. Gunakan bahasa Indonesia yang natural dan ramah
7. Jawab singkat dan jelas"""


def handle(phone: str, text: str) -> str:
    """Entry point utama."""
    text     = text.strip()
    identity = get_identity(phone)
    role     = identity.get("role", "unknown")
    name     = identity.get("name", "")

    print(f"[wa] {phone} ({role}): {text}")

    if not is_known(identity):
        return (
            "❌ Maaf, nomor Anda tidak terdaftar di sistem.\n"
            "Hubungi admin untuk mendaftarkan nomor WA Anda."
        )

    text_lower = text.lower().strip()

    # ── Trigger AI mode ───────────────────────────────────
    if text_lower in AI_TRIGGERS:
        _ai_mode[phone] = True
        return (
            f"Halo {name}! 👋\n"
            "AI mode aktif. Silakan tanya apa saja seputar lab dan mikrotik.\n"
            "Ketik *stop* untuk kembali ke menu normal."
        )

    # ── Stop AI mode ──────────────────────────────────────
    if text_lower in AI_STOPS and _ai_mode.get(phone):
        _ai_mode[phone] = False
        # Hapus history saat AI mode dimatikan agar tidak bocor ke sesi berikutnya
        try:
            from services.database import clear_history
            clear_history(phone, module="ai")
        except Exception:
            pass
        return (
            f"Baik {name}, AI mode dinonaktifkan. 👍\n"
            "Ketik *menu* untuk melihat daftar perintah."
        )

    # ── AI mode aktif → Groq ──────────────────────────────
    if _ai_mode.get(phone):
        return _handle_ai(phone, text, text_lower, identity)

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


# ── AI Handler ────────────────────────────────────────────

def _build_context(text_lower: str, identity: dict) -> str:
    """
    Bangun konteks data real dari sistem berdasarkan keyword.
    Filter data sensitif sesuai role user.
    """
    context_parts = []
    role = identity.get("role", "unknown")

    # ── Mikrotik / Router ─────────────────────────────────
    if any(k in text_lower for k in ["mikrotik", "router", "internet", "isp", "monitor", "network"]):
        try:
            from services.router_manager import get_all_routers
            routers = get_all_routers(active_only=True)
            if routers:
                lines = ["=== DAFTAR ROUTER YANG DIMONITOR ==="]
                for r in routers:
                    lines.append(
                        f"- {r['name']} | Lokasi: {r.get('location', '-')} | "
                        f"IP: {r.get('host', '-')} | Mode: {r.get('monitor_mode', '-')} | "
                        f"ISP: {r.get('isp1_name') or '-'}"
                        + (f" & {r['isp2_name']}" if r.get('isp2_name') else "")
                    )
                context_parts.append("\n".join(lines))
        except Exception as e:
            context_parts.append(f"=== ROUTER === (gagal ambil data: {e})")

    # ── Resource / CPU / RAM ──────────────────────────────
    if any(k in text_lower for k in ["cpu", "ram", "memory", "resource", "beban", "uptime", "kondisi", "performa"]):
        try:
            from modules.mikrotik.service import get_all_routers_summary
            summaries = get_all_routers_summary()
            lines = ["=== STATUS RESOURCE ROUTER ==="]
            for s in summaries:
                if s.get("status") == "online":
                    lines.append(
                        f"- {s['router']} | CPU: {s['cpu_load']} | "
                        f"RAM: {s['ram_pct']}% | Uptime: {s['uptime']}"
                    )
                else:
                    lines.append(f"- {s['router']} | Status: OFFLINE")
            context_parts.append("\n".join(lines))
        except Exception as e:
            context_parts.append(f"=== RESOURCE === (gagal ambil data: {e})")

    # ── Jadwal ────────────────────────────────────────────
    if any(k in text_lower for k in ["jadwal", "schedule", "hari ini", "minggu"]):
        try:
            if "minggu" in text_lower:
                data  = get_jadwal_minggu_ini()
                items = data.get("data", [])
                lines = ["=== JADWAL MINGGU INI ==="]
                for s in items[:10]:
                    hari = HARI.get(s.get("day", ""), s.get("day", ""))
                    lines.append(
                        f"- {hari} | {s.get('lab_name')} | "
                        f"{s.get('teacher_name')} | "
                        f"{s.get('start_time')}–{s.get('end_time')}"
                    )
                if not items:
                    lines.append("Tidak ada jadwal minggu ini.")
            else:
                data  = get_jadwal_hari_ini()
                items = data.get("data", [])
                hari  = HARI.get(data.get("day", ""), "")
                tgl   = data.get("date", "")
                lines = [f"=== JADWAL HARI INI ({hari}, {tgl}) ==="]
                for s in items:
                    lines.append(
                        f"- {s.get('lab_name')} | {s.get('teacher_name')} | "
                        f"{s.get('class_name')} | "
                        f"{s.get('start_time')}–{s.get('end_time')}"
                    )
                if not items:
                    lines.append("Tidak ada jadwal hari ini.")
            context_parts.append("\n".join(lines))
        except Exception as e:
            context_parts.append(f"=== JADWAL === (gagal ambil data: {e})")

    # ── Booking Pending — hanya admin/operator/owner ──────
    if any(k in text_lower for k in ["booking", "pending", "antrian", "persetujuan"]):
        if role in ("admin", "operator", "owner"):
            try:
                data  = get_booking_pending()
                items = data.get("data", [])
                lines = [f"=== BOOKING PENDING ({data.get('total', 0)}) ==="]
                for b in items[:5]:
                    lines.append(
                        f"- #{b['id']} | {b['lab_name']} | {b['teacher_name']} | "
                        f"{b['booking_date']} | {b['start_time']}–{b['end_time']}"
                    )
                if not items:
                    lines.append("Tidak ada booking pending.")
                context_parts.append("\n".join(lines))
            except Exception as e:
                context_parts.append(f"=== BOOKING === (gagal ambil data: {e})")
        else:
            context_parts.append("=== BOOKING PENDING === (akses ditolak: hanya untuk admin)")

    # ── Sesi Aktif ────────────────────────────────────────
    if any(k in text_lower for k in ["sesi", "aktif", "sedang pakai", "sedang digunakan"]):
        try:
            data  = get_sesi_aktif()
            items = data.get("data", [])
            lines = [f"=== SESI AKTIF ({data.get('total', 0)}) ==="]
            for s in items:
                lines.append(
                    f"- {s['lab_name']} | {s['teacher_name']} | "
                    f"{s['session_start']}–{s['session_end']} | "
                    f"Sisa: {s['sisa_menit']} menit"
                )
            if not items:
                lines.append("Tidak ada sesi aktif saat ini.")
            context_parts.append("\n".join(lines))
        except Exception as e:
            context_parts.append(f"=== SESI === (gagal ambil data: {e})")

    if not context_parts:
        return "Tidak ada data spesifik yang relevan untuk pertanyaan ini."

    return "\n\n".join(context_parts)


def _handle_ai(phone: str, text: str, text_lower: str, identity: dict) -> str:
    """Handle pesan saat AI mode aktif via Groq dengan data real."""
    try:
        from core.ai_engine import chat
        from services.database import load_history, save_message

        role = identity.get("role", "unknown")
        name = identity.get("name", "")

        # Ambil data real berdasarkan keyword
        context = _build_context(text_lower, identity)

        # System prompt + data real + info user
        system = (
            AI_SYSTEM_PROMPT + "\n\n"
            "DATA REAL DARI SISTEM (gunakan HANYA data ini, jangan mengarang):\n"
            f"{context}\n\n"
            f"User saat ini: {name} (role: {role})"
        )

        # History percakapan (max 10 pesan)
        history  = load_history(phone, limit=10, module="ai")
        messages = [{"role": h["role"], "content": h["content"]} for h in history]
        messages.append({"role": "user", "content": text})

        # Simpan pesan user
        save_message(phone, "user", text, module="ai")

        # Panggil Groq
        response = chat(messages, system, stream=False)

        # Validasi response tidak kosong
        if not response or not response.strip():
            return "❌ AI tidak memberikan respons. Coba tanya lagi."

        # Simpan response
        save_message(phone, "assistant", response, module="ai")

        return response

    except Exception as e:
        print(f"[wa] Error AI handler: {e}")
        _ai_mode[phone] = False
        return (
            "❌ AI mode error, kembali ke menu normal.\n"
            "Ketik *menu* untuk melihat daftar perintah."
        )


# ── MENU ──────────────────────────────────────────────────

def _menu(identity: dict) -> str:
    role = identity.get("role", "unknown")
    name = identity.get("name", "")

    if role == "guru":
        return (
            f"Halo {name}!\n\n"
            "Menu Guru:\n"
            "1. Jadwal hari ini\n"
            "2. Jadwal minggu ini\n"
            "3. Slot kosong hari ini\n"
            "4. Slot kosong minggu ini\n"
            "5. Booking lab\n"
            "6. Status booking saya\n\n"
            "Ketik angka atau keyword\n"
            "Ketik *bang* untuk tanya ke AI 🤖"
        )

    if role in ("admin", "operator", "owner"):
        return (
            f"Halo {name}!\n\n"
            "Menu Admin:\n"
            "1. Jadwal hari ini\n"
            "2. Jadwal minggu ini\n"
            "3. Booking pending\n"
            "4. Booking hari ini\n"
            "5. Sesi aktif\n"
            "6. Setuju [id] - approve booking\n"
            "7. Tolak [id] - tolak booking\n\n"
            "Ketik angka atau keyword\n"
            "Ketik *bang* untuk tanya ke AI 🤖"
        )

    if role == "teknisi":
        return (
            f"Halo {name}!\n\n"
            "Menu Teknisi:\n"
            "1. Sesi aktif\n"
            "2. Status lab\n\n"
            "Ketik angka atau keyword\n"
            "Ketik *bang* untuk tanya ke AI 🤖"
        )

    return "Role tidak dikenali. Hubungi admin."


# ── HANDLER GURU ──────────────────────────────────────────

def _handle_guru(text_lower: str, text_orig: str, identity: dict) -> str:

    if text_lower in ("1", "jadwal hari ini", "jadwal", "jadwal today"):
        return _jadwal_hari_ini()

    if text_lower in ("2", "jadwal minggu ini", "jadwal minggu", "jadwal seminggu"):
        return _jadwal_minggu_ini()

    if text_lower in ("3", "slot kosong hari ini", "slot kosong", "slot", "kosong hari ini"):
        return _slot_kosong_hari_ini()

    if text_lower in ("4", "slot kosong minggu ini", "slot minggu", "kosong minggu"):
        return _slot_kosong_minggu_ini()

    if text_lower in ("5", "booking", "booking lab", "pesan lab"):
        return _info_booking()

    if text_lower in ("6", "status booking", "booking saya", "status"):
        return _booking_hari_ini_guru(identity)

    return (
        "❓ Perintah tidak dikenali.\n"
        "Ketik *menu* untuk melihat daftar perintah.\n"
        "Ketik *bang* untuk tanya ke AI 🤖"
    )


# ── HANDLER ADMIN ─────────────────────────────────────────

def _handle_admin(text_lower: str, text_orig: str, identity: dict) -> str:

    if text_lower in ("1", "jadwal hari ini", "jadwal", "jadwal today"):
        return _jadwal_hari_ini()

    if text_lower in ("2", "jadwal minggu ini", "jadwal minggu", "jadwal seminggu"):
        return _jadwal_minggu_ini()

    if text_lower in ("3", "pending", "booking pending", "antrian"):
        return _booking_pending()

    if text_lower in ("4", "booking hari ini", "booking today"):
        return _booking_hari_ini()

    if text_lower in ("5", "sesi", "sesi aktif", "sesi lab"):
        return _sesi_aktif()

    match = re.match(r'^(setuju|approve|acc)\s+(\d+)$', text_lower)
    if match:
        booking_id = int(match.group(2))
        return _approve_booking(booking_id, identity)

    match = re.match(r'^(tolak|reject|deny)\s+(\d+)(?:\s+(.+))?$', text_lower)
    if match:
        booking_id = int(match.group(2))
        alasan     = match.group(3) or "Ditolak oleh admin"
        return _reject_booking(booking_id, alasan, identity)

    return (
        "❓ Perintah tidak dikenali.\n"
        "Ketik *menu* untuk melihat daftar perintah.\n"
        "Ketik *bang* untuk tanya ke AI 🤖"
    )


# ── HANDLER TEKNISI ───────────────────────────────────────

def _handle_teknisi(text_lower: str, text_orig: str, identity: dict) -> str:

    if text_lower in ("1", "sesi", "sesi aktif"):
        return _sesi_aktif()

    if text_lower in ("2", "status lab", "lab"):
        return "🔧 Fitur status lab sedang dalam pengembangan."

    return (
        "❓ Perintah tidak dikenali.\n"
        "Ketik *menu* untuk melihat daftar perintah.\n"
        "Ketik *bang* untuk tanya ke AI 🤖"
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
        labs_data  = get_labs()
        labs       = labs_data.get("data", [])
        today      = datetime.now().strftime("%d/%m/%Y")
        hari       = HARI.get(datetime.now().strftime("%A"), "")
        lines      = [f"🟢 *Slot Kosong Hari Ini ({hari}, {today})*\n"]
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
        labs_data  = get_labs()
        labs       = labs_data.get("data", [])
        today      = datetime.now()
        monday     = today - timedelta(days=today.weekday())  # FIX: pakai timedelta langsung

        lines      = ["🟢 *Slot Kosong Minggu Ini*\n"]
        ada_kosong = False

        for i in range(6):
            d   = monday + timedelta(days=i)
            tgl = d.strftime("%d/%m/%Y")
            hari = HARI.get(d.strftime("%A"), "")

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

        lines  = ["📋 *Booking Anda Hari Ini*\n"]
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
        "📝 *Cara Booking Lab via Web:*\n\n"
        "1. Buka: maikel.wazzgroup.com\n"
        "2. Pilih lab dan klik slot kosong\n"
        "3. Isi form booking\n"
        "4. Tunggu persetujuan admin via WA\n\n"
        "_Notifikasi akan dikirim ke WA Anda_"
    )