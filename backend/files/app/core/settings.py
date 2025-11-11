import os
from pathlib import Path

# Redis
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# Queues (corrige typo de DOCUMENT_QUEUE_KEY)
AUDIO_QUEUE_KEY    = os.getenv("AUDIO_QUEUE_KEY",    "wa:queue:audio")
VIDEO_QUEUE_KEY    = os.getenv("VIDEO_QUEUE_KEY",    "wa:queue:video")
DOCUMENT_QUEUE_KEY = os.getenv("DOCUMENT_QUEUE_KEY", "wa:queue:document")
IMAGE_QUEUE_KEY    = os.getenv("IMAGE_QUEUE_KEY",    "wa:queue:image")
STICKER_QUEUE_KEY  = os.getenv("STICKER_QUEUE_KEY",  "wa:queue:sticker")

# Meta / Graph
# Meta / Graph
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "EAAbsTWZCJe3gBP6OZCDADzZAm2KclfdyhR3ZBaSPzi1OdiF9hzRBprZA8Rkk1FByqqWw6LKW7A8AKx7ZBvpAfDVZBXSs3vDDxXLaBmJvSOmuPFxyvZAzMqMrRjkL3OeIKgS072kelLeOZAyDnBxYsBZAyuCyQttYacZAI7ZBbZBdhYdlnZBcSGfF2ZB2c8tZBKq7kz6qhgg9bQAeZBVHnLLucGOM4Wh1K91jS9vA9iZCeYuTOs")
GRAPH_API_VERSION = os.getenv("GRAPH_API_VERSION", "v24.0")

# Concurrencia
AUDIO_WORKER_CONCURRENCY    = max(1, int(os.getenv("AUDIO_WORKER_CONCURRENCY", "1")))
VIDEO_WORKER_CONCURRENCY    = max(1, int(os.getenv("VIDEO_WORKER_CONCURRENCY", "1")))
DOCUMENT_WORKER_CONCURRENCY = max(1, int(os.getenv("DOCUMENT_WORKER_CONCURRENCY", "1")))
IMAGE_WORKER_CONCURRENCY    = max(1, int(os.getenv("IMAGE_WORKER_CONCURRENCY", "1")))
STICKER_WORKER_CONCURRENCY  = max(1, int(os.getenv("STICKER_WORKER_CONCURRENCY", "1")))

# Paths de guardado (minúscula). Mantengo el estilo de tus rutas existentes.
AUDIO_SAVE_DIR    = Path("files/audio")
VIDEO_SAVE_DIR    = Path("files/video")
DOCUMENT_SAVE_DIR = Path("files/document")
IMAGE_SAVE_DIR    = Path("files/image")
STICKER_SAVE_DIR  = Path("files/sticker")

# Crear carpetas si no existen
AUDIO_SAVE_DIR.mkdir(parents=True, exist_ok=True)
VIDEO_SAVE_DIR.mkdir(parents=True, exist_ok=True)
DOCUMENT_SAVE_DIR.mkdir(parents=True, exist_ok=True)
IMAGE_SAVE_DIR.mkdir(parents=True, exist_ok=True)
STICKER_SAVE_DIR.mkdir(parents=True, exist_ok=True)
