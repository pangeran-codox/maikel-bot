"""
Deteksi router dari input user.
"""


def detect_router_from_input(user_input: str, session_id: str = None) -> str | None:
    """
    Deteksi nama router dari input user.
    Prioritas:
    1. Exact match nama router
    2. Match lokasi router
    3. AI inference dari konteks
    4. Return None (pakai router aktif saat ini)
    """
    try:
        from services.router_manager import get_all_routers
        routers = get_all_routers()
        if not routers:
            return None

        text = user_input.lower().strip()

        # Priority 1: Exact match nama router
        for r in routers:
            if r["name"].lower() in text:
                return r["name"]

        # Priority 2: Match lokasi (lebih fleksibel)
        for r in routers:
            loc = (r.get("location") or "").lower()
            if not loc:
                continue
            # Split lokasi jadi kata-kata dan cek tiap kata
            loc_words = [w for w in loc.split() if len(w) > 3]
            if any(w in text for w in loc_words):
                return r["name"]

        # Priority 3: Tidak ada yang match → return None (jangan switch)
        return None

    except Exception:
        return None
