

from core.database import Db as Database
from schemas.message import Message
class TextMessage():
    def __init__(self):
        self.db = Database()
        pass
                
    def process_text_message(self,msg:Message,account_id:int,conversation_id:int):
        print(msg)     
        direction = 'inbound' 
        msg_type = "text"
        ts_epoch = msg.timestamp
        text_body = msg.text.body
        mentions = msg.text.mentions
        provider_message_id = msg.id
        context_msg_provider_id = msg.context.id if msg.context else None, 
        raw_payload = msg.model_dump_json(), 
        query  = """
        
        INSERT INTO whatsapp.messages(
         account_id, conversation_id, direction, msg_type, ts_epoch, text_body, provider_message_id,mentions,raw_payload,context_msg_provider_id)
        VALUES (%s, %s, %s, %s, %s, %s,%s, %s,%s,%s );
        
         """
        
        self.db.execute_query(query=query,params=[account_id,conversation_id,direction,msg_type,ts_epoch,text_body,provider_message_id,mentions,raw_payload,context_msg_provider_id])