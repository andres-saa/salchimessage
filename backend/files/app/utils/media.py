from pathlib import Path
from typing import Optional, Dict, Tuple
import re
import aiohttp
import mimetypes

try:
    import magic  # opcional para detección MIME por contenido
except Exception:
    magic = None

from core.settings import WHATSAPP_TOKEN, GRAPH_API_VERSION

# --- Mapas de MIME → extensión (atajos para los más comunes) ---
AUDIO_MIME_MAP: Dict[str, str] = {
    "audio/ogg": ".ogg", "application/ogg": ".ogg",
    "audio/3gpp": ".3gp", "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a", "audio/x-m4a": ".m4a",
    "audio/aac": ".aac", "audio/wav": ".wav", "audio/webm": ".webm",
}

VIDEO_MIME_MAP: Dict[str, str] = {
    "video/mp4": ".mp4", "video/3gpp": ".3gp",
    "video/webm": ".webm", "video/ogg": ".ogv",
    "application/octet-stream": "",  # puede venir así desde Graph
}

IMAGE_MIME_MAP: Dict[str, str] = {
    "image/jpeg": ".jpg", "image/jpg": ".jpg",
    "image/png": ".png", "image/webp": ".webp",
    "image/gif": ".gif", "image/heic": ".heic", "image/heif": ".heif",
}

STICKER_MIME_MAP: Dict[str, str] = {
    "image/webp": ".webp",
    "application/octet-stream": ".webp",  # fallback común
}

# Para documentos **puede ser cualquier formato**; esto es solo una ayuda.
DOCUMENT_MIME_MAP: Dict[str, str] = {
    "application/pdf": ".pdf",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.ms-powerpoint": ".ppt",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    "text/plain": ".txt",
    "application/zip": ".zip",
    "application/x-7z-compressed": ".7z",
    "application/x-rar-compressed": ".rar",
    "application/json": ".json",
    "application/octet-stream": "",  # lo resolvemos por MIME/magic/mimetypes
}

# Para elegir subcarpeta según tipo WhatsApp
SUBDIR_BY_KIND: Dict[str, str] = {
    "audio": "audio",
    "video": "video",
    "image": "images",
    "sticker": "stickers",
    "document": "documents",
}

# --- Utilidades ---
# Respetar el ID como nombre: no forzar minúsculas ni cambiarlo,
# solo eliminar separadores de ruta y caracteres peligrosos.
def sanitize_id_filename(name: str) -> str:
    # Proteger contra path traversal y caracteres problemáticos
    safe = []
    allowed = set(
        "abcdefghijklmnopqrstuvwxyz"
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        "0123456789"
        "-_ .+=@"  # permite '.', '_', '-', '+', '=', '@' (wamid suele tener '.' y '=')
    )
    for ch in name:
        if ch in allowed:
            safe.append(ch)
        else:
            # reemplaza cualquier otro (incluye '/', '\', ':', etc.)
            safe.append("_")
    # evitar nombres vacíos
    cleaned = "".join(safe) or "file"
    # limitar largo por seguridad
    return cleaned[:200]

def _pick_map(kind: str) -> Dict[str, str]:
    if kind == "audio":
        return AUDIO_MIME_MAP
    if kind == "video":
        return VIDEO_MIME_MAP
    if kind == "image":
        return IMAGE_MIME_MAP
    if kind == "sticker":
        return STICKER_MIME_MAP
    if kind == "document":
        return DOCUMENT_MIME_MAP
    return {}

def guess_ext_from_mime(mime: Optional[str], kind: str) -> str:
    if not mime:
        return ""
    mime = mime.lower()
    # 1) mapa específico del tipo
    ext = _pick_map(kind).get(mime, "")
    if ext:
        return ext
    # 2) fallback genérico por mimetypes (útil para documentos de "cualquier formato")
    ext2 = mimetypes.guess_extension(mime)
    return ext2 or ""

def parse_filename_from_disposition(disposition: Optional[str]) -> Optional[str]:
    # Ya no se usa para nombrar archivos (nombre SIEMPRE = ID),
    # pero lo dejamos por si en el futuro quieres registrar/inspeccionar.
    if not disposition:
        return None
    m_star = re.search(r'filename\*\s*=\s*[^\'"]*\'[^\'"]*\'([^;]+)', disposition, flags=re.I)
    if m_star:
        return m_star.group(1)
    m = re.search(r'filename\s*=\s*"([^"]+)"', disposition, flags=re.I)
    if m:
        return m.group(1)
    m2 = re.search(r'filename\s*=\s*([^;]+)', disposition, flags=re.I)
    if m2:
        return m2.group(1).strip()
    return None

