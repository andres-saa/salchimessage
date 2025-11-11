from fastapi import APIRouter
from fastapi.responses import JSONResponse
import redis.asyncio as redis
from settings import VIDEO_SAVE_DIR

router = APIRouter(prefix="/video", tags=["video"])

@router.get("/")
async def info():
    return {"msg": "Video Worker listo. Cola Redis → guarda en files/video/."}

@router.get("/health")
async def health(r: redis.Redis = None):
    ok_redis = False
    if r:
        try:
            await r.ping()
            ok_redis = True
        except Exception:
            ok_redis = False
    VIDEO_SAVE_DIR.mkdir(parents=True, exist_ok=True)
    return JSONResponse({"ok": True, "redis": ok_redis, "save_dir": str(VIDEO_SAVE_DIR)})
