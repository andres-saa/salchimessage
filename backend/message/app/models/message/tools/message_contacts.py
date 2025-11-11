import os
import json
from typing import Optional, List, Dict, Any
from schemas.message import Message
from .ws_notifier_base import BaseWsNotifier  # expone self.db, self.redis, _insert_returning_id, _notify_ws

CONTACTS_QUEUE_KEY = os.getenv("CONTACTS_QUEUE_KEY", "wa:queue:contacts")


def _contacts_preview(contacts: List[Dict[str, Any]]) -> str:
    """
    Genera un resumen corto para text_body: 'Nombre (tel) · Nombre2 (tel2, tel3)'
    """
    items = []
    for c in contacts or []:
        name = (c.get("name") or {}).get("formatted_name") or (c.get("name") or {}).get("first_name") or ""
        phones = [p.get("phone") for p in (c.get("phones") or []) if p.get("phone")]
        if name and phones:
            items.append(f"{name} ({', '.join(phones)})")
        elif name:
            items.append(name)
        elif phones:
            items.append(", ".join(phones))
    return " · ".join(items)[:1024]  # evita textos gigantes


class ContactMessage(BaseWsNotifier):
    """
    Procesa mensajes WhatsApp 'contacts' (pueden venir múltiples contactos).
    - Encola en FIFO: { id, account_id, conversation_id, timestamp, contacts: [...] }
    - Persiste en DB (contacts::jsonb)
    - Emite WS 'message.created'
    """
    def process_contacts_message(self, msg: Message, account_id: int, conversation_id: int) -> Optional[int]:
        # --- Normalización ---
        contacts_list = None
        # Pydantic: usa 'msg.contacts' (plural). Si tu schema mapea distinto, ajusta aquí.
        if hasattr(msg, "contacts") and msg.contacts:
            # Puede ser list[ContactModel]; convertir a list[dict]
            try:
                contacts_list = [c.model_dump() for c in msg.contacts]  # type: ignore[attr-defined]
            except Exception:
                contacts_list = msg.contacts  # ya sería una list[dict]
        else:
            # fallback por si llega como dict crudo en msg.dict()
            d = msg.model_dump() if hasattr(msg, "model_dump") else msg.__dict__
            contacts_list = d.get("contacts")

        # --- 1) Encolar FIFO ---
        if contacts_list:
            payload = {
                "id": msg.id,
                "account_id": account_id,
                "conversation_id": conversation_id,
                "timestamp": msg.timestamp,
                "contacts": contacts_list,
            }
            self.redis.rpush(CONTACTS_QUEUE_KEY, json.dumps(payload, ensure_ascii=False))

        # --- 2) Persistir DB ---
        direction = "inbound"
        msg_type = "contacts"
        ts_epoch = int(msg.timestamp)
        # text_body: resumen legible
        text_body = _contacts_preview(contacts_list or [])
        provider_message_id = msg.id
        context_msg_provider_id = getattr(getattr(msg, "context", None), "id", None)

        raw_payload_json = msg.model_dump_json() if hasattr(msg, "model_dump_json") else json.dumps(msg.__dict__, ensure_ascii=False)
        contacts_json_str = json.dumps(contacts_list, ensure_ascii=False) if contacts_list is not None else None

        query = """
        INSERT INTO whatsapp.messages(
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions, raw_payload,
            context_msg_provider_id, contact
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
            context_msg_provider_id, contacts_json_str,
        ]
        inserted_id = self._insert_returning_id(self.db, query, params)

        # --- 3) Notificación WS ---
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
            "contacts": contacts_list,
        })
        return inserted_id
