"""
Decision Engine v2 — Tool Calling pattern yang lebih cerdas.
Entry point tetap `process()` untuk backward compatibility.
"""

import json
from typing import Any, Dict, List, Optional

from core import ai_engine, memory
from core.config import PERSONAS
from .tools import TOOLS, get_tool_map
from .followup import detect_followup, FOLLOWUP_WORDS
from .router_detector import detect_router_from_input
from .answer_builder import build_answer, build_user_context
from .router_crud import (
    _parse_router_from_input,
    _parse_update_fields,
    _handle_add_router,
    _handle_update_router,
    _handle_delete_router,
)

# Backward compatibility aliases
_build_user_context = build_user_context
_detect_followup = detect_followup
_detect_router_from_input = detect_router_from_input
_build_answer = build_answer

__all__ = [
    "process",
    "TOOLS",
    "FOLLOWUP_WORDS",
    "_build_user_context",
    "_detect_followup",
    "_select_tools",
    "_detect_router_from_input",
    "_parse_router_from_input",
    "_parse_update_fields",
    "_handle_add_router",
    "_handle_update_router",
    "_handle_delete_router",
    "_execute_tools",
    "_build_answer",
    "build_answer",
    "build_user_context",
    "detect_followup",
    "detect_router_from_input",
    "get_tool_map",
]


def _select_tools(user_input: str, history: List[Dict[str, Any]], followup: Dict[str, Any], user_context: str) -> Dict[str, Any]:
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
Input user: '{user_input}'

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


def _execute_tools(tool_names: List[str], session_id: Optional[str] = None, user_input: str = "") -> Dict[str, Any]:
    """Jalankan tools yang dipilih dan kembalikan hasilnya."""

    # Ambil router aktif dari session
    try:
        from services.router_manager import get_active_router, set_active_router
        active_router = get_active_router(session_id) if session_id else None

        # Auto-detect router dari input pakai AI
        if user_input:
            detected = detect_router_from_input(user_input, session_id)
            if detected and detected != active_router:
                active_router = detected
                if session_id:
                    set_active_router(session_id, active_router)
    except Exception:
        active_router = None

    tool_map = get_tool_map(active_router, session_id, user_input)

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


def process(user_input: str, session_id: str) -> str:
    """Main entry point decision engine v2 (backward compatible)."""
    history     = memory.load(session_id)
    api_hist    = memory.to_api_format(history)

    # Bangun konteks user dari history
    user_context = build_user_context(api_hist)

    # Deteksi follow-up
    followup = detect_followup(user_input, api_hist)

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
    answer_prompt = build_answer(user_input, tool_data, decision, user_context, reasoning)

    print("\n🤖 Bot: ", end="", flush=True)
    response = ai_engine.chat(
        api_hist + [{"role": "user", "content": answer_prompt}],
        PERSONAS["mikrotik_expert"],
        stream=True,
    )

    memory.append(session_id, "user", user_input, "mikrotik")
    memory.append(session_id, "assistant", response, "mikrotik")
    return response
