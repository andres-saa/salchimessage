import os
import json
from typing import Optional
from schemas.message import Message
from .ws_notifier_base import BaseWsNotifier

REACTION_QUEUE_KEY = os.getenv("REACTION_QUEUE_KEY", "wa:queue:reaction")


class ReactionMessage(BaseWsNotifier):
    def process_reaction_message(self, msg: Message, account_id: int, conversation_id: int) -> Optional[int]:
        print(msg)

        # 1) Encolar en FIFO
        if getattr(msg, "reaction", None):
            r = msg.reaction
            payload = {
                "id": msg.id,  # id de esta reacción
                "message_id": getattr(r, "message_id", None),  # target provider id
                "emoji": getattr(r, "emoji", None),
                "remove": getattr(r, "remove", False),
                "account_id": account_id,
                "conversation_id": conversation_id,
                "timestamp": msg.timestamp,
            }
            self.redis.rpush(REACTION_QUEUE_KEY, json.dumps(payload, ensure_ascii=False))

        # 2) Persistir en DB
        direction = "inbound"
        msg_type = "reaction"
        ts_epoch = msg.timestamp
        text_body = getattr(msg.reaction, "emoji", None) if getattr(msg, "reaction", None) else None
        mentions = None

        provider_message_id = msg.id

        reacted_to_provider_id = getattr(msg.reaction, "message_id", None) if getattr(msg, "reaction", None) else None
        context_msg_provider_id = reacted_to_provider_id or (msg.context.id if getattr(msg, "context", None) else None)

        raw_payload_json = msg.model_dump_json()
        reaction_json_str = msg.reaction.model_dump_json() if getattr(msg, "reaction", None) else None

        query = """
        INSERT INTO whatsapp.messages(
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions, raw_payload,
            context_msg_provider_id, reaction
        )
        VALUES (%s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s)
        RETURNING id;
        """
        params = [
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions, raw_payload_json,
            context_msg_provider_id, reaction_json_str,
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
            "reaction": json.loads(reaction_json_str) if reaction_json_str else None,
        })
        return inserted_id
