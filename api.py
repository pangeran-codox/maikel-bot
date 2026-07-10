import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from core import router, auth
from modules.lab.api import router as lab_router

BOT_TOKEN    = os.getenv("BOT_TOKEN", "")
FONNTE_TOKEN = os.getenv("FONNTE_TOKEN", "")


# ── Lifespan (startup/shutdown) ───────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup — jalankan mikrotik monitor di background
    try:
        from modules.mikrotik.alert import start_monitor
        start_monitor()
    except Exception as e:
        print(f"[startup] WARNING: Gagal start mikrotik monitor: {e}")
    try:
        from modules.mikrotik.netwatch import start_silence_monitor
        start_silence_monitor()
    except Exception as e:
        print(f"[startup] WARNING: Gagal start netwatch silence monitor: {e}")
    yield
<<<<<<< HEAD
    # Shutdown — tutup connection pool database dengan rapi
    try:
        from services.database import close_pool
        close_pool()
    except Exception as e:
        print(f"[shutdown] WARNING: Gagal menutup DB pool: {e}")
=======
    # Shutdown — tidak perlu cleanup, daemon thread otomatis berhenti
>>>>>>> 4864b1025873199ba947d7993d68c5bb61d7caee


app = FastAPI(title="Maikel Bot API", version="1.0.0", lifespan=lifespan)
app.include_router(lab_router)


# ── Models ────────────────────────────────────────────────

class ChatRequest(BaseModel):
    session_id: str
    message: str

class ChatResponse(BaseModel):
    response: str


# ── Auth helper ───────────────────────────────────────────

def _verify_token(token: str = None) -> bool:
    return True  # Internal network, skip auth


# ── Chat endpoint ─────────────────────────────────────────

@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    session_id = req.session_id
    message    = req.message.strip()

    if not message:
        return ChatResponse(response="")

    try:
        from modules.wa.handler import handle
        from services.identity import normalize_phone

        phone = normalize_phone(session_id)

        if not phone:
            print(f"[chat] WARNING: nomor tidak valid ({session_id}), kemungkinan LID")
            return ChatResponse(response=(
                "❌ Tidak dapat mengidentifikasi nomor Anda.\n"
                "Hubungi admin untuk bantuan."
            ))

        response = handle(phone, message)
        return ChatResponse(response=response)

    except Exception as e:
        print(f"[chat] Error: {e}")
        return ChatResponse(response="Terjadi kesalahan. Coba lagi.")


# ── Webhook dari Laravel ──────────────────────────────────

@app.post("/api/webhook/lab-session")
async def webhook_lab_session(
    request: Request,
    authorization: str = Header(None),
):
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization.replace("Bearer ", "").strip()

    if not _verify_token(token):
        raise HTTPException(status_code=401, detail="Unauthorized")

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    event = payload.get("event", "unknown")
    print(f"[webhook] Menerima event: {event} | payload: {payload}")

    try:
        from modules.webhook.handler import handle
        result = handle(payload)
        return JSONResponse(content=result)
    except Exception as e:
        print(f"[webhook] Error handling event '{event}': {e}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


# ── Webhook dari Fonnte (pesan masuk WA) ──────────────────

@app.post("/api/webhook/fonnte")
async def webhook_fonnte(request: Request):
    """
    Terima pesan masuk dari Fonnte.
    Fonnte kirim POST ke URL ini saat ada pesan masuk.
    """
    try:
        payload = await request.json()
    except Exception:
        form    = await request.form()
        payload = dict(form)

    print(f"[fonnte] Payload masuk: {payload}")

    phone   = payload.get("sender", "") or payload.get("phone", "")
    message = payload.get("message", "") or payload.get("text", "")

    if not phone or not message:
        return JSONResponse(content={"success": False, "error": "Phone atau message kosong"})

    if payload.get("is_me") or payload.get("fromMe"):
        return JSONResponse(content={"success": True, "note": "Pesan dari bot sendiri, skip"})

    if message == "non-button message":
        message = payload.get("pesan", "")
    if not message:
        return JSONResponse(content={"success": False, "error": "Pesan kosong"})

    from services.identity import normalize_phone
    clean_phone = normalize_phone(phone)

    if not clean_phone:
        return JSONResponse(content={"success": False, "error": "Nomor tidak valid"})

    print(f"[fonnte] Pesan dari {clean_phone}: {message}")

    try:
        from modules.wa.handler import handle
        response = handle(clean_phone, message)
    except Exception as e:
        print(f"[fonnte] Error handle command: {e}")
        response = "Terjadi kesalahan. Coba lagi."

    if response:
        import asyncio
        await asyncio.sleep(1)
        from services.fonnte import send_wa
        print(f"[fonnte] Kirim ke {clean_phone}: {response[:80]}")
        send_wa(clean_phone, response)

    return JSONResponse(content={"success": True})


# ── Health check ──────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok"}


# ── Netwatch dari Mikrotik ────────────────────────────────

@app.post("/api/mikrotik/netwatch")
async def mikrotik_netwatch(request: Request):
    """
    Endpoint untuk Netwatch Mikrotik.
    Mikrotik kirim POST ke sini saat status host berubah (up/down).

    Payload:
    {
        "router": "nama-router",   <- nama router di DB
        "host":   "8.8.8.8",      <- host yang dimonitor
        "status": "down"           <- "up" atau "down"
    }
    """
    try:
        payload = await request.json()
    except Exception:
        form    = await request.form()
        payload = dict(form)

    print(f"[netwatch] Payload masuk: {payload}")

    router_name = payload.get("router", "unknown")
    host        = payload.get("host", "-")
    status      = payload.get("status", "").lower()

    if status not in ("up", "down"):
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Field 'status' harus 'up' atau 'down'"}
        )

    try:
        from modules.mikrotik.netwatch import handle_netwatch
        isp   = payload.get("isp")
        label = payload.get("label")
        handle_netwatch(router_name, host, status, isp, label)
        return JSONResponse(content={"success": True})
    except Exception as e:
        print(f"[netwatch] Error: {e}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)}
        )
