import os
import asyncio
import json
import random
from pathlib import Path
from typing import Optional, Tuple

import aiohttp
import redis.asyncio as redis

from core.settings import IMAGE_QUEUE_KEY, IMAGE_SAVE_DIR
from utils.media import fetch_media_url, download_file, save_bytes

# ========= Config =========
REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
IMAGE_DLQ_KEY: str = os.getenv("IMAGE_DLQ_KEY", "wa:queue:image:DLQ")
MAX_RETRIES: int = int(os.getenv("IMAGE_MAX_RETRIES", "3"))
BASE_BACKOFF: float = float(os.getenv("IMAGE_BASE_BACKOFF", "0.7"))  # segundos

# ========= Helpers =========
def is_wamid(s: Optional[str]) -> bool:
    return isinstance(s, str) and s.startswith("wamid.")

def jitter_delay(base: float, attempt: int, cap: float = 8.0) -> float:
    # backoff exponencial con jitter [0.7, 1.3) ~ aleatorio
    delay = base * (2 ** max(0, attempt - 1))
    delay *= (0.7 + 0.6 * random.random())
    return min(delay, cap)

async def push_dlq(r: redis.Redis, job: dict, reason: str):
    job = {**job, "_error": reason}
    await r.rpush(IMAGE_DLQ_KEY, json.dumps(job))

# ========= Job logic =========
async def process_image_job(
    session: aiohttp.ClientSession,
    job: dict,
) -> Path:
    """
    job debe traer al menos:
      {
        "id": "<media_id>",      # OJO: media.id real (NO el wamid)
        "wamid": "<message.id>", # opcional, solo trazabilidad
        "_attempt": 0            # interno del worker
      }
    """
    media_id = str(job.get("id", "")).strip()
    if not media_id:
        raise ValueError("job.id vacío")

    if is_wamid(media_id):
        # Corta ya: no sirve para descargar media
        raise RuntimeError("invalid_media_id_wamid")

    # 1) Consultar metadatos en Graph
    meta = await fetch_media_url(session, media_id)
    mime_type = meta.get("mime_type")
    url = meta.get("url")
    if not url:
        # Suele implicar que el media_id no es accesible/soportable
        raise RuntimeError("graph_missing_download_url")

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
    return saved_path

# ========= Worker loop =========
async def worker_loop(
    r: redis.Redis,
    name: str,
    timeout: int = 5,
):
    """
    Consume items desde IMAGE_QUEUE_KEY (lista).
    Cada item debe ser JSON con al menos {"id": "<media_id>"}. Puede incluir "wamid" para trazabilidad.
    """

    async with aiohttp.ClientSession() as session:
        while True:
            try:
                item = await r.blpop(IMAGE_QUEUE_KEY, timeout=timeout)
                if not item:
                    continue

                _, payload = item  # payload es str (JSON)
                try:
                    job = json.loads(payload)
                except Exception:
                    # JSON roto → DLQ
                    await push_dlq(r, {"_raw": payload}, "invalid_json")
                    print(f"[{name}] descartar: invalid_json")
                    continue

                attempt = int(job.get("_attempt", 0))

                try:
                    saved_path = await process_image_job(session, job)
                    print(f"[{name}] OK image guardado: {saved_path}")

                except RuntimeError as e:
                    reason = str(e)

                    # Casos NO reintentar
                    if reason in ("invalid_media_id_wamid", "graph_missing_download_url"):
                        await push_dlq(r, job, reason)
                        print(f"[{name}] DLQ ({reason}) media_id={job.get('id')} wamid={job.get('wamid')}")
                        continue

                    # Otros RuntimeError desconocidos: reintento acotado
                    if attempt + 1 >= MAX_RETRIES:
                        await push_dlq(r, job, f"runtime_error:{reason}")
                        print(f"[{name}] DLQ runtime_error (max retries) -> {reason}")
                    else:
                        job["_attempt"] = attempt + 1
                        await r.rpush(IMAGE_QUEUE_KEY, json.dumps(job))
                        delay = jitter_delay(BASE_BACKOFF, attempt + 1)
                        print(f"[{name}] retry {job['_attempt']} in {delay:.2f}s (runtime): {reason}")
                        await asyncio.sleep(delay)

                except Exception as e:
                    # Errores variados (red, parse MIME, etc.)
                    if attempt + 1 >= MAX_RETRIES:
                        await push_dlq(r, job, f"exception:{e}")
                        print(f"[{name}] DLQ exception (max retries) -> {e}")
                    else:
                        job["_attempt"] = attempt + 1
                        await r.rpush(IMAGE_QUEUE_KEY, json.dumps(job))
                        delay = jitter_delay(BASE_BACKOFF, attempt + 1)
                        print(f"[{name}] retry {job['_attempt']} in {delay:.2f}s: {e}")
                        await asyncio.sleep(delay)

            except asyncio.CancelledError:
                print(f"[{name}] cancelado")
                break

            except Exception as e:
                # Error del loop, espera corto y sigue
                print(f"[{name}] error loop: {e}")
                await asyncio.sleep(0.5)

# ========= Runner =========
async def main():
    r = redis.from_url(REDIS_URL, decode_responses=True)
    try:
        await worker_loop(r, name="image-worker")
    finally:
        await r.aclose()

if __name__ == "__main__":
    asyncio.run(main())