def extract_ext_from_filename(name: Optional[str]) -> str:
    # Como ignoramos el filename de Content-Disposition para el nombre final,
    # esta función no se usa para nombrar; la mantenemos por compatibilidad.
    if not name:
        return ""
    suffix = Path(name).suffix  # incluye el punto, ej ".pdf"
    return suffix.lower() if suffix else ""

# --- Llamadas a Graph y descarga ---
async def fetch_media_url(session: aiohttp.ClientSession, media_id: str) -> dict:
    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{media_id}"
    params = {"fields": "id,mime_type,sha256,file_size,url"}
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
    async with session.get(url, params=params, headers=headers, timeout=20) as resp:
        if resp.status != 200:
            raise RuntimeError(f"Graph media lookup {resp.status}: {await resp.text()}")
        return await resp.json()

async def download_file(session: aiohttp.ClientSession, download_url: str) -> Tuple[bytes, Dict[str, str]]:
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
    async with session.get(download_url, headers=headers, timeout=120) as resp:
        if resp.status != 200:
            raise RuntimeError(f"Media download {resp.status}: {await resp.text()}")
        payload = await resp.read()
        hdrs = {k.lower(): v for k, v in resp.headers.items()}
        return payload, hdrs

# --- Resolución robusta de extensión ---
def resolve_extension(
    kind: str,
    mime_type: Optional[str],
    download_headers: Optional[Dict[str, str]],
    payload: Optional[bytes] = None,
) -> str:
    """
    Orden de preferencia:
    1) Extensión por MIME (mapa) o mimetypes.guess_extension.
    2) Detección por bytes (magic), si está disponible.
    3) Fallback por tipo.
    """
    # 1) mime → extensión (mapa + mimetypes)
    ext = guess_ext_from_mime(mime_type, kind)
    if not ext and download_headers:
        ct = download_headers.get("content-type")
        if ct:
            ct_clean = ct.split(";")[0].strip().lower()
            ext = guess_ext_from_mime(ct_clean, kind)

    # 2) magic → extensión
    if (not ext) and magic and payload:
        try:
            m = magic.Magic(mime=True)
            mt = m.from_buffer(payload[:4096])
            ext = guess_ext_from_mime(mt, kind)
        except Exception:
            ext = ""

    # 3) fallbacks por tipo
    if not ext:
        ext = {
            "audio": ".bin",
            "video": ".mp4",
            "image": ".jpg",
            "sticker": ".webp",
            "document": ".bin",
        }.get(kind, ".bin")

    return ext

# --- Guardado genérico por tipo ---
async def save_bytes(
    media_id: str,
    mime_type: Optional[str],
    payload: bytes,
    base_dir: Path,
    kind: str,
    download_headers: Optional[Dict[str, str]] = None,
) -> Path:
    """
    kind ∈ {"audio","video","image","sticker","document"}
    NOMBRE DE ARCHIVO: **SIEMPRE** el ID (más la extensión resuelta).
    """
    subdir = SUBDIR_BY_KIND.get(kind, kind)
    target_dir = base_dir / subdir
    target_dir.mkdir(parents=True, exist_ok=True)

    # Extensión resuelta (no usamos filename del header para nombrar)
    ext = resolve_extension(
        kind=kind,
        mime_type=mime_type,
        download_headers=download_headers,
        payload=payload,
    )

    # Nombre SIEMPRE = ID
    safe_id = sanitize_id_filename(media_id)
    filename = f"{safe_id}{ext}"
    path = target_dir / filename

    # Evitar colisiones (no debería ocurrir si el ID es único)
    if path.exists():
        i = 1
        stem = path.stem
        while path.exists():
            path = target_dir / f"{stem}_{i}{ext}"
            i += 1

    path.write_bytes(payload)
    return path

# --- Flujo completo: obtener URL, descargar y guardar ---
async def fetch_and_save_media(
    session: aiohttp.ClientSession,
    media_id: str,
    kind: str,                 # "audio" | "video" | "image" | "sticker" | "document"
    base_dir: Path,
) -> Path:
    """
    Devuelve la ruta guardada. Sube excepciones si algo falla.
    """
    meta = await fetch_media_url(session, media_id)
    download_url = meta.get("url")
    mime_type = meta.get("mime_type")  # puede venir None

    if not download_url:
        raise RuntimeError(f"No se obtuvo download URL para media {media_id}")

    payload, headers = await download_file(session, download_url)
    return await save_bytes(
        media_id=media_id,
        mime_type=mime_type,
        payload=payload,
        base_dir=base_dir,
        kind=kind,
        download_headers=headers,
    )
