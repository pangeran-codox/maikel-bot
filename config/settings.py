import os
from dotenv import load_dotenv

load_dotenv()

# ── LLM Provider ──────────────────────────────────────────
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq")

# Groq
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL   = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# OpenRouter
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL   = os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free")

# Ollama (nanti)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
OLLAMA_MODEL    = os.getenv("OLLAMA_MODEL", "llama3")

# ── Database ──────────────────────────────────────────────
DB_HOST     = os.getenv("DB_HOST", "localhost")
DB_PORT     = int(os.getenv("DB_PORT", "5432"))
DB_NAME     = os.getenv("DB_NAME", "maikel_bot")
DB_USER     = os.getenv("DB_USER", "maikel")
DB_PASSWORD = os.getenv("DB_PASSWORD", "maikel123")

# ── Memory ────────────────────────────────────────────────
MEMORY_BACKEND       = os.getenv("MEMORY_BACKEND", "postgres")  # json | postgres
MEMORY_DIR           = os.getenv("MEMORY_DIR", "memory_store")
MAX_HISTORY_MESSAGES = int(os.getenv("MAX_HISTORY_MESSAGES", "20"))

# ── Auth ──────────────────────────────────────────────────
BOT_PASSWORD          = os.getenv("BOT_PASSWORD", "admin123")
AUTH_MAX_ATTEMPTS     = int(os.getenv("AUTH_MAX_ATTEMPTS", "3"))
AUTH_LOCKOUT_MINUTES  = int(os.getenv("AUTH_LOCKOUT_MINUTES", "5"))

# ── Bot behavior ──────────────────────────────────────────
DEFAULT_PERSONA = os.getenv("DEFAULT_PERSONA", "default")
STREAM_RESPONSE = os.getenv("STREAM_RESPONSE", "true").lower() == "true"
MAX_TOKENS      = int(os.getenv("MAX_TOKENS", "1024"))
TEMPERATURE     = float(os.getenv("TEMPERATURE", "0.7"))

# ── Modules aktif ─────────────────────────────────────────
ACTIVE_MODULES = os.getenv("ACTIVE_MODULES", "mikrotik").split(",")