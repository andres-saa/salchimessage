import os
import json
from typing import Optional, Dict, Any
from schemas.message import Message
from .ws_notifier_base import BaseWsNotifier

LOCATION_QUEUE_KEY = os.getenv("LOCATION_QUEUE_KEY", "wa:queue:location")


class LocationMessage(BaseWsNotifier):
    """
    Procesa mensajes WhatsApp 'location' (lat, lng, name, address).
    """
    def process_location_message(self, msg: Message, account_id: int, conversation_id: int) -> Optional[int]:
        # Normaliza a dict
        location_obj: Optional[Dict[str, Any]] = None
        if getattr(msg, "location", None):
            try:
                location_obj = msg.location.model_dump()
            except Exception:
                location_obj = dict(msg.location)  # por si ya es dict

        # 1) Encolar FIFO
        if location_obj:
            payload = {
                "id": msg.id,
                "account_id": account_id,
                "conversation_id": conversation_id,
                "timestamp": msg.timestamp,
                "location": location_obj,
            }
            self.redis.rpush(LOCATION_QUEUE_KEY, json.dumps(payload, ensure_ascii=False))

        # 2) Persistir DB
        direction = "inbound"
        msg_type = "location"
        ts_epoch = int(msg.timestamp)
        name = location_obj.get("name") if location_obj else None
        address = location_obj.get("address") if location_obj else None
        lat = location_obj.get("latitude") if location_obj else None
        lng = location_obj.get("longitude") if location_obj else None

        # text_body legible
        parts = []
        if name: parts.append(str(name))
        if address: parts.append(str(address))
        if lat is not None and lng is not None:
            parts.append(f"({lat}, {lng})")
        text_body = " - ".join(parts) if parts else None

        provider_message_id = msg.id
        context_msg_provider_id = getattr(getattr(msg, "context", None), "id", None)
        raw_payload_json = msg.model_dump_json() if hasattr(msg, "model_dump_json") else json.dumps(msg.__dict__, ensure_ascii=False)
        location_json_str = json.dumps(location_obj, ensure_ascii=False) if location_obj is not None else None

        query = """
        INSERT INTO whatsapp.messages(
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions, raw_payload,
            context_msg_provider_id, location
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s::jsonb,
            %s, %s::jsonb
        )
        RETURNING id;
        """
        params = [
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, None, raw_payload_json,
            context_msg_provider_id, location_json_str,
        ]
        inserted_id = self._insert_returning_id(self.db, query, params)

        # 3) Notificar WS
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
            "location": location_obj,
        })
        return inserted_id
