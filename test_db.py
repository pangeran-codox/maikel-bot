"""Test integrasi PostgreSQL."""
import sys
sys.path.insert(0, ".")

print("🔍 Testing PostgreSQL integration...\n")

# Test 1: Koneksi
try:
    from services.database import ping
    assert ping(), "Ping failed"
    print("✅ 1. Koneksi database OK")
except Exception as e:
    print(f"❌ 1. Koneksi gagal: {e}")
    sys.exit(1)

# Test 2: Save & load chat history
try:
    from services.database import save_message, load_history, clear_history
    clear_history("test_session")
    save_message("test_session", "user", "halo test", "general")
    save_message("test_session", "assistant", "halo balik!", "general")
    history = load_history("test_session")
    assert len(history) == 2
    assert history[0]["role"] == "user"
    assert history[1]["role"] == "assistant"
    clear_history("test_session")
    print("✅ 2. Chat history (save/load/clear) OK")
except Exception as e:
    print(f"❌ 2. Chat history gagal: {e}")

# Test 3: Auth log
try:
    from services.database import log_auth, get_auth_logs
    log_auth("test_session", "LOGIN_SUCCESS", "test")
    logs = get_auth_logs(5)
    assert len(logs) > 0
    print("✅ 3. Auth log OK")
except Exception as e:
    print(f"❌ 3. Auth log gagal: {e}")

# Test 4: Memory module
try:
    from core.memory import append, load, clear, to_api_format
    clear("test_mem")
    append("test_mem", "user", "test pesan")
    append("test_mem", "assistant", "test balas")
    history = load("test_mem")
    api_fmt = to_api_format(history)
    assert len(api_fmt) == 2
    clear("test_mem")
    print("✅ 4. Memory module OK")
except Exception as e:
    print(f"❌ 4. Memory module gagal: {e}")

print("\n🎉 Semua test selesai!")