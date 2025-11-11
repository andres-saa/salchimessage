# workers/video_worker.py
import asyncio
import json
from typing import Optional, Tuple

import aiohttp
import redis.asyncio as redis
from pathlib import Path

from core.settings import VIDEO_QUEUE_KEY, VIDEO_SAVE_DIR
from utils.media import fetch_media_url, download_file, save_bytes  # ya definidos en tu módulo

# Si VIDEO_SAVE_DIR llega como str, lo normalizamos a Path
VIDEO_DIR = Path(VIDEO_SAVE_DIR)

async def process_video_job(session: aiohttp.ClientSession, item_json: str) -> Path:
    """
    item_json esperado (productor):
    {
      "id": "<media_id>",          # OJO: este DEBE ser el media_id de Graph
      "account_id": 123,
      "conversation_id": 456,
      "timestamp": 1731345678
      # ... otros campos opcionales
    }
    """
    item = json.loads(item_json)
    media_id = str(item.get("id", "")).strip()
    if not media_id:
        raise RuntimeError("Payload sin 'id' (media_id)")

    # 1) Mirar metadatos del media en Graph
    meta = await fetch_media_url(session, media_id)  # devuelve {id, mime_type, sha256, file_size, url}
    mime_type: Optional[str] = meta.get("mime_type")
    url: Optional[str] = meta.get("url")

    if not url:
        raise RuntimeError(f"Graph no retornó URL para media_id={media_id}")

    # 2) Descargar: devuelve (payload_bytes, headers_dict)
    payload, headers = await download_file(session, url)

    # 3) Guardar: IMPORTANTE -> usar kind="video" y pasar headers correctamente
    saved_path = await save_bytes(
        media_id=media_id,
        mime_type=mime_type,
        payload=payload,
        base_dir=VIDEO_DIR,
        kind="video",
        download_headers=headers,
    )

    print(f"[video-worker] guardado: {saved_path}")
    return saved_path


async def worker_loop(
    r: redis.Redis,
    name: str,
    timeout: int = 5,
    backoff_sec: float = 1.0,
):
    """
    Consumidor FIFO con BLPOP desde VIDEO_QUEUE_KEY.
    Re-encola en caso de error y aplica un pequeño backoff.
    """
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                item = await r.blpop(VIDEO_QUEUE_KEY, timeout=timeout)
                if not item:
                    # timeout sin ítems; continuar loop
                    continue

                # item es (key, payload); payload puede venir como bytes o str según decode_responses
                _, payload = item
                if isinstance(payload, (bytes, bytearray)):
                    payload = payload.decode("utf-8", errors="replace")

                try:
                    await process_video_job(session, payload)
                except asyncio.CancelledError:
                    # Cancelación explícita del worker
                    print(f"[{name}] cancelado durante process_video_job")
                    raise
                except Exception as e:
                    # Re-encolar para reintentar más tarde
                    await r.rpush(VIDEO_QUEUE_KEY, payload)
                    print(f"[{name}] error procesando video, re-encolado: {e}")
                    await asyncio.sleep(backoff_sec)

            except asyncio.CancelledError:
                print(f"[{name}] cancelado")
                break
            except Exception as e:
                # Error del loop (conexión Redis, etc.)
                print(f"[{name}] error loop: {e}")
                await asyncio.sleep(backoff_sec)
