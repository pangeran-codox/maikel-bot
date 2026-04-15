"""
Handler module Mikrotik.
Deteksi intent spesifik → ambil data real dari Mikrotik → kirim ke AI untuk diformat.
"""

import json
from core import ai_engine
from core.config import PERSONAS


# Keyword map: intent → fungsi service
INTENT_MAP = {
    "resource":   ["resource", "cpu", "ram", "memory", "uptime", "spesifikasi", "spec", "beban"],
    "interface":  ["interface", "bandwidth", "traffic", "kecepatan", "speed", "iface", "eth", "ether",
                   "down", "up", "mati", "nyala", "putus", "disconnect", "offline", "sinyal"],
    "internet":   ["internet", "aman", "wan", "isp", "sumber", "provider", "gateway", "link",
                   "koneksi internet", "online", "ping"],
    "pppoe":      ["pppoe", "ppp", "user aktif", "pelanggan aktif", "koneksi aktif", "session",
                   "pelanggan", "berlangganan"],
    "arp":        ["arp", "mac address", "tabel ip", "siapa saja", "device", "perangkat",
                   "siapa yang", "ada berapa"],
    "summary":    ["summary", "laporan", "cek semua", "monitor", "keseluruhan", "ringkasan",
                   "status semua", "kondisi"],
}


def _detect_mikrotik_intent(user_input: str) -> str:
    text = user_input.lower()
    best_intent = "summary"
    best_score  = 0

    for intent, keywords in INTENT_MAP.items():
        score = sum(1 for kw in keywords if kw in text)
        if score > best_score:
            best_score = score
            best_intent = intent

    return best_intent


def _fetch_data(intent: str) -> tuple:
    from modules.mikrotik import service
    try:
        if intent == "resource":
            return service.get_resource(), "resource router"

        elif intent == "interface":
            return service.get_interfaces(), "interface & bandwidth"

        elif intent == "internet":
            # Ambil interface + IP untuk cek status WAN
            data = {
                "interfaces":  service.get_interfaces(),
                "ip_addresses": service.get_ip_addresses(),
            }
            return data, "status koneksi internet / WAN"

        elif intent == "pppoe":
            return service.get_pppoe_active(), "PPPoE active sessions"

        elif intent == "arp":
            data = {
                "arp":          service.get_arp_table(),
                "ip_addresses": service.get_ip_addresses(),
            }
            return data, "IP & ARP table"

        else:
            return service.get_full_summary(), "full summary"

    except ConnectionError as e:
        return None, str(e)
    except Exception as e:
        return None, str(e)


def handle(user_input: str, history: list, intent: dict) -> str:
    """Entry point handler Mikrotik."""
    mikrotik_intent = _detect_mikrotik_intent(user_input)
    data, label     = _fetch_data(mikrotik_intent)

    if data is None:
        prompt = (
            f"User bertanya: '{user_input}'\n\n"
            f"Gagal konek ke Mikrotik: {label}\n\n"
            "Informasikan bahwa koneksi ke Mikrotik gagal. "
            "Jangan mengarang data apapun."
        )
        return ai_engine.chat(
            history + [{"role": "user", "content": prompt}],
            PERSONAS["mikrotik_expert"],
            stream=False,
        )

    data_json = json.dumps(data, ensure_ascii=False, indent=2)
    prompt = (
        f"User bertanya: '{user_input}'\n\n"
        f"Berikut data REAL-TIME dari Mikrotik ({label}):\n"
        f"```json\n{data_json}\n```\n\n"
        "PENTING: Jawab HANYA berdasarkan data di atas. "
        "Jangan mengarang atau menambahkan informasi yang tidak ada di data. "
        "Jika data tidak mencukupi untuk menjawab, katakan apa yang bisa disimpulkan dari data yang ada. "
        "Gunakan emoji yang relevan dan bahasa Indonesia."
    )

    print("\n🤖 Bot: ", end="", flush=True)
    response = ai_engine.chat(
        history + [{"role": "user", "content": prompt}],
        PERSONAS["mikrotik_expert"],
        stream=True,
    )
    return response