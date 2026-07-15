"""
Decision Engine v2 — Tool Calling pattern yang lebih cerdas.
Wrapper ke module baru untuk backward compatibility.
"""

from .decision_engine import (
    process,
    TOOLS,
    FOLLOWUP_WORDS,
    _build_user_context,
    _detect_followup,
    _select_tools,
    _detect_router_from_input,
    _parse_router_from_input,
    _parse_update_fields,
    _handle_add_router,
    _handle_update_router,
    _handle_delete_router,
    _execute_tools,
    _build_answer,
)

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
]
