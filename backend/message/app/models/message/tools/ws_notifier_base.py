import os
import json
import redis
from typing import Optional, Dict, Any
from core.database import Db as Database
from schemas.message import Message

# ===== Config notificaciones WS =====
REDIS_URL          = os.getenv("REDIS_URL", "redis://localhost:6379/0")
WS_PUBSUB_CHANNEL  = os.getenv("WS_PUBSUB_CHANNEL", "ws:events")
WS_STREAM_KEY      = os.getenv("WS_STREAM_KEY", "ws:events:stream")
WS_STREAM_MAXLEN   = int(os.getenv("WS_STREAM_MAXLEN", "10000"))
WS_NOTIFY_MODE     = os.getenv("WS_NOTIFY_MODE", "pubsub").lower()  # "pubsub"|"stream"|"both"


class BaseWsNotifier:
    """Base con DB + Redis y utilidades para notificar a WebSocket y hacer INSERT RETURNING id."""
    def __init__(self):
        self.db = Database()
        self.redis = redis.Redis.from_url(REDIS_URL, decode_responses=True)

    def _notify_ws(self, event: str, data: Dict[str, Any]) -> None:
        """
        Publica un evento para el proceso WebSocket.
        - pubsub: fan-out sin durabilidad
        - stream: duradero (reintentos, consumer groups)
        - both: ambos
        """
        payload = {"event": event, "data": data}
        msg_str = json.dumps(payload, ensure_ascii=False)

        try:
            if WS_NOTIFY_MODE in ("pubsub", "both"):
                self.redis.publish(WS_PUBSUB_CHANNEL, msg_str)
            if WS_NOTIFY_MODE in ("stream", "both"):
                self.redis.xadd(
                    WS_STREAM_KEY,
                    {"payload": msg_str},
                    maxlen=WS_STREAM_MAXLEN,
                    approximate=True,
                )
        except Exception as e:
            print(f"[WS] Error notificando a Redis ({WS_NOTIFY_MODE}): {e}")

    @staticmethod
    def _mentions_json(msg: Message) -> Optional[str]:
        if getattr(msg, "text", None) and getattr(msg.text, "mentions", None):
            return json.dumps(msg.text.mentions, ensure_ascii=False)
        return None

    @staticmethod
    def _insert_returning_id(db: Database, query: str, params: list) -> Optional[int]:
        """Ejecuta INSERT ... RETURNING id; y extrae el id según tu helper Database()."""
        inserted_id: Optional[int] = None
        try:
            rows = db.execute_query(query=query, params=params)
            if rows:
                first = rows[0]
                if isinstance(first, dict) and "id" in first:
                    inserted_id = int(first["id"])
                elif isinstance(first, (list, tuple)) and len(first) > 0:
                    inserted_id = int(first[0])
        except Exception as e:
            print(f"[DB] Error insertando (RETURNING id): {e}")
        return inserted_id
