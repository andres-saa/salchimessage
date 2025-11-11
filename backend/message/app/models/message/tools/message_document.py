# messages/document_message.py
import os
import json
from typing import Optional, Any, Dict, Union

from schemas.message import Message
from .ws_notifier_base import BaseWsNotifier  # Debe inicializar self.db, self.redis, y exponer _insert_returning_id, _notify_ws

DOCUMENT_QUEUE_KEY = os.getenv("DOCUMENT_QUEUE_KEY", "wa:queue:document")


class DocumentMessage(BaseWsNotifier):
    """
    Productor para mensajes de documento:
    - Encola payload FIFO con 'id' = media_id (requisito del worker) y 'wamid' (id del mensaje).
    - Persiste en DB con JSONB (casts explícitos ::jsonb cuando se envían strings JSON).
    - Notifica por WS con bloque 'media' (status 'queued') para feedback inmediato al front.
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

    def process_document_message(self, msg: Message, account_id: int, conversation_id: int) -> Optional[int]:
        if not hasattr(self, "db") or not hasattr(self, "redis"):
            raise RuntimeError("BaseWsNotifier no inicializó self.db/self.redis. Revisa __init__ de la clase base.")

        # 1) Encolar en FIFO (si hay documento)
        document_obj: Optional[Dict[str, Any]] = None
        media_id: Optional[str] = None
        caption: Optional[str] = None
        mime_type: Optional[str] = None
        sha256: Optional[str] = None
        file_size: Optional[int] = None
        filename: Optional[str] = None

        if getattr(msg, "document", None):
            document_obj = msg.document.model_dump()          # dict del documento
            media_id  = getattr(msg.document, "id", None)     # <- ID de archivo (Graph /{media_id})
            caption   = getattr(msg.document, "caption", None)
            mime_type = getattr(msg.document, "mime_type", None)
            sha256    = getattr(msg.document, "sha256", None)
            file_size = getattr(msg.document, "file_size", None)
            filename  = getattr(msg.document, "filename", None)

            # ⚠️ El worker debe consumir 'id' = media_id (consistente con video/audio)
            payload = {
                "id": media_id,                               # media_id para Graph
                "wamid": msg.id,                              # ID del mensaje (wamid.*)
                "type": "document",
                "account_id": account_id,
                "conversation_id": conversation_id,
                "timestamp": msg.timestamp,
                "caption": caption,
                # Metadatos opcionales
                "mime_type": mime_type,
                "sha256": sha256,
                "file_size": file_size,
                "filename": filename,
                "document": document_obj,                     # opcional (debug/observabilidad)
            }
            self.redis.rpush(DOCUMENT_QUEUE_KEY, json.dumps(payload, ensure_ascii=False))

        # 2) Persistir en DB
        direction = "inbound"
        msg_type = "document"
        ts_epoch = msg.timestamp
        provider_message_id = msg.id
        context_msg_provider_id = getattr(getattr(msg, "context", None), "id", None)
        raw_payload_json: str = msg.model_dump_json()

        document_json_str: Optional[str] = (
            json.dumps(document_obj, ensure_ascii=False) if document_obj is not None else None
        )

        mentions_obj = self._norm_mentions(msg)
        mentions_json_str = self._jsonb_str_or_none(mentions_obj)

        query = """
        INSERT INTO whatsapp.messages(
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions, raw_payload,
            context_msg_provider_id, document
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
            document_json_str if document_json_str is not None else None,
        ]

        inserted_id = self._insert_returning_id(self.db, query, params)

        # 3) Notificar al WS con bloque 'media' (como en video/audio)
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
                "type": "document",
                "wamid": provider_message_id,
                "media_id": media_id,
                "mime_type": mime_type,
                "filename": filename,
                "status": "queued"
            },
            "document": document_obj,
        })

        return inserted_id
