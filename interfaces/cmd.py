import sys
import os
import getpass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import memory, router, auth
from core.config import PERSONAS, SYSTEM_COMMANDS
from core.intent_parser import is_system_command, parse_command
from core.ai_engine import get_provider_info

try:
    from colorama import Fore, Style, init
    init(autoreset=True)
    USE_COLOR = True
except ImportError:
    USE_COLOR = False

def c(text, color=""):
    if not USE_COLOR:
        return text
    colors = {
        "cyan":   Fore.CYAN,
        "green":  Fore.GREEN,
        "yellow": Fore.YELLOW,
        "red":    Fore.RED,
        "dim":    Style.DIM,
    }
    return f"{colors.get(color, '')}{text}{Style.RESET_ALL}"


SESSION_ID      = "cmd_session"
current_persona = "default"
_waiting_password = False  # state: apakah sedang menunggu input password


def print_banner():
    info = get_provider_info()
    print(c("=" * 55, "cyan"))
    print(c("  🤖 Maikel — AI Network Assistant", "cyan"))
    print(c("=" * 55, "cyan"))
    print(f"  Provider : {c(info['provider'], 'green')} ({info['type']})")
    print(f"  Model    : {c(info['model'], 'green')}")
    print(f"  Persona  : {c(current_persona, 'yellow')}")
    print(c("-" * 55, "dim"))
    print(f"  Ketik {c('/help', 'yellow')} untuk daftar perintah")
    print(c("=" * 55, "cyan"))
    print()


def handle_command(user_input: str) -> bool:
    global current_persona
    command, args = parse_command(user_input)

    if command == "/help":
        print(c("\n📋 Daftar perintah:", "cyan"))
        for cmd, desc in SYSTEM_COMMANDS.items():
            print(f"  {c(cmd, 'yellow')}  →  {desc}")
        print(f"\n  Persona tersedia: {c(', '.join(PERSONAS.keys()), 'green')}")
        print()
        return True

    if command == "/persona":
        if args in PERSONAS:
            current_persona = args
            print(c(f"\n✅ Persona diganti ke [{current_persona}]\n", "green"))
        else:
            print(c(f"\n❌ Persona tidak ditemukan. Tersedia: {', '.join(PERSONAS.keys())}\n", "red"))
        return True

    if command == "/clear":
        memory.clear(SESSION_ID)
        print(c("\n🗑️  Riwayat percakapan dihapus.\n", "yellow"))
        return True

    if command == "/logout":
        auth.logout(SESSION_ID)
        print(c("\n🔓 Logout berhasil. Akses Mikrotik dicabut.\n", "yellow"))
        return True

    if command == "/authlog":
        logs = auth.get_auth_logs(10)
        if not logs:
            print(c("\n📭 Belum ada log autentikasi.\n", "dim"))
        else:
            print(c("\n🔐 Log autentikasi terakhir:", "cyan"))
            for log in logs:
                ts     = log.get("time", "")[:16]
                event  = log.get("event", "")
                detail = log.get("detail", "")
                icon   = "✅" if "SUCCESS" in event else "❌" if "FAILED" in event else "🔒" if "LOCK" in event else "ℹ️"
                print(f"  {icon} [{ts}] {event} {detail}")
            print()
        return True

    if command == "/history":
        history = memory.load(SESSION_ID)
        if not history:
            print(c("\n📭 Belum ada riwayat.\n", "dim"))
        else:
            print(c(f"\n📜 Riwayat ({len(history)} pesan):", "cyan"))
            for msg in history:
                icon    = "👤" if msg["role"] == "user" else "🤖"
                ts      = msg.get("timestamp", "")[:16]
                preview = msg["content"][:80].replace("\n", " ")
                print(f"  {icon} [{ts}] {preview}...")
            print()
        return True

    if command == "/module":
        import json
        with open("config/modules.json", "r") as f:
            cfg = json.load(f)
        print(c("\n📦 Module terdaftar:", "cyan"))
        for name, data in cfg["modules"].items():
            status = c("✅ aktif", "green") if data["active"] else c("⭕ nonaktif", "dim")
            print(f"  {name:12} {status}  — {data['description']}")
        print()
        return True

    if command == "/router":
        try:
            from services.router_manager import get_all_routers, get_active_router, set_active_router, clear_active_router
            if not args:
                # Tampilkan daftar router
                routers      = get_all_routers()
                active       = get_active_router(SESSION_ID)
                active_label = active or "semua"
                print(c(f"\n📡 Daftar Router (aktif: {active_label}):", "cyan"))
                for r in routers:
                    mark = "→" if r["name"] == active else " "
                    print(f"  {mark} {c(r['name'], 'yellow')} | {r['host']} | {r.get('location', '-')}")
                print(f"\n  Gunakan: /router <nama> untuk switch")
                print(f"  Gunakan: /router all untuk monitor semua")
                print()
            elif args == "all":
                clear_active_router(SESSION_ID)
                print(c("\n✅ Mode: monitor semua router\n", "green"))
            else:
                from services.router_manager import get_router, test_router_connection
                router = get_router(args)
                if not router:
                    print(c(f"\n❌ Router '{args}' tidak ditemukan\n", "red"))
                else:
                    print(c(f"\n🔌 Testing koneksi ke {args}...", "yellow"))
                    result = test_router_connection(args)
                    if result["success"]:
                        set_active_router(SESSION_ID, args)
                        print(c(f"✅ Switch ke router [{args}] berhasil! Uptime: {result['uptime']}\n", "green"))
                    else:
                        print(c(f"❌ Gagal konek ke [{args}]: {result['error']}\n", "red"))
        except Exception as e:
            print(c(f"\n❌ Error: {e}\n", "red"))
        return True

    if command == "/exit":
        print(c("\nSampai jumpa! 👋\n", "cyan"))
        sys.exit(0)

    print(c(f"\n❓ Perintah tidak dikenal: {command}. Ketik /help\n", "red"))
    return True


def run():
    global _waiting_password
    print_banner()

    while True:
        try:
            # Kalau sedang menunggu password, pakai getpass (input tersembunyi)
            if _waiting_password:
                user_input = getpass.getpass(c("🔑 Password: ", "yellow")).strip()
            else:
                user_input = input(c("👤 Kamu: ", "green")).strip()
        except (KeyboardInterrupt, EOFError):
            print(c("\n\nSampai jumpa! 👋\n", "cyan"))
            break

        if not user_input:
            continue

        # Proses password input
        if _waiting_password:
            _waiting_password = False
            router.handle_password_attempt(user_input, SESSION_ID)
            continue

        # System command
        if is_system_command(user_input):
            handle_command(user_input)
            continue

        # Route ke AI / module
        response = router.route(user_input, SESSION_ID, current_persona)

        # Cek apakah bot minta password
        if "masukkan password" in response.lower() or "ketik passwordnya" in response.lower():
            _waiting_password = True


if __name__ == "__main__":
    run()