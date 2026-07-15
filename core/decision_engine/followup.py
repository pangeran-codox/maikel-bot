"""
Deteksi follow-up dari pesan user.
"""

from typing import Any, Dict, List, Set


FOLLOWUP_WORDS: Set[str] = {"ya", "mau", "iya", "ok", "oke", "boleh", "silakan", "lanjut", "cek", "coba", "lihat", "show", "yuk", "gas", "detail", "rincian", "lengkap", "semua", "tampilkan"}


def detect_followup(user_input: str, history: List[Dict[str, Any]]) -> Dict[str, Any]:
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
