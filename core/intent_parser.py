import json
import os

# Load module registry
_MODULES_CONFIG_PATH = os.path.join("config", "modules.json")

def _load_modules() -> dict:
    with open(_MODULES_CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f).get("modules", {})


def detect_intent(user_input: str) -> dict:
    """
    Deteksi intent dari input user berdasarkan keyword matching.

    Returns:
        {
            "module": "mikrotik" | "general",
            "confidence": "high" | "low",
            "matched_keywords": [...]
        }
    """
    text = user_input.lower()
    modules = _load_modules()
    best_match = {"module": "general", "confidence": "low", "matched_keywords": []}
    best_score = 0

    for module_name, module_data in modules.items():
        if not module_data.get("active", False):
            continue

        keywords = module_data.get("keywords", [])
        matched = [kw for kw in keywords if kw in text]
        score = len(matched)

        if score > best_score:
            best_score = score
            best_match = {
                "module": module_name,
                "confidence": "high" if score >= 2 else "low",
                "matched_keywords": matched,
            }

    return best_match


def is_system_command(user_input: str) -> bool:
    return user_input.strip().startswith("/")


def parse_command(user_input: str) -> tuple:
    """
    Parse command jadi (command, args).
    Contoh: '/persona guru' → ('/persona', 'guru')
    """
    parts = user_input.strip().split(maxsplit=1)
    command = parts[0].lower()
    args = parts[1] if len(parts) > 1 else ""
    return command, args
