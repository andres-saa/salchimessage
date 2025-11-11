# app.py
import asyncio
from contextlib import asynccontextmanager
from typing import List

import redis.asyncio as redis
from fastapi import FastAPI

from core.settings import (
    REDIS_URL,
    AUDIO_WORKER_CONCURRENCY,
    VIDEO_WORKER_CONCURRENCY,
    DOCUMENT_WORKER_CONCURRENCY,
    IMAGE_WORKER_CONCURRENCY,
    STICKER_WORKER_CONCURRENCY,   # 👈 NUEVO
    AUDIO_QUEUE_KEY,
    VIDEO_QUEUE_KEY,
    DOCUMENT_QUEUE_KEY,
    IMAGE_QUEUE_KEY,
    STICKER_QUEUE_KEY,            # 👈 NUEVO
)

from workers.audio_worker import worker_loop as audio_worker_loop
from workers.video_worker import worker_loop as video_worker_loop
from workers.document_worker import worker_loop as document_worker_loop
from workers.image_worker import worker_loop as image_worker_loop
from workers.sticker_worker import worker_loop as sticker_worker_loop   # 👈 NUEVO


# ---------- Lifespan (reemplaza on_event startup/shutdown) ----------
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Conexión Redis (decode_responses=True porque las colas guardan JSON como str)
    r = redis.from_url(REDIS_URL, decode_responses=True)
    app.state.r = r
    app.state.tasks: List[asyncio.Task] = []

    # Lanzar N workers por tipo
    for i in range(max(0, AUDIO_WORKER_CONCURRENCY)):
        app.state.tasks.append(asyncio.create_task(
            audio_worker_loop(app.state.r, name=f"audio-{i+1}")
        ))
    for i in range(max(0, VIDEO_WORKER_CONCURRENCY)):
        app.state.tasks.append(asyncio.create_task(
            video_worker_loop(app.state.r, name=f"video-{i+1}")
        ))
    for i in range(max(0, DOCUMENT_WORKER_CONCURRENCY)):
        app.state.tasks.append(asyncio.create_task(
            document_worker_loop(app.state.r, name=f"document-{i+1}")
        ))
    for i in range(max(0, IMAGE_WORKER_CONCURRENCY)):
        app.state.tasks.append(asyncio.create_task(
            image_worker_loop(app.state.r, name=f"image-{i+1}")
        ))
    for i in range(max(0, STICKER_WORKER_CONCURRENCY)):  # 👈 stickers
        app.state.tasks.append(asyncio.create_task(
            sticker_worker_loop(app.state.r, name=f"sticker-{i+1}")
        ))

    print(
        f"[startup] audio={AUDIO_WORKER_CONCURRENCY} | "
        f"video={VIDEO_WORKER_CONCURRENCY} | "
        f"document={DOCUMENT_WORKER_CONCURRENCY} | "
        f"image={IMAGE_WORKER_CONCURRENCY} | "
        f"sticker={STICKER_WORKER_CONCURRENCY}"
    )

    # Entregar control a FastAPI
    try:
        yield
    finally:
        # Cancelar workers
        tasks = getattr(app.state, "tasks", [])
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

        # Cerrar Redis
        try:
            await app.state.r.aclose()
        except Exception:
            pass

        print("[shutdown] Workers detenidos y Redis cerrado")


app = FastAPI(title="Workers Redis (sin routers)", lifespan=lifespan)


# ---------- Endpoints útiles ----------
@app.get("/")
async def root():
    return {"ok": True, "msg": "Workers ejecutándose (sin routers de negocio)."}

@app.get("/healthz")
async def healthz():
    # Liveness simple
    return {"status": "alive"}

@app.get("/readyz")
async def readyz():
    # Readiness: intentamos un PING a Redis
    try:
        pong = await app.state.r.ping()
        return {"status": "ready" if pong else "no-redis"}
    except Exception as e:
        return {"status": "no-redis", "error": str(e)}

@app.get("/stats")
async def stats():
    """
    Tamaño de colas (LLEN) para monitoreo rápido.
    """
    r = app.state.r
    try:
        audio_len, video_len, doc_len, img_len, stk_len = await asyncio.gather(
            r.llen(AUDIO_QUEUE_KEY),
            r.llen(VIDEO_QUEUE_KEY),
            r.llen(DOCUMENT_QUEUE_KEY),
            r.llen(IMAGE_QUEUE_KEY),
            r.llen(STICKER_QUEUE_KEY),   # 👈 stickers
        )
    except Exception as e:
        return {"ok": False, "error": str(e)}

    return {
        "ok": True,
        "queues": {
            "audio":   {"key": AUDIO_QUEUE_KEY,    "len": audio_len},
            "video":   {"key": VIDEO_QUEUE_KEY,    "len": video_len},
            "document":{"key": DOCUMENT_QUEUE_KEY, "len": doc_len},
            "image":   {"key": IMAGE_QUEUE_KEY,    "len": img_len},
            "sticker": {"key": STICKER_QUEUE_KEY,  "len": stk_len},  # 👈 stickers
        },
    }
