import os
import json
from typing import Optional, Any, List
from schemas.message import Message
from .ws_notifier_base import BaseWsNotifier

STICKER_QUEUE_KEY = os.getenv("STICKER_QUEUE_KEY", "wa:queue:sticker")


class StickerMessage(BaseWsNotifier):
    def _mentions_to_json(self, mentions: Optional[Any]) -> Optional[str]:
        """
        Convierte mentions (posible lista de modelos Pydantic) a JSON string.
        Devuelve None si no hay menciones.
        """
        if not mentions:
            return None
        try:
            # Si es lista de modelos Pydantic
            if isinstance(mentions, list) and mentions and hasattr(mentions[0], "model_dump"):
                data: List[dict] = [m.model_dump() for m in mentions]
                return json.dumps(data, ensure_ascii=False)
            # Si ya es lista/dict nativo
            return json.dumps(mentions, ensure_ascii=False)
        except Exception:
            # Evitar que un fallo de serialización rompa el flujo
            return None

    def process_sticker_message(
        self,
        msg: Message,
        account_id: int,
        conversation_id: int
    ) -> Optional[int]:
        print(msg)

        # ===== 1) Encolar en FIFO (producer) =====
        # Para descargar el media luego, el worker necesita el media_id del sticker.
        sticker_media_id = None
        sticker_obj = None
        if getattr(msg, "sticker", None):
            sticker_obj = msg.sticker.model_dump()
            sticker_media_id = sticker_obj.get("id")  # <- este es el ID de media de Graph

            payload = {
                "id": sticker_media_id,               # IMPORTANT: media_id (no el message_id)
                "provider_message_id": msg.id,        # message_id para referencia
                "account_id": account_id,
                "conversation_id": conversation_id,
                "timestamp": msg.timestamp,
                "sticker": sticker_obj,
            }
            # rpush FIFO
            self.redis.rpush(STICKER_QUEUE_KEY, json.dumps(payload, ensure_ascii=False))

        # ===== 2) Persistir en DB =====
        direction = "inbound"
        msg_type = "sticker"
        ts_epoch = msg.timestamp
        text_body = None  # stickers normalmente no traen caption

        mentions_json = None
        if getattr(msg, "text", None) and getattr(msg.text, "mentions", None):
            mentions_json = self._mentions_to_json(msg.text.mentions)

        provider_message_id = msg.id  # id del mensaje de WhatsApp
        context_msg_provider_id = msg.context.id if getattr(msg, "context", None) else None
        raw_payload_json = msg.model_dump_json()
        sticker_json_str = msg.sticker.model_dump_json() if getattr(msg, "sticker", None) else None

        query = """
        INSERT INTO whatsapp.messages(
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions, raw_payload,
            context_msg_provider_id, sticker
        )
        VALUES (%s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s)
        RETURNING id;
        """
        params = [
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions_json, raw_payload_json,
            context_msg_provider_id, sticker_json_str,
        ]
        inserted_id = self._insert_returning_id(self.db, query, params)

        # ===== 3) Notificar por WebSocket =====
        self._notify_ws("message.created", {
            "id": inserted_id,
            "account_id": account_id,
            "conversation_id": conversation_id,
            "msg_type": msg_type,
            "direction": direction,
            "timestamp": ts_epoch,
            "provider_message_id": provider_message_id,
            "context_msg_provider_id": context_msg_provider_id,
            "text_body": text_body,
            "sticker": json.loads(sticker_json_str) if sticker_json_str else None,
        })

        return inserted_id
