import os, json
import redis  # pip install redis
from core.database import Db as Database
from schemas.message import Message

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
IMAGE_QUEUE_KEY = os.getenv("IMAGE_QUEUE_KEY", "wa:queue:image")  # FIFO por lista

class ImageMessage():
    def __init__(self):
        self.db = Database()
        # decode_responses=True ⇒ guarda/lee JSON como str (útil para BLPOP)
        self.redis = redis.Redis.from_url(REDIS_URL, decode_responses=True)

    def process_image_message(self, msg: Message, account_id: int, conversation_id: int):
        print(msg)
        # --- FIFO: RPUSH (productor) + BLPOP (consumidor) ---
        # RPUSH agrega al "final" (tail) de la lista; BLPOP saca del "inicio" (head).
        # Esto mantiene el orden de llegada ⇒ FIFO.
        # if msg.image:
        #     image_obj = msg.image.model_dump()  # dict puro del image
        #     self.redis.rpush(image_QUEUE_KEY, json.dumps(image_obj, ensure_ascii=False))

        if msg.image:
            image_obj = msg.image.model_dump()  # dict puro del image
            self.redis.rpush(IMAGE_QUEUE_KEY, json.dumps(image_obj, ensure_ascii=False))

            # -------------------------------------------------------------
            # Consumidor FIFO (EN OTRO SERVIDOR) — SOLO REFERENCIA (comentado)
            # import redis, json, os
            # r = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"),
            #                          decode_responses=True)
            # QUEUE = os.getenv("image_QUEUE_KEY", "wa:queue:image")
            # while True:
            #     # BLPOP bloquea hasta que haya un item y lo saca del HEAD ⇒ FIFO
            #     _, payload = r.blpop(QUEUE, timeout=0)
            #     image_obj = json.loads(payload)
            #     # procesar_image(image_obj)
            # --------------------------------------------------------------

        # --- (Opcional) resto de tu lógica / DB ---
        direction = "inbound"
        msg_type = "image"
        ts_epoch = msg.timestamp
        text_body = msg.image.caption if msg.image else None
        mentions = msg.text.mentions if msg.text else None
        provider_message_id = msg.id
        context_msg_provider_id = msg.context.id if msg.context else None
        raw_payload_json = msg.model_dump_json()
        image_json_str = msg.image.model_dump_json() if msg.image else None

        query = """
        INSERT INTO whatsapp.messages(
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions, raw_payload,
            context_msg_provider_id, image
        )
        VALUES (%s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s);
        """
        self.db.execute_query(
            query=query,
            params=[
                account_id,
                conversation_id,
                direction,
                msg_type,
                ts_epoch,
                text_body,
                provider_message_id,
                mentions,
                raw_payload_json,
                context_msg_provider_id,
                image_json_str,
            ],
        )
