"""
Decision Engine v2 — Tool Calling pattern yang lebih cerdas.
Fix: follow-up detection, anti-halusinasi, user memory, intent akurat, transparansi.
"""

import json
from core import ai_engine, memory
from core.config import PERSONAS


# ── Tool Registry ─────────────────────────────────────────
TOOLS = {
    "get_resource": {
        "description": "Resource router: CPU, RAM, uptime, storage, board name, versi ROS.",
        "keywords":    ["cpu", "ram", "memory", "uptime", "spesifikasi", "board", "versi", "ros", "kapasitas", "kuat", "beban"],
    },
    "get_interfaces": {
        "description": "Interface jaringan: status running/down, bandwidth TX/RX real-time.",
        "keywords":    ["interface", "bandwidth", "traffic", "down", "up", "mati", "nyala", "putus", "ether", "wlan", "kecepatan", "speed"],
    },
    "get_pppoe_active": {
        "description": "PPPoE session aktif: nama user, IP, uptime koneksi.",
        "keywords":    ["pppoe", "ppp", "user aktif", "pelanggan aktif", "online", "session", "koneksi aktif"],
    },
    "get_arp_table": {
        "description": "ARP table & IP address: perangkat terhubung, MAC address.",
        "keywords":    ["arp", "mac", "perangkat", "device", "terhubung", "siapa saja", "ip tabel"],
    },
    "get_ip_addresses": {
        "description": "IP address yang terpasang di router.",
        "keywords":    ["ip address", "subnet", "network", "alamat ip"],
    },
    "get_full_summary": {
        "description": "Semua data sekaligus: resource, interface, PPPoE, ARP, IP.",
        "keywords":    ["summary", "laporan", "semua", "keseluruhan", "status", "kondisi", "cek semua", "monitor"],
    },
    "get_all_routers_summary": {
        "description": "Summary semua router Mikrotik sekaligus: status online/offline, CPU, RAM, user aktif, interface down.",
        "keywords":    ["semua router", "semua mikrotik", "semua cabang", "overview", "laporan semua", "status semua router"],
    },
    "get_routers_list": {
        "description": "Daftar semua router Mikrotik yang terdaftar di sistem.",
        "keywords":    ["daftar router", "list router", "router apa saja", "mikrotik mana saja"],
    },
    "add_router": {
        "description": "Tambah router Mikrotik baru ke database. Butuh: name, host, port, username, password, location, description.",
        "keywords":    ["tambah router", "daftarkan router", "tambah mikrotik", "router baru", "daftarkan mikrotik"],
    },
    "update_router": {
        "description": "Update data router yang sudah ada: lokasi, password, host, port, deskripsi, dll.",
        "keywords":    ["update router", "ganti lokasi", "ubah router", "edit router", "update mikrotik", "ganti password router", "ubah host"],
    },
    "delete_router": {
        "description": "Hapus (nonaktifkan) router dari database.",
        "keywords":    ["hapus router", "delete router", "nonaktifkan router", "remove mikrotik"],
    },
    "none": {
        "description": "Tidak perlu data Mikrotik — pertanyaan umum atau data sudah ada di history.",
        "keywords":    [],
    },
}

FOLLOWUP_WORDS = {"ya", "mau", "iya", "ok", "oke", "boleh", "silakan", "lanjut", "cek", "coba", "lihat", "show", "yuk", "gas", "detail", "rincian", "lengkap", "semua", "tampilkan"}


# ── User Context Builder ──────────────────────────────────
def _build_user_context(history: list) -> str:
    """
    Ekstrak informasi penting tentang user dari history percakapan.
    Ini yang bikin bot 'ingat' siapa user.
    """
    if not history:
        return ""

    context_parts = []

    # Cari nama user jika disebutkan
    for msg in history:
        content = msg.get("content", "").lower()
        if msg["role"] == "user":
            if "nama ku" in content or "nama saya" in content or "aku adalah" in content:
                context_parts.append(f"User menyebut namanya: {msg['content'][:100]}")
            if "aku yang buat" in content or "aku owner" in content or "aku admin" in content:
                context_parts.append("User mengklaim sebagai pembuat/owner bot ini")

    # Ambil topik yang sudah dibahas
    topics = []
    for msg in history[-10:]:
        if msg["role"] == "assistant" and any(kw in msg["content"].lower()
            for kw in ["pppoe", "interface", "bandwidth", "cpu", "ram", "uptime"]):
            topics.append(msg["content"][:80])

    if topics:
        context_parts.append(f"Topik yang sudah dibahas: {'; '.join(topics[-3:])}")

    return "\n".join(context_parts) if context_parts else ""


