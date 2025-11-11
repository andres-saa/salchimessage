# app/services/image_message.py
import os
import json
from typing import Optional, Any, Dict, Union

from schemas.message import Message
from .ws_notifier_base import BaseWsNotifier  # Debe inicializar self.db, self.redis y exponer _insert_returning_id, _notify_ws

IMAGE_QUEUE_KEY = os.getenv("IMAGE_QUEUE_KEY", "wa:queue:image")


class ImageMessage(BaseWsNotifier):
    """
    Productor: recibe Message con image, encola payload para el worker (FIFO) y persiste en DB.
    - Encola SIEMPRE con la forma { "id": <media_id> } para que el worker (que hace GET /{media_id}) funcione.
    - Incluye wamid, account_id, conversation_id y metadata útil (caption, etc.).
    - Persiste en DB con CAST explícito ::jsonb para columnas JSONB.
    """

    def _norm_mentions(self, msg: Message) -> Optional[Union[dict, list]]:
        """
        Normaliza las menciones a dict/list o None.
        """
        # 1) Si la clase base provee helper, úsalo
        if hasattr(self, "_mentions_json"):
            res = self._mentions_json(msg)  # puede ser dict/list/str/None
            if isinstance(res, (dict, list)):
                return res
            if isinstance(res, str) and res.strip():
                try:
                    return json.loads(res)
                except Exception:
                    return None
            return None

        # 2) Fallback: leer de msg.text.mentions si existe
        if getattr(msg, "text", None) and getattr(msg.text, "mentions", None):
            return msg.text.mentions

        return None

    @staticmethod
    def _jsonb_str_or_none(obj: Optional[Union[dict, list]]) -> Optional[str]:
        """
        Serializa a string JSON si obj es dict/list; si None, retorna None.
        """
        if obj is None:
            return None
        return json.dumps(obj, ensure_ascii=False)

    def process_image_message(self, msg: Message, account_id: int, conversation_id: int) -> Optional[int]:
        # --- 0) Verificación de inicialización
        if not hasattr(self, "db") or not hasattr(self, "redis"):
            raise RuntimeError("BaseWsNotifier no inicializó self.db/self.redis. Revisa __init__ en la clase padre.")

        # --- 1) Preparar payload para la cola (FIFO, consumidor tipo video-worker)
        image_obj: Optional[Dict[str, Any]] = None
        media_id: Optional[str] = None
        caption: Optional[str] = None
        mime_type: Optional[str] = None
        sha256: Optional[str] = None
        file_size: Optional[int] = None
        filename: Optional[str] = None

        if getattr(msg, "image", None):
            # dict crudo del objeto imagen
            image_obj = msg.image.model_dump()

            # Campos típicos (si tu esquema los expone)
            media_id = getattr(msg.image, "id", None)
            caption = getattr(msg.image, "caption", None)
            mime_type = getattr(msg.image, "mime_type", None)
            sha256 = getattr(msg.image, "sha256", None)
            file_size = getattr(msg.image, "file_size", None)
            filename = getattr(msg.image, "filename", None)

            # ⚠️ Importante: el worker espera "id" = media_id
            queue_payload = {
                "id": media_id,                   # <- lo que consumen tus workers: media_id
                "wamid": msg.id,                  # ID del mensaje (utilidad para trazabilidad)
                "type": "image",                  # tipo de media
                "account_id": account_id,
                "conversation_id": conversation_id,
                "timestamp": msg.timestamp,
                "caption": caption,
                # Metadatos opcionales útiles para el worker/logs:
                "mime_type": mime_type,
                "sha256": sha256,
                "file_size": file_size,
                "filename": filename,
                "image": image_obj,               # opcional (debug/observabilidad)
            }

            # Empujar a la cola FIFO (productor)
            self.redis.rpush(IMAGE_QUEUE_KEY, json.dumps(queue_payload, ensure_ascii=False))

        # --- 2) Persistir en DB
        direction = "inbound"
        msg_type = "image"
        ts_epoch = msg.timestamp
        provider_message_id = msg.id
        context_msg_provider_id = getattr(getattr(msg, "context", None), "id", None)
        raw_payload_json: str = msg.model_dump_json()

        # Serialización de imagen para DB
        image_json_str: Optional[str] = json.dumps(image_obj, ensure_ascii=False) if image_obj is not None else None

        # Mentions normalizado a dict/list y luego a string JSON
        mentions_obj = self._norm_mentions(msg)
        mentions_json_str = self._jsonb_str_or_none(mentions_obj)

        query = """
        INSERT INTO whatsapp.messages(
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions, raw_payload,
            context_msg_provider_id, image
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
            caption,
            provider_message_id,
            mentions_json_str if mentions_json_str is not None else None,
            raw_payload_json,
            context_msg_provider_id,
            image_json_str if image_json_str is not None else None,
        ]

        inserted_id = self._insert_returning_id(self.db, query, params)

        # --- 3) Notificar al WebSocket
        # Enviamos los campos que el front necesita para pintar inmediatamente el mensaje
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
            # Media para que el front muestre un placeholder mientras el worker descarga
            "media": {
                "type": "image",
                "wamid": provider_message_id,
                "media_id": media_id,
                "mime_type": mime_type,
                "filename": filename,
                "status": "queued"  # el worker actualizará/emitirá evento cuando lo guarde
            },
            # Objeto crudo (útil si tu front lo usa); si no, puedes omitirlo
            "image": image_obj,
        })

        return inserted_id
