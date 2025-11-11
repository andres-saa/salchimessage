# models.py
from typing import List, Optional, Literal, Any
from pydantic import BaseModel, Field, ConfigDict

# ---------- Nivel "value" dentro de changes ----------
class TextContent(BaseModel):
    body: str
    # WhatsApp puede incluir menciones si viene de un grupo
    # [{"id": "573001234567"}]
    mentions: Optional[List[dict]] = None

class Context(BaseModel):
    # Mensaje al que se está respondiendo / citado
    from_: Optional[str] = Field(default=None, alias="from")
    id: Optional[str] = None
    # Estos flags aparecen cuando es reenviado
    forwarded: Optional[bool] = None
    frequently_forwarded: Optional[bool] = None

    model_config = ConfigDict(
        populate_by_name=True,
        extra="ignore",
        protected_namespaces=()
    )

# --- Medios ---
class MediaBase(BaseModel):
    id: Optional[str] = None          # si subiste a WhatsApp y te dan media_id
    link: Optional[str] = None        # si te llega un link (expira)
    mime_type: Optional[str] = None
    sha256: Optional[str] = None
    caption: Optional[str] = None
    filename: Optional[str] = None

    model_config = ConfigDict(extra="ignore")

class ImageObject(MediaBase): ...
class VideoObject(MediaBase): ...
class DocumentObject(MediaBase): ...
class StickerObject(MediaBase):
    animated: Optional[bool] = None

class AudioObject(MediaBase):
    voice: Optional[bool] = None  # true si es PTT (nota de voz)

# --- Ubicación ---
class LocationObject(BaseModel):
    latitude: float
    longitude: float
    name: Optional[str] = None
    address: Optional[str] = None
    url: Optional[str] = None

    model_config = ConfigDict(extra="ignore")

# --- Mensaje tipo "contacts" (vCard) ---
class ContactName(BaseModel):
    formatted_name: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None

    model_config = ConfigDict(extra="ignore")

class ContactOrg(BaseModel):
    company: Optional[str] = None
    department: Optional[str] = None
    title: Optional[str] = None

    model_config = ConfigDict(extra="ignore")

class ContactPhone(BaseModel):
    phone: str
    type: Optional[str] = None
    wa_id: Optional[str] = None

    model_config = ConfigDict(extra="ignore")

class ContactEmail(BaseModel):
    email: str
    type: Optional[str] = None

    model_config = ConfigDict(extra="ignore")

class ContactAddress(BaseModel):
    street: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    zip: Optional[str] = None
    country: Optional[str] = None
    type: Optional[str] = None

    model_config = ConfigDict(extra="ignore")

class ContactUrl(BaseModel):
    url: str
    type: Optional[str] = None

    model_config = ConfigDict(extra="ignore")

class ContactMessage(BaseModel):
    name: ContactName
    org: Optional[ContactOrg] = None
    phones: Optional[List[ContactPhone]] = None
    emails: Optional[List[ContactEmail]] = None
    addresses: Optional[List[ContactAddress]] = None
    urls: Optional[List[ContactUrl]] = None

    model_config = ConfigDict(extra="ignore")

# --- Interactivos (respuestas a botones/listas) ---
class ButtonReply(BaseModel):
    id: str
    title: str

    model_config = ConfigDict(extra="ignore")

class ListReply(BaseModel):
    id: str
    title: str
    description: Optional[str] = None

    model_config = ConfigDict(extra="ignore")

class InteractiveObject(BaseModel):
    # Cuando el usuario pulsa un botón o elige de una lista
    type: Literal["button", "list"]
    button_reply: Optional[ButtonReply] = None
    list_reply: Optional[ListReply] = None

    model_config = ConfigDict(extra="ignore")

# --- Reacciones ---
class ReactionObject(BaseModel):
    emoji: str
    message_id: str  # id del mensaje al que reaccionó

    model_config = ConfigDict(extra="ignore")


class Message(BaseModel):
    # "from" es palabra reservada; usamos from_ con alias
    from_: str = Field(alias="from")
    id: str
    timestamp: str  # WhatsApp lo manda como string (epoch en segundos)

    # Tipos más comunes de WhatsApp Cloud API
    type: Literal[
        "text",
        "image",
        "audio",
        "video",
        "document",
        "sticker",
        "location",
        "contacts",
        "interactive",
        "reaction",
        # puedes agregar más si los usas: "order", "system", "unknown", etc.
    ]

    # Contenido por tipo (opcionales; sólo uno vendrá poblado según "type")
    text: Optional[TextContent] = None
    image: Optional[ImageObject] = None
    audio: Optional[AudioObject] = None
    video: Optional[VideoObject] = None
    document: Optional[DocumentObject] = None
    sticker: Optional[StickerObject] = None
    location: Optional[LocationObject] = None
    contacts: Optional[List[ContactMessage]] = None
    interactive: Optional[InteractiveObject] = None
    reaction: Optional[ReactionObject] = None

    # Contexto: respuestas/reenviados
    context: Optional[Context] = None

    model_config = ConfigDict(
        populate_by_name=True,
        extra="ignore",
        protected_namespaces=()
    )


class Profile(BaseModel):
    name: Optional[str] = None


class Contact(BaseModel):
    # Contacto del REMITENTE (metadatos del webhook)
    profile: Optional[Profile] = None
    wa_id: str

    model_config = ConfigDict(extra="ignore")


class Metadata(BaseModel):
    display_phone_number: Optional[str] = None
    phone_number_id: str

    model_config = ConfigDict(extra="ignore")


class Value(BaseModel):
    messaging_product: Literal["whatsapp"]
    metadata: Optional[Metadata] = None
    contacts: Optional[List[Contact]] = None  # quién envió
    messages: Optional[List[Message]] = None  # lo que envió
    statuses: Optional[List[Any]] = None      # estatus de entrega/lectura/etc.
    errors: Optional[List[Any]] = None        # por si llegan errores

    model_config = ConfigDict(extra="ignore")


class Change(BaseModel):
    field: str
    value: Value

    model_config = ConfigDict(extra="ignore")


# ---------- Árbol completo del webhook ----------
class Entry(BaseModel):
    id: Optional[str] = None
    changes: List[Change]

    model_config = ConfigDict(extra="ignore")


class WebhookPayload(BaseModel):
    object: Optional[str] = None
    entry: List[Entry]

    model_config = ConfigDict(extra="ignore")