# ── Follow-up Detection ───────────────────────────────────
def _detect_followup(user_input: str, history: list) -> dict:
    """
    Deteksi apakah user follow-up dari saran sebelumnya.
    Return: {"is_followup": bool, "suggested_tool": str, "suggested_action": str}
    """
    text = user_input.lower().strip()

    # Cek apakah input singkat / kata konfirmasi
    is_short = text in FOLLOWUP_WORDS or len(text.split()) <= 3

    if not is_short or not history:
        return {"is_followup": False, "suggested_tool": "", "suggested_action": ""}

    # Cari saran terakhir dari bot
    last_suggestion = ""
    last_tool       = ""
    for msg in reversed(history):
        if msg["role"] == "assistant" and "💡" in msg["content"]:
            for line in msg["content"].split("\n"):
                if "💡" in line:
                    last_suggestion = line.strip()
                    break
            break

    if not last_suggestion:
        return {"is_followup": False, "suggested_tool": "", "suggested_action": ""}

    # Map saran ke tool yang tepat
    suggestion_lower = last_suggestion.lower()
    tool_hints = {
        "interface":   "get_interfaces",
        "bandwidth":   "get_interfaces",
        "down":        "get_interfaces",
        "pppoe":       "get_pppoe_active",
        "pelanggan":   "get_pppoe_active",
        "user":        "get_pppoe_active",
        "cpu":         "get_resource",
        "ram":         "get_resource",
        "uptime":      "get_resource",
        "resource":    "get_resource",
        "kapasitas":   "get_resource",
        "arp":         "get_arp_table",
        "perangkat":   "get_arp_table",
        "ip":          "get_ip_addresses",
        "summary":     "get_full_summary",
        "semua":       "get_full_summary",
    }

    for hint, tool in tool_hints.items():
        if hint in suggestion_lower:
            last_tool = tool
            break

    if not last_tool:
        last_tool = "get_full_summary"

    return {
        "is_followup":      True,
        "suggested_tool":   last_tool,
        "suggested_action": last_suggestion,
    }


# ── Tool Selection via AI ─────────────────────────────────
def _select_tools(user_input: str, history: list, followup: dict, user_context: str) -> dict:
    """AI pilih tool yang tepat berdasarkan konteks lengkap."""

    tools_desc = "\n".join(
        f"- {name}: {data['description']}"
        for name, data in TOOLS.items()
    )

    history_summary = ""
    if history:
        last = history[-6:]
        history_summary = "Percakapan terakhir:\n" + "\n".join(
            f"  [{m['role']}]: {m['content'][:150]}" for m in last
        )

    followup_note = ""
    if followup["is_followup"]:
        followup_note = (
            f"\n⚡ FOLLOW-UP DETECTED: User menjawab singkat '{user_input}' "
            f"sebagai konfirmasi dari saran: '{followup['suggested_action']}'\n"
            f"→ Gunakan tool: {followup['suggested_tool']}\n"
        )

    user_ctx_note = f"\nKonteks user:\n{user_context}\n" if user_context else ""

    prompt = f"""Kamu adalah decision engine AI untuk sistem monitoring Mikrotik RT/RW Net.

{history_summary}
{user_ctx_note}
{followup_note}
Input user: "{user_input}"

Tools tersedia:
{tools_desc}

ATURAN KETAT:
1. Kalau follow-up detected → WAJIB pakai suggested tool, jangan override
2. Kalau user minta "detail/rincian/lengkap" → WAJIB ambil data real lagi, JANGAN elaborasi dari memory
3. Kalau pertanyaan tentang jaringan/Mikrotik → WAJIB ambil data real, jangan "none"
4. Kalau ambigu antara 2 topik → pilih keduanya
5. "none" HANYA untuk basa-basi atau pertanyaan non-teknis yang tidak butuh data Mikrotik
6. suggested_actions harus ACTIONABLE dan NATURAL (bukan nama fungsi teknis)
   ✅ "pantau bandwidth interface ether1"
   ✅ "cek siapa user yang paling lama online"
   ✅ "lihat interface mana yang down"
   ❌ "get_interfaces()" — jangan sebut nama fungsi
   ❌ "cek bandwidth per user PPPoE" — data ini TIDAK ADA di RouterOS
   ❌ "cek device type pelanggan" — data ini TIDAK ADA di RouterOS

Jawab HANYA JSON valid:
{{
  "tools": ["tool1", "tool2"],
  "reasoning": "alasan singkat kenapa pilih tool ini",
  "needs_clarification": false,
  "clarification_question": "",
  "suggested_actions": ["saran tindak lanjut yang natural — JANGAN sebut field yang tidak ada seperti device/brand/model"]
}}"""

    raw = ai_engine.chat(
        [{"role": "user", "content": prompt}],
        "Kamu adalah decision engine. Jawab HANYA JSON valid tanpa teks lain.",
        stream=False,
    )

    try:
        clean = raw.strip().strip("```json").strip("```").strip()
        return json.loads(clean)
    except Exception:
        # Fallback
        tool = followup["suggested_tool"] if followup["is_followup"] else "get_full_summary"
        return {
            "tools":                  [tool],
            "reasoning":              "fallback — gagal parse JSON",
            "needs_clarification":    False,
            "clarification_question": "",
            "suggested_actions":      [],
        }


