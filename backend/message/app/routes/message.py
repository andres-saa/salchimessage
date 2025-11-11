# app.py (fragmento)
from fastapi import FastAPI, APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
import os, json, asyncio
from typing import Optional, Dict, Any, List

from schemas.message import WebhookPayload, Entry
from models.message.message import ValidateMessage

# --- Redis (async) ---
import redis.asyncio as redis

router = APIRouter()
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "1vdl03hxJkws9KVBeyRhFq7P2qy8tYyBJfHCtjcWWAOzUkwI3tgC7ZAfX9dYegfl")

# URL: redis://[:password@]host:port/db
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
redis_client = redis.from_url(REDIS_URL, decode_responses=True)

QUEUE_KEY = "wa:queue:messages"  # Lista (cola) en Redis

Validate_message_instance = ValidateMessage()


# -------------------------
# 1) Función vacía a procesar
# -------------------------
async def procesar_mensaje(entry: Entry) -> None:
    """
    Procesa un mensaje de la cola como objeto Entry.
    """
    # Lógica tuya
    Validate_message_instance.receive_message(entry)
    # TODO: guardar en DB, llamar servicios, etc.


# ---------------------------------------
# 2) Worker opcional que consume la cola
#    (si prefieres, ponlo en un script aparte)
# ---------------------------------------
async def worker_procesador(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            item = await redis_client.blpop(QUEUE_KEY, timeout=5)
            if not item:
                continue
            _, raw = item
            msg_dict = json.loads(raw)

            # Reconstruir el modelo Entry desde el dict
            entry_obj = Entry.model_validate(msg_dict)

            # Pasar el Entry al procesador
            await procesar_mensaje(entry_obj)

        except Exception as e:
            print(f"[worker] Error procesando mensaje: {e}")



# Si estás montando este router en un FastAPI(app),
# puedes iniciar el worker en el 'startup' del app principal.
# Ejemplo de cómo hacerlo desde el router:
@router.on_event("startup")
async def _start_worker():
    # Crea un evento para poder detener si hiciera falta
    router.state_stop_event = asyncio.Event()
    router.state_worker_task = asyncio.create_task(worker_procesador(router.state_stop_event))

@router.on_event("shutdown")
async def _stop_worker():
    if hasattr(router, "state_stop_event"):
        router.state_stop_event.set()
    if hasattr(router, "state_worker_task"):
        await asyncio.sleep(0)  # yield al loop para cancelar suavemente


@router.get("/webhook", response_class=PlainTextResponse)
async def verify_webhook(
    hub_mode: Optional[str] = Query(None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(None, alias="hub.challenge"),
):
    if hub_mode == "subscribe" and hub_verify_token == VERIFY_TOKEN:
        return hub_challenge or ""
    raise HTTPException(status_code=403, detail="Verification failed")


# -------------------------
# Helper: encolar en Redis
# -------------------------
async def encolar_mensaje(msg: Dict[str, Any]) -> None:
    """
    Empuja el mensaje a la cola en Redis (lista).
    """
    # Guarda como JSON (preserva Unicode)
    await redis_client.rpush(QUEUE_KEY, json.dumps(msg, ensure_ascii=False))


@router.post("/webhook", response_class=PlainTextResponse)
async def receive_webhook(request: Request):
    raw = await request.body()
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        return PlainTextResponse("EVENT_RECEIVED", status_code=200)

    try:
        payload = WebhookPayload.model_validate(data)
    except Exception:
        return PlainTextResponse("EVENT_RECEIVED", status_code=200)

    for msg in payload.entry:
        try:
            await encolar_mensaje(msg.model_dump())
        except Exception as e:
            print(f"[webhook] No se pudo encolar el mensaje {getattr(msg, 'id', None)}: {e}")




@router.get("/conversations/{acount_id}")
def get_messges_by_acount(acount_id:int):
    
    result = Validate_message_instance.get_conversations_by_acount_id(acount_id)
    return result