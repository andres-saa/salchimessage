import os, json
import redis  # pip install redis
from core.database import Db as Database
from schemas.message import Message

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
AUDIO_QUEUE_KEY = os.getenv("AUDIO_QUEUE_KEY", "wa:queue:audio")  # FIFO por lista

class AudioMessage():
    def __init__(self):
        self.db = Database()
        # decode_responses=True ⇒ guarda/lee JSON como str (útil para BLPOP)
        self.redis = redis.Redis.from_url(REDIS_URL, decode_responses=True)

    def process_audio_message(self, msg: Message, account_id: int, conversation_id: int):
        print(msg)
        # --- FIFO: RPUSH (productor) + BLPOP (consumidor) ---
        # RPUSH agrega al "final" (tail) de la lista; BLPOP saca del "inicio" (head).
        # Esto mantiene el orden de llegada ⇒ FIFO.
        if msg.audio:
            audio_obj = msg.audio.model_dump()  # dict puro del audio
            self.redis.rpush(AUDIO_QUEUE_KEY, json.dumps(audio_obj, ensure_ascii=False))

            # -------------------------------------------------------------
            # Consumidor FIFO (EN OTRO SERVIDOR) — SOLO REFERENCIA (comentado)
            # import redis, json, os
            # r = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"),
            #                          decode_responses=True)
            # QUEUE = os.getenv("AUDIO_QUEUE_KEY", "wa:queue:audio")
            # while True:
            #     # BLPOP bloquea hasta que haya un item y lo saca del HEAD ⇒ FIFO
            #     _, payload = r.blpop(QUEUE, timeout=0)
            #     audio_obj = json.loads(payload)
            #     # procesar_audio(audio_obj)
            # --------------------------------------------------------------

        # --- (Opcional) resto de tu lógica / DB ---
        direction = "inbound"
        msg_type = "audio"
        ts_epoch = msg.timestamp
        text_body = msg.audio.caption if msg.video else None
        mentions = msg.text.mentions if msg.text else None
        provider_message_id = msg.id
        context_msg_provider_id = msg.context.id if msg.context else None
        raw_payload_json = msg.model_dump_json()
        audio_json_str = msg.audio.model_dump_json() if msg.audio else None

        query = """
        INSERT INTO whatsapp.messages(
            account_id, conversation_id, direction, msg_type, ts_epoch,
            text_body, provider_message_id, mentions, raw_payload,
            context_msg_provider_id, audio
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
                audio_json_str,
            ],
        )