# ── Router Auto-Detect ───────────────────────────────────
def _detect_router_from_input(user_input: str, session_id: str = None) -> str | None:
    """
    Deteksi nama router dari input user.
    Prioritas:
    1. Exact match nama router
    2. Match lokasi router
    3. AI inference dari konteks
    4. Return None (pakai router aktif saat ini)
    """
    try:
        from services.router_manager import get_all_routers, get_active_router
        routers = get_all_routers()
        if not routers:
            return None

        text = user_input.lower().strip()

        # Priority 1: Exact match nama router
        for r in routers:
            if r["name"].lower() in text:
                return r["name"]

        # Priority 2: Match lokasi (lebih fleksibel)
        for r in routers:
            loc = (r.get("location") or "").lower()
            if not loc:
                continue
            # Split lokasi jadi kata-kata dan cek tiap kata
            loc_words = [w for w in loc.split() if len(w) > 3]
            if any(w in text for w in loc_words):
                return r["name"]

        # Priority 3: Tidak ada yang match → return None (jangan switch)
        return None

    except Exception:
        return None


# ── Router CRUD Handlers ─────────────────────────────────
def _parse_router_from_input(user_input):
    import re
    def extract(patterns, default=""):
        for pat in patterns:
            m = re.search(pat, user_input, re.IGNORECASE)
            if m:
                return m.group(1).strip()
        return default
    port_raw = extract([r"port[:\s:]+(\d+)"], "8728")
    try:
        port = int(port_raw)
    except Exception:
        port = 8728
    return {
        "name":        extract([r"nama[:\s:]+(\S+)", r"router[\s:]+(\S+)", r"name[\s:]+(\S+)"]),
        "host":        extract([r"host[\s:]+([\d.]+)", r"ip[\s:]+([\d.]+)"]),
        "port":        port,
        "username":    extract([r"user(?:name)?[\s:]+(\S+)", r"login[\s:]+(\S+)"], "admin"),
        "password":    extract([r"pass(?:word)?[\s:]+(\S+)", r"sandi[\s:]+(\S+)"]),
        "location":    extract([r"lokasi[\s:]+([^,]+)", r"location[\s:]+([^,]+)"]).strip(),
        "description": extract([r"deskripsi[\s:]+([^,]+)", r"keterangan[\s:]+([^,]+)"]).strip(),
    }


def _parse_update_fields(user_input):
    import re
    router_name = ""
    for pat in [r"router[\s:]+(\S+)", r"mikrotik[\s:]+(\S+)"]:
        m = re.search(pat, user_input, re.IGNORECASE)
        if m:
            router_name = m.group(1).strip()
            break
    fields = {}
    checks = [
        ("location",    [r"lokasi.+?(?:jadi|menjadi|ke)[\s:]+([^,]+)",
                         r"(?:ganti|ubah).+lokasi.+(?:jadi|menjadi|ke)[\s:]+([^,]+)"]),
        ("password",    [r"pass(?:word)?.+?(?:jadi|menjadi|ke)[\s:]+(\S+)"]),
        ("host",        [r"host.+?(?:jadi|menjadi|ke)[\s:]+([\d.]+)"]),
        ("port",        [r"port.+?(?:jadi|menjadi|ke)[\s:]+(\d+)"]),
        ("username",    [r"user(?:name)?.+?(?:jadi|menjadi|ke)[\s:]+(\S+)"]),
        ("description", [r"deskripsi.+?(?:jadi|menjadi|ke)[\s:]+([^,]+)"]),
        ("is_active",   [r"(aktifkan|nonaktifkan|enable|disable)"]),
    ]
    for field, patterns in checks:
        for pat in patterns:
            m = re.search(pat, user_input, re.IGNORECASE)
            if m:
                val = m.group(1).strip()
                if field == "is_active":
                    fields[field] = val.lower() in ["aktifkan", "enable"]
                elif field == "port":
                    fields[field] = int(val)
                else:
                    fields[field] = val
                break
    return router_name, fields


