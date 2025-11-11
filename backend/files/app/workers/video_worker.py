import asyncio, json
import aiohttp
import redis.asyncio as redis
from  core.settings import VIDEO_QUEUE_KEY, VIDEO_SAVE_DIR
from utils.media import fetch_media_url, download_file, save_bytes

async def process_video_job(session: aiohttp.ClientSession, item_json: str):
    item = json.loads(item_json)
    media_id = str(item.get("id", "")).strip()
    if not media_id:
        return
    meta = await fetch_media_url(session, media_id)
    mime_type = meta.get("mime_type")
    url = meta.get("url")
    if not url:
        raise RuntimeError("Graph no retornó URL para el media_id (video)")
    content = await download_file(session, url)
    saved_path = await save_bytes(media_id, mime_type, content, VIDEO_SAVE_DIR, is_video=True)
    print((f"[video-worker] guardado: {saved_path}"))
    

async def worker_loop(r: redis.Redis, name: str, timeout: int = 5, backoff_sec: float = 1.0):
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                item = await r.blpop(VIDEO_QUEUE_KEY, timeout=timeout)
                if not item:
                    continue
                _, payload = item
                try:
                    await process_video_job(session, payload)
                except Exception as e:
                    await r.rpush(VIDEO_QUEUE_KEY, payload)
                    print(f"[{name}] error procesando video, re-encolado: {e}")
                    await asyncio.sleep(backoff_sec)
            except asyncio.CancelledError:
                print(f"[{name}] cancelado")
                break
            except Exception as e:
                print(f"[{name}] error loop: {e}")
                await asyncio.sleep(backoff_sec)
