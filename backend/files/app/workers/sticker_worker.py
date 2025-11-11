# workers/sticker_worker.py
import asyncio, json
import aiohttp
import redis.asyncio as redis
from core.settings import STICKER_QUEUE_KEY, STICKER_SAVE_DIR
from utils.media import fetch_and_save_media  # helper genérico

async def process_sticker_job(session: aiohttp.ClientSession, item_json: str):
    """
    Espera un JSON con al menos {"id": "<media_id>"}.
    """
    item = json.loads(item_json)
    media_id = str(item.get("id", "")).strip()
    if not media_id:
        return

    saved_path = await fetch_and_save_media(
        session=session,
        media_id=media_id,
        kind="sticker",          # 👈 tipo correcto
        base_dir=STICKER_SAVE_DIR,
    )
    print(f"[sticker-worker] guardado: {saved_path}")

async def worker_loop(
    r: redis.Redis,
    name: str,
    timeout: int = 5,
    backoff_sec: float = 1.0,
):
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                item = await r.blpop(STICKER_QUEUE_KEY, timeout=timeout)
                if not item:
                    continue

                _, payload = item  # str (decode_responses=True en la conexión Redis)
                try:
                    await process_sticker_job(session, payload)
                except Exception as e:
                    # Re-encolar para retry y aplicar pequeño backoff
                    await r.rpush(STICKER_QUEUE_KEY, payload)
                    print(f"[{name}] error procesando sticker, re-encolado: {e}")
                    await asyncio.sleep(backoff_sec)

            except asyncio.CancelledError:
                print(f"[{name}] cancelado")
                break
            except Exception as e:
                print(f"[{name}] error loop: {e}")
                await asyncio.sleep(backoff_sec)