def _handle_add_router(user_input):
    from services.router_manager import add_router, get_router
    params  = _parse_router_from_input(user_input)
    missing = []
    if not params["name"]:     missing.append("nama")
    if not params["host"]:     missing.append("host/IP")
    if not params["password"]: missing.append("password")
    if missing:
        return {"status": "error", "message": f"Data kurang: {', '.join(missing)}",
                "example": "tambah router rt02 host 192.168.2.1 port 8728 password admin123 lokasi RT 02"}
    if get_router(params["name"]):
        return {"status": "error", "message": f"Router '{params['name']}' sudah ada."}
    result = add_router(**params)
    return {"status": "success", "message": f"Router '{params['name']}' berhasil ditambahkan!", "router": result}


def _handle_update_router(user_input):
    from services.router_manager import update_router, get_router, get_all_routers
    router_name, fields = _parse_update_fields(user_input)
    if not router_name:
        routers = get_all_routers()
        if len(routers) == 1:
            router_name = routers[0]["name"]
        else:
            return {"status": "error", "message": "Sebutkan nama router yang mau diupdate.",
                    "routers": [r["name"] for r in routers]}
    if not get_router(router_name):
        return {"status": "error", "message": f"Router '{router_name}' tidak ditemukan."}
    if not fields:
        return {"status": "error", "message": "Tidak ada field yang diupdate.",
                "example": "ganti lokasi router main jadi Rumah"}
    result = update_router(router_name, **fields)
    return {"status": "success", "message": f"Router '{router_name}' berhasil diupdate!", 
            "updated": fields, "router": result}


def _handle_delete_router(user_input):
    import re
    from services.router_manager import delete_router, get_router
    router_name = ""
    for pat in [r"router[\s:]+(\S+)", r"hapus[\s]+(\S+)", r"delete[\s]+(\S+)"]:
        m = re.search(pat, user_input, re.IGNORECASE)
        if m:
            router_name = m.group(1).strip()
            break
    if not router_name:
        return {"status": "error", "message": "Sebutkan nama router yang mau dihapus."}
    if not get_router(router_name):
        return {"status": "error", "message": f"Router '{router_name}' tidak ditemukan."}
    delete_router(router_name)
    return {"status": "success", "message": f"Router '{router_name}' berhasil dinonaktifkan."}


# ── Tool Executor ─────────────────────────────────────────
def _execute_tools(tool_names: list, session_id: str = None, user_input: str = "") -> dict:
    from modules.mikrotik import service

    # Ambil router aktif dari session
    try:
        from services.router_manager import get_active_router, get_all_routers, set_active_router
        active_router = get_active_router(session_id) if session_id else None

        # Auto-detect router dari input pakai AI
        if user_input:
            detected = _detect_router_from_input(user_input, session_id)
            if detected and detected != active_router:
                active_router = detected
                if session_id:
                    set_active_router(session_id, active_router)
    except Exception:
        active_router = None

    def _wrap(fn):
        """Wrap fungsi service agar pakai router aktif."""
        def wrapped():
            return fn(active_router)
        return wrapped

    tool_map = {
        "get_resource":            _wrap(service.get_resource),
        "get_interfaces":          _wrap(service.get_interfaces),
        "get_pppoe_active":        _wrap(service.get_pppoe_active),
        "get_arp_table":           _wrap(service.get_arp_table),
        "get_ip_addresses":        _wrap(service.get_ip_addresses),
        "get_full_summary":        _wrap(service.get_full_summary),
        "get_all_routers_summary": service.get_all_routers_summary,
        "get_routers_list":        lambda: get_all_routers(),
        "add_router":              lambda: _handle_add_router(user_input),
        "update_router":           lambda: _handle_update_router(user_input),
        "delete_router":           lambda: _handle_delete_router(user_input),
    }

    results = {}
    errors  = []

    for name in tool_names:
        if name == "none" or name not in tool_map:
            continue
        try:
            results[name] = tool_map[name]()
        except Exception as e:
            errors.append(f"{name}: {str(e)}")

    if errors:
        results["_errors"] = errors

    return results


