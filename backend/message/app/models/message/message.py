from __future__ import annotations

import os
import json
from typing import Any, Optional, Dict, Tuple
from core.database  import Db as Database
import redis  # pip install redis
from schemas.message import Entry
from models.message.tools import message_text,message_audio,message_contacts,message_document,message_image,message_interactive,message_location,message_reaction,message_status,message_sticker,message_video

from schemas.message import Contact
from models.helpers.initials import initials_from_name






class ValidateMessage:
    """
    Guarda el payload del webhook en Redis únicamente.

    Claves usadas:
      - String: <prefix>:message:<message_id> = JSON (opcional TTL)
      - Lista : <prefix>:messages  (LPUSH JSON para workers/consumidores)
      - PubSub: <prefix>:channel   (publish JSON) [opcional]

    Args:
        redis_url: URL de conexión a Redis. Por defecto REDIS_URL o "redis://localhost:6379/0".
        redis_prefix: Prefijo base para las claves.
        use_pubsub: Si True publica el JSON en <prefix>:channel (no bloqueante).
        ttl_seconds: Si > 0, aplica expiración (TTL) al string por message_id.
    """

    def __init__(self):
        self.db = Database()
        self.msg_text = message_text.TextMessage()
        self.msg_audio = message_audio.AudioMessage()
        self.msg_video = message_video.VideoMessage()
        self.msg_document = message_document.DocumentMessage()
        self.msg_image = message_image.ImageMessage()
        self.msg_sticker = message_sticker.StickerMessage()
        self.msg_location = message_location.LocationMessage()
        self.msg_contacts = message_contacts.ContactMessage()
        self.msg_interactive = message_interactive.InteractiveMessage()
        self.msg_reaction = message_reaction.ReactionMessage()
        self.msg_status = message_status.StatusMessage()
        self.acounts = self.db.fetch_one(query='select * from whatsapp.accounts_by_waba')


    def exist_conversation(self,phone_e164:str,account_id:str):
        query = self.db.build_select_query('whatsapp.conversations',fields=['id'],condition=[f"phone_e164 = '{phone_e164}' and account_id = '{account_id}' "])
        result = self.db.fetch_all(query=query)
        return False if not result else True
    
    def process_context_message(self, entry):
        print("soy de contexto")


    def process_unknown_message(self, entry):
        print(entry)

    # --- Selector de herramienta por tipo ---
    def get_message_tool(self, message_type: str):
        tools = {
            "text":         self.msg_text.process_text_message,
            "audio":        self.msg_audio.process_audio_message,
            "video":        self.msg_video.process_video_message,
            "document":     self.msg_document.process_document_message,
            "image":        self.msg_image.process_image_message,
            "sticker":      self.msg_sticker.process_sticker_message,
            "location":     self.msg_location.process_location_message,
            "contacts":     self.msg_contacts.process_contacts_message,
            "interactive":  self.msg_interactive.process_interactive_message,
            "reaction":     self.msg_reaction.process_reaction_message,
            "context":      self.process_context_message,
            "status":       self.msg_status.process_status_message,
        }
        return tools.get(message_type, self.process_unknown_message)

    # --- Entrada principal ---

    def conversation_exist(self,phone_e164:str,account_id:str):
        query = self.db.build_select_query(target="whatsapp.conversations",condition=f"phone_e164 = '{phone_e164}' and account_id = '{account_id}'",fields=['id'])
        result = self.db.fetch_one(query=query)
        return result["id"] if result else None
    
    def create_contact(self, contact: Contact):
        query = """
            INSERT INTO whatsapp.contacts (
                phone_e164, display_name, initials
            ) VALUES (%s, %s, %s) returning id;
        """
        name = (contact.profile.name if contact.profile else None) or ""
        initials = initials_from_name(name=name)
        params = [contact.wa_id, name, initials]
        result = self.db.execute_query(query=query, params=params,fetch=True)
        contact_id = result["id"]
        return contact_id
    
    def create_conversation(self,account_id,contact_id,last_message_id,phone_e164):
        query = """ INSERT INTO whatsapp.conversations(
                     account_id, contact_id,last_message_id, phone_e164)
                    VALUES ( %s, %s,%s, %s) returning id;
                """
        conversation_id = self.db.execute_query(query=query,params=[account_id,contact_id,last_message_id ,phone_e164],fetch=True)
        return conversation_id
    
    def receive_message(self, entry: Entry):
        """
        entry debe tener al menos:
        {
            "type": "text" | "audio" | "video" | "document" | "image" | "sticker" |
                    "location" | "contacts" | "interactive" | "reaction" | "context" | "status",
            "image": None,
            "audio": None,
            "video": None,
            "document": None,
            "sticker": None,
            "location": None,
            "contacts": None,
            "interactive": None,
            "reaction": None,
            "context": None,
            "status": None
        }
        """
        for ent in  entry.changes:
            for cont in ent.value.contacts:
                phone_e164 = cont.wa_id
                acount_id = self.acounts["data"][entry.id]["id"]
                conversation_id = self.conversation_exist(phone_e164,acount_id)
                print(conversation_id)

                if not conversation_id:
                   contact_id = self.create_contact(cont)
                   conversation_id = self.create_conversation(
                       account_id= acount_id ,
                       contact_id=contact_id,
                       last_message_id=None,
                       phone_e164=phone_e164)
              
                for msg in  ent.value.messages:
                    message_type = (msg or {}).type.strip().lower()
                    function = self.get_message_tool(message_type)
                    function(msg,acount_id,conversation_id)


    def get_conversations_by_acount_id(self,acount_id:int):
        query = "SELECT * FROM whatsapp.v_conversation_list where account_id = %s"
        result = self.db.fetch_all(query=query,params=[acount_id])
        return result if result else []