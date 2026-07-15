"""
Builder untuk membuat prompt jawaban AI.
"""

import json
from datetime import datetime, date
from typing import Any, Dict, List


def build_answer(user_input: str, tool_data: Dict[str, Any], decision: Dict[str, Any],
                  user_context: str, reasoning: str) -> str:
    """
    Bangun prompt untuk AI menjawab berdasarkan data tool.
    """

    # Custom encoder untuk handle datetime dari PostgreSQL
    class _Encoder(json.JSONEncoder):
        def default(self, obj):
            if isinstance(obj, (datetime, date)):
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


def build_user_context(history: List[Dict[str, Any]]) -> str:
    """
    Ekstrak informasi penting tentang user dari history percakapan.
    Ini yang membuat bot 'ingat' siapa user.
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
