from fastapi import APIRouter
from fastapi.responses import JSONResponse
import redis.asyncio as redis
from settings import AUDIO_SAVE_DIR

router = APIRouter(prefix="/audio", tags=["audio"])

@router.get("/")
async def info():
    return {"msg": "Audio Worker listo. Cola Redis → guarda en files/audio/."}

# @router.get("/health")
# async def health(r: redis.Redis = None):
#     ok_redis = False
#     if r:
#         try:
#             await r.ping()
#             ok_redis = True
#         except Exception:
#             ok_redis = False
#     AUDIO_SAVE_DIR.mkdir(parents=True, exist_ok=True)
#     return JSONResponse({"ok": True, "redis": ok_redis, "save_dir": str(AUDIO_SAVE_DIR)})
