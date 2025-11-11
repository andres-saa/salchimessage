# messages/video_message.py
import os
import json
from typing import Optional, Any, Dict, Union

from schemas.message import Message
from .ws_notifier_base import BaseWsNotifier  # Debe inicializar self.db, self.redis y exponer _insert_returning_id, _notify_ws

VIDEO_QUEUE_KEY = os.getenv("VIDEO_QUEUE_KEY", "wa:queue:video")


class VideoMessage(BaseWsNotifier):
    """
    Productor para mensajes de video:
    - Encola payload FIFO con 'id' = media_id (requisito del worker), más wamid y metadatos.
    - Persiste en DB usando cast ::jsonb cuando se envían strings JSON.
    - Emite notificación WS con bloque 'media' (status 'queued') para feedback inmediato al front.
    """

    def _norm_mentions(self, msg: Message) -> Optional[Union[dict, list]]:
        """
        Normaliza menciones a dict/list/None. Usa helper de la base si existe.
        """
        if hasattr(self, "_mentions_json"):
            res = self._mentions_json(msg)  # dict/list/str/None
            if isinstance(res, (dict, list)):
                return res
            if isinstance(res, str) and res.strip():
                try:
                    return json.loads(res)
                except Exception:
                    return None
            return None

        if getattr(msg, "text", None) and getattr(msg.text, "mentions", None):
            return msg.text.mentions

        return None

    @staticmethod
    def _jsonb_str_or_none(obj: Optional[Union[dict, list]]) -> Optional[str]:
        if obj is None:
            return None
        return json.dumps(obj, ensure_ascii=False)

    def process_video_message(self, msg: Message, account_id: int, conversation_id: int) -> Optional[int]:
        if not hasattr(self, "db") or not hasattr(self, "redis"):
            raise RuntimeError("BaseWsNotifier no inicializó self.db/self.redis. Revisa __init__ de la clase base.")

        # 1) Encolar en FIFO (si hay video)
        video_obj: Optional[Dict[str, Any]] = None
        media_id: Optional[str] = None
        caption: Optional[str] = None
        mime_type: Optional[str] = None
        sha256: Optional[str] = None
        file_size: Optional[int] = None
        filename: Optional[str] = None

        if getattr(msg, "video", None):
            video_obj = msg.video.model_dump()             # dict del video
            media_id  = getattr(msg.video, "id", None)     # <- ID del archivo (Graph /{media_id})
            caption   = getattr(msg.video, "caption", None)
            mime_type = getattr(msg.video, "mime_type", None)
            sha256    = getattr(msg.video, "sha256", None)
            file_size = getattr(msg.video, "file_size", None)
            filename  = getattr(msg.video, "filename", None)

            # ⚠️ Importante: el worker espera 'id' = media_id
            payload = {
                "id": media_id,                            # <- clave que consume el worker
                "wamid": msg.id,                           # ID del mensaje (wamid.*)
                "type": "video",
                "account_id": account_id,
                "conversation_id": conversation_id,
                "timestamp": msg.timestamp,
                "caption": caption,
                # Metadatos opcionales (útiles para logs/decisiones del worker)
                "mime_type": mime_type,
                "sha256": sha256,
                "file_size": file_size,
                "filename": filename,
                "video": video_obj,                        # opcional (debug/observabilidad)
            }
            self.redis.rpush(VIDEO_QUEUE_KEY, json.dumps(payload, ensure_ascii=False))

        # 2) Persistir en DB
        direction = "inbound"
        msg_type = "video"
        ts_epoch = msg.timestamp
        provider_message_id = msg.id
        context_msg_provider_id = getattr(getattr(msg, "context", None), "id", None)
        raw_payload_json: str = msg.model_dump_json()

        video_json_str: Optional[str] = json.dumps(video_obj, ensure_ascii=False) if video_obj is not None else None

        mentions_obj = self._norm_mentions(msg)
        mentions_json_str = self._jsonb_str_or_none(mentions_obj)

        query = """
        INSERT INTO whatsapp.messages(
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions, raw_payload,
            context_msg_provider_id, video
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s::jsonb, %s,
            %s, %s::jsonb
        )
        RETURNING id;
        """

        params = [
            account_id,
            conversation_id,
            direction,
            msg_type,
            ts_epoch,
            caption,  # text_body
            provider_message_id,
            mentions_json_str if mentions_json_str is not None else None,
            raw_payload_json,
            context_msg_provider_id,
            video_json_str if video_json_str is not None else None,
        ]

        inserted_id = self._insert_returning_id(self.db, query, params)

        # 3) Notificar WS (usa dict ya listo, sin json.loads)
        # Incluimos un bloque 'media' para que el front muestre placeholder y pueda
        # actualizar cuando llegue el evento del worker con el archivo guardado.
        self._notify_ws("message.created", {
            "id": inserted_id,
            "account_id": account_id,
            "conversation_id": conversation_id,
            "msg_type": msg_type,
            "direction": direction,
            "timestamp": ts_epoch,
            "provider_message_id": provider_message_id,
            "context_msg_provider_id": context_msg_provider_id,
            "text_body": caption,
            "media": {
                "type": "video",
                "wamid": provider_message_id,
                "media_id": media_id,
                "mime_type": mime_type,
                "filename": filename,
                "status": "queued"
            },
            "video": video_obj,
        })

        return inserted_id
