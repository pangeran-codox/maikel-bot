import sys
sys.path.insert(0, r".")

from dotenv import load_dotenv
load_dotenv()

from modules.mikrotik.config import MIKROTIK_HOST, MIKROTIK_PORT, MIKROTIK_USER, MIKROTIK_PASSWORD
from services.mikrotik_api import MikrotikAPI

print(f"Connecting to {MIKROTIK_HOST}:{MIKROTIK_PORT} as {MIKROTIK_USER}")

with MikrotikAPI(MIKROTIK_HOST, MIKROTIK_USER, MIKROTIK_PASSWORD, MIKROTIK_PORT) as api:
    raw = api.query("/system/resource/print")
    print("\n=== RAW DATA FROM MIKROTIK ===")
    for k, v in raw[0].items():
        print(f"  {k}: {v}")