# ── Answer Builder ────────────────────────────────────────
def _build_answer(user_input: str, tool_data: dict, decision: dict,
                  user_context: str, reasoning: str) -> str:

    # Custom encoder untuk handle datetime dari PostgreSQL
    class _Encoder(json.JSONEncoder):
        def default(self, obj):
            import datetime
            if isinstance(obj, (datetime.datetime, datetime.date)):
                return obj.isoformat()
            return super().default(obj)

    data_json    = json.dumps(tool_data, ensure_ascii=False, indent=2, cls=_Encoder)
    suggestions  = decision.get("suggested_actions", [])
    suggest_text = ""
    if suggestions:
        suggest_text = (
            f"\n\nDi akhir jawaban, tambahkan SATU saran tindak lanjut yang paling relevan dari: {suggestions}\n"
            "Format saran: '💡 Mau aku [aksi]?' — tulis natural, bukan nama fungsi teknis.\n"
         "PENTING: Saran harus berdasarkan data yang BENAR-BENAR ADA di RouterOS API.\n"
         "DILARANG sarankan:\n"
         "  - bandwidth per user PPPoE (tidak ada di RouterOS)\n"
         "  - device type / brand / model (tidak ada)\n"
         "  - grafik / chart / visualisasi (tidak bisa di terminal)\n"
         "  - total TX/RX historis GB/MB (RouterOS hanya punya real-time bps)\n"
         "  - connected devices per interface (tidak ada)"
        )

    user_ctx = f"\nKonteks tentang user:\n{user_context}\n" if user_context else ""

    # Buat daftar field yang tersedia dari data
    available_fields = []
    for tool_name, tool_result in tool_data.items():
        if tool_name.startswith("_"):
            continue
        if isinstance(tool_result, list) and tool_result:
            available_fields += list(tool_result[0].keys())
        elif isinstance(tool_result, dict):
            available_fields += list(tool_result.keys())
    available_fields = list(set(available_fields))

    return (
        f"User bilang: '{user_input}'\n"
        f"{user_ctx}\n"
        f"Data REAL-TIME dari Mikrotik:\n```json\n{data_json}\n```\n\n"
        f"Field yang TERSEDIA di data: {available_fields}\n"
        f"[Tool yang dipakai: {reasoning}]\n\n"
        "Kamu adalah Maikel — asisten jaringan RT/RW Net. Panggil user 'abang'.\n"
        "Jawab singkat dan to the point.\n"
        "⚠️ Kalau ada kondisi kritis → sebutkan di AWAL.\n"
        "🚫 ATURAN MUTLAK: Hanya tampilkan data yang ADA di JSON. \n"
        "🚫 Dilarang menambahkan field apapun yang tidak ada di daftar available_fields di atas.\n"
        "🚫 Field 'device', 'brand', 'model', 'type' TIDAK ADA — jangan sebut, jangan tebak, jangan karang.\n"
        "✅ Kalau user minta field yang tidak ada → jawab 'Data tersebut tidak tersedia di Mikrotik'.\n"
        f"{suggest_text}"
    )


# ── Main Entry Point ──────────────────────────────────────
def process(user_input: str, session_id: str) -> str:
    """Main entry point decision engine v2."""
    history     = memory.load(session_id)
    api_hist    = memory.to_api_format(history)

    # Bangun konteks user dari history
    user_context = _build_user_context(api_hist)

    # Deteksi follow-up
    followup = _detect_followup(user_input, api_hist)

    # AI pilih tool
    decision = _select_tools(user_input, api_hist, followup, user_context)
    reasoning = decision.get("reasoning", "")

    # Tanya balik kalau ambigu
    if decision.get("needs_clarification") and decision.get("clarification_question"):
        clarification = decision["clarification_question"]
        memory.append(session_id, "user", user_input, "mikrotik")
        memory.append(session_id, "assistant", clarification, "mikrotik")
        print(f"\n🤖 Bot: {clarification}\n")
        return clarification

    tool_names = decision.get("tools", ["get_full_summary"])

    # Kalau tidak perlu data Mikrotik
    if tool_names == ["none"] or not tool_names:
        memory.append(session_id, "user", user_input, "general")
        api_hist.append({"role": "user", "content": user_input})

        system = PERSONAS["default"]
        if user_context:
            system += f"\n\nKonteks user yang perlu diingat:\n{user_context}"

        print("\n🤖 Bot: ", end="", flush=True)
        response = ai_engine.chat(api_hist, system, stream=True)
        memory.append(session_id, "assistant", response, "general")
        return response

    # Eksekusi tools
    tool_data = _execute_tools(tool_names, session_id, user_input)

    # Generate jawaban
    answer_prompt = _build_answer(user_input, tool_data, decision, user_context, reasoning)

    print("\n🤖 Bot: ", end="", flush=True)
    response = ai_engine.chat(
        api_hist + [{"role": "user", "content": answer_prompt}],
        PERSONAS["mikrotik_expert"],
        stream=True,
    )

    memory.append(session_id, "user", user_input, "mikrotik")
    memory.append(session_id, "assistant", response, "mikrotik")
    return response