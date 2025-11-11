# workers/audio_worker.py
import asyncio, json
import aiohttp
import redis.asyncio as redis
from core.settings import AUDIO_QUEUE_KEY, AUDIO_SAVE_DIR
from utils.media import fetch_and_save_media  # 👈 usar el helper

async def process_audio_job(session: aiohttp.ClientSession, item_json: str):
    item = json.loads(item_json)
    media_id = str(item.get("id", "")).strip()
    if not media_id:
        return
    saved_path = await fetch_and_save_media(
        session=session,
        media_id=media_id,
        kind="audio",                # 👈 antes era is_video=False
        base_dir=AUDIO_SAVE_DIR,
    )
    print(f"[audio-worker] guardado: {saved_path}")

async def worker_loop(r: redis.Redis, name: str, timeout: int = 5, backoff_sec: float = 1.0):
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                item = await r.blpop(AUDIO_QUEUE_KEY, timeout=timeout)
                if not item:
                    continue
                _, payload = item
                try:
                    await process_audio_job(session, payload)
                except Exception as e:
                    await r.rpush(AUDIO_QUEUE_KEY, payload)
                    print(f"[{name}] error procesando audio, re-encolado: {e}")
                    await asyncio.sleep(backoff_sec)
            except asyncio.CancelledError:
                print(f"[{name}] cancelado")
                break
            except Exception as e:
                print(f"[{name}] error loop: {e}")
                await asyncio.sleep(backoff_sec)
