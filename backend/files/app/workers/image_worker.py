import asyncio, json
from pathlib import Path
import aiohttp
import redis.asyncio as redis
from core.settings import IMAGE_QUEUE_KEY, IMAGE_SAVE_DIR
from utils.media import fetch_media_url, download_file, save_bytes


async def process_image_job(session: aiohttp.ClientSession, item_json: str):
    """
    item_json: JSON con al menos {"id": "<media_id>"} proveniente del webhook.
    """
    item = json.loads(item_json)
    media_id = str(item.get("id", "")).strip()
    if not media_id:
        return  # nada que hacer

    # 1) Consultar metadatos en Graph
    meta = await fetch_media_url(session, media_id)
    mime_type = meta.get("mime_type")
    url = meta.get("url")
    if not url:
        raise RuntimeError("Graph no retornó URL para el media_id (image)")

    # 2) Descargar archivo (bytes, headers)
    payload, headers = await download_file(session, url)

    # 3) Guardar en disco (usa la lógica robusta para extensión/nombre)
    saved_path = await save_bytes(
        media_id=media_id,
        mime_type=mime_type,
        payload=payload,
        base_dir=Path(IMAGE_SAVE_DIR),
        kind="image",
        download_headers=headers,
    )

    print(f"[image-worker] guardado: {saved_path}")


async def worker_loop(
    r: redis.Redis,
    name: str,
    timeout: int = 5,
    backoff_sec: float = 1.0,
):
    """
    Espera items en IMAGE_QUEUE_KEY (lista). Cada item debe ser un JSON con al menos {"id": ...}.
    Nota: crea el cliente Redis con decode_responses=True para recibir str.
    """
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                item = await r.blpop(IMAGE_QUEUE_KEY, timeout=timeout)
                if not item:
                    continue

                _, payload = item  # payload es str (JSON)
                try:
                    await process_image_job(session, payload)
                except Exception as e:
                    # Re-encolar para reintento simple
                    await r.rpush(IMAGE_QUEUE_KEY, payload)
                    print(f"[{name}] error procesando image, re-encolado: {e}")
                    await asyncio.sleep(backoff_sec)

            except asyncio.CancelledError:
                print(f"[{name}] cancelado")
                break

            except Exception as e:
                print(f"[{name}] error loop: {e}")
                await asyncio.sleep(backoff_sec)
