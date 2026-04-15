import os
from dotenv import load_dotenv

load_dotenv()

# ── Koneksi Mikrotik ──────────────────────────────────────
MIKROTIK_HOST     = os.getenv("MIKROTIK_HOST", "192.168.1.1")
MIKROTIK_PORT     = int(os.getenv("MIKROTIK_PORT", "8728"))
MIKROTIK_USER     = os.getenv("MIKROTIK_USER", "admin")
MIKROTIK_PASSWORD = os.getenv("MIKROTIK_PASSWORD", "")
MIKROTIK_TIMEOUT  = int(os.getenv("MIKROTIK_TIMEOUT", "10"))

# ── Interface yang dimonitor ──────────────────────────────
# Kosong = ambil semua interface
MONITOR_INTERFACES = os.getenv("MONITOR_INTERFACES", "").split(",")
MONITOR_INTERFACES = [i.strip() for i in MONITOR_INTERFACES if i.strip()]
