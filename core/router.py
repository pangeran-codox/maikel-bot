import importlib
from core.intent_parser import detect_intent
from core import memory, ai_engine, auth
from core.config import PERSONAS
from config.settings import DEFAULT_PERSONA


def route(user_input: str, session_id: str, persona: str = None) -> str:
    """
    Entry point utama routing dengan auth guard untuk data Mikrotik.
    """
    active_persona = persona or DEFAULT_PERSONA
    intent         = detect_intent(user_input)
    module_name    = intent["module"]

    if module_name == "mikrotik":
        # Cek autentikasi sebelum kasih data sensitif
        if auth.is_locked(session_id):
            sisa = auth.remaining_lockout(session_id)
            msg  = f"⛔ Akses dikunci karena terlalu banyak percobaan salah. Coba lagi dalam {sisa} detik."
            print(f"\n🤖 Bot: {msg}\n")
            return msg

        if not auth.is_authenticated(session_id):
            msg = "🔐 Untuk mengakses data jaringan, masukkan password dulu abang.\n👉 Ketik passwordnya:"
            print(f"\n🤖 Bot: {msg}\n")
            return msg

        # Sudah authenticated → lanjut ke decision engine
        from core.decision_engine import process
        return process(user_input, session_id)

    if module_name != "general":
        response = _try_module(module_name, user_input, session_id, intent)
        if response:
            _update_memory(session_id, user_input, response)
            return response

    return _general_response(user_input, session_id, active_persona)


def handle_password_attempt(password_input: str, session_id: str) -> str:
    """Proses percobaan login password."""
    result = auth.authenticate(session_id, password_input)
    print(f"\n🤖 Bot: {result['message']}\n")
    return result["message"]


def _try_module(module_name: str, user_input: str, session_id: str, intent: dict):
    try:
        handler = importlib.import_module(f"modules.{module_name}.handler")
        if hasattr(handler, "handle"):
            history     = memory.load(session_id)
            api_history = memory.to_api_format(history)
            return handler.handle(user_input, api_history, intent)
    except ModuleNotFoundError:
        pass
    except Exception as e:
        print(f"[router] Error di module {module_name}: {e}")
    return None


def _general_response(user_input: str, session_id: str, persona: str) -> str:
    history     = memory.load(session_id)
    api_history = memory.to_api_format(history)

    memory.append(session_id, "user", user_input)
    api_history.append({"role": "user", "content": user_input})

    system_prompt = PERSONAS.get(persona, PERSONAS["default"])

    print("\n🤖 Bot: ", end="", flush=True)
    response = ai_engine.chat(api_history, system_prompt, stream=True)

    memory.append(session_id, "assistant", response)
    return response


def _update_memory(session_id: str, user_input: str, response: str) -> None:
    memory.append(session_id, "user", user_input)
    memory.append(session_id, "assistant", response)