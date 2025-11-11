import os
import json
from typing import Optional
from schemas.message import Message
from .ws_notifier_base import BaseWsNotifier

TEXT_QUEUE_KEY = os.getenv("TEXT_QUEUE_KEY", "wa:queue:text")


class TextMessage(BaseWsNotifier):
    def process_text_message(self, msg: Message, account_id: int, conversation_id: int) -> Optional[int]:
        print(msg)

        # 1) Encolar en FIFO (opcional, pero útil para NLP/moderación, etc.)
        if getattr(msg, "text", None):
            payload = {
                "id": msg.id,
                "account_id": account_id,
                "conversation_id": conversation_id,
                "timestamp": msg.timestamp,
                "text": {
                    "body": getattr(msg.text, "body", None),
                    "mentions": getattr(msg.text, "mentions", None),
                },
            }
            self.redis.rpush(TEXT_QUEUE_KEY, json.dumps(payload, ensure_ascii=False))

        # 2) Persistir en DB
        direction = "inbound"
        msg_type = "text"
        ts_epoch = msg.timestamp
        text_body = getattr(msg.text, "body", None) if getattr(msg, "text", None) else None

        mentions = None
        if getattr(msg, "text", None) and getattr(msg.text, "mentions", None):
            mentions = json.dumps(msg.text.mentions, ensure_ascii=False)

        provider_message_id = msg.id
        context_msg_provider_id = msg.context.id if getattr(msg, "context", None) else None
        raw_payload_json = msg.model_dump_json()

        query = """
        INSERT INTO whatsapp.messages(
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions, raw_payload,
            context_msg_provider_id
        )
        VALUES (%s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s)
        RETURNING id;
        """
        params = [
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions, raw_payload_json,
            context_msg_provider_id,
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
            "mentions": json.loads(mentions) if mentions else None,
        })
        return inserted_id
