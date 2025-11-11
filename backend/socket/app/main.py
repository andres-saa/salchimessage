#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import json
import asyncio
from typing import Optional, Set
from dataclasses import dataclass, field

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query, APIRouter
from starlette.websockets import WebSocketState

# Redis asyncio (redis-py >= 4)
from redis.asyncio import Redis

# ================== Config ==================
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
WS_PUBSUB_CHANNEL = os.getenv("WS_PUBSUB_CHANNEL", "ws:events")

# Límites razonables para mps
DEFAULT_MPS = int(os.getenv("WS_DEFAULT_MPS", "5"))
MAX_MPS = int(os.getenv("WS_MAX_MPS", "50"))

app = FastAPI(title="socket")
router = APIRouter()


# ================== Modelo de cliente ==================
# eq=False => hash por identidad (id(self)), permite usarlo en un set
@dataclass(eq=False)
class Client:
    websocket: WebSocket
    account_id: Optional[int]
    conversation_id: Optional[int]
    mps: int
    queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    sender_task: Optional[asyncio.Task] = None

    def matches(self, event: dict) -> bool:
        """True si el evento aplica a este cliente (por account_id y conversation_id)."""
        data = event.get("data", {})
        if self.account_id is not None and data.get("account_id") != self.account_id:
            return False
        if self.conversation_id is not None and data.get("conversation_id") != self.conversation_id:
            return False
        return True


# ================== Connection Manager ==================
class ConnectionManager:
    def __init__(self):
        self.active: Set[Client] = set()
        self.redis: Optional[Redis] = None
        self.pubsub_task: Optional[asyncio.Task] = None
        self._lock = asyncio.Lock()

    async def start(self):
        self.redis = Redis.from_url(REDIS_URL, decode_responses=True)
        # Tarea única de escucha de Pub/Sub
        self.pubsub_task = asyncio.create_task(self._pubsub_listener())

    async def stop(self):
        # Cancelar listener global
        if self.pubsub_task:
            self.pubsub_task.cancel()
            try:
                await self.pubsub_task
            except asyncio.CancelledError:
                pass
        # Cerrar Redis
        if self.redis:
            await self.redis.close()
            self.redis = None
        # Cerrar websockets restantes
        for client in list(self.active):
            await self._safe_disconnect(client)

    async def connect(
        self,
        websocket: WebSocket,
        account_id: Optional[int],
        conversation_id: Optional[int],
        mps: int,
    ) -> Client:
        await websocket.accept()
        mps = max(1, min(MAX_MPS, mps or DEFAULT_MPS))
        client = Client(
            websocket=websocket,
            account_id=account_id,
            conversation_id=conversation_id,
            mps=mps,
        )
        async with self._lock:
            self.active.add(client)
        # Tarea de envío con rate limit por conexión
        client.sender_task = asyncio.create_task(self._sender_loop(client))
        return client

    async def _safe_disconnect(self, client: Client):
        async with self._lock:
            if client in self.active:
                self.active.remove(client)
        # Cancelar sender
        if client.sender_task:
            client.sender_task.cancel()
            try:
                await client.sender_task
            except asyncio.CancelledError:
                pass
        # Cerrar WS
        if client.websocket.application_state != WebSocketState.DISCONNECTED:
            try:
                await client.websocket.close()
            except Exception:
                pass

    async def disconnect(self, client: Client):
        await self._safe_disconnect(client)

    async def _sender_loop(self, client: Client):
        """
        Envía hasta client.mps mensajes por segundo.
        Implementa un bucket que se rellena cada 1s.
        """
        tokens = client.mps
        last_refill = asyncio.get_event_loop().time()

        try:
            while True:
                now = asyncio.get_event_loop().time()
                # Relleno de tokens cada segundo
                if now - last_refill >= 1.0:
                    tokens = client.mps
                    last_refill = now

                # Si no hay tokens, espera al siguiente segundo
                if tokens <= 0:
                    await asyncio.sleep(max(0, 1.0 - (now - last_refill)))
                    continue

                # Saca del queue si hay
                try:
                    event_str = await asyncio.wait_for(client.queue.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue

                # Enviar
                try:
                    await client.websocket.send_text(event_str)
                except Exception:
                    # Desconectar si falla
                    await self._safe_disconnect(client)
                    return

                tokens -= 1
        except asyncio.CancelledError:
            # Salida limpia
            return

    async def _pubsub_listener(self):
        """
        Única tarea global que escucha el canal de Redis y enruta a los clientes.
        Espera mensajes JSON con la forma:
          {"event":"message.created",
           "data":{"account_id":..., "conversation_id":..., ...}}
        """
        assert self.redis is not None, "Redis no inicializado"
        pubsub = self.redis.pubsub()
        await pubsub.subscribe(WS_PUBSUB_CHANNEL)
        try:
            async for raw in pubsub.listen():
                if raw is None or raw.get("type") != "message":
                    continue

                msg = raw.get("data")
                # Asegurar JSON válido
                try:
                    event = json.loads(msg)
                    # Adjuntar (por claridad) account_id y conversation_id también al raíz
                    data = event.get("data", {})
                    event.setdefault("account_id", data.get("account_id"))
                    event.setdefault("conversation_id", data.get("conversation_id"))
                    event_str = json.dumps(event, ensure_ascii=False)
                except Exception:
                    # Si no es JSON, lo envolvemos como payload crudo
                    event = {"event": "raw", "data": {"payload": msg}}
                    event_str = json.dumps(event, ensure_ascii=False)

                # Enrutar a los clientes que hagan match
                async with self._lock:
                    for client in list(self.active):
                        try:
                            deliver = True
                            if isinstance(event, dict) and "data" in event:
                                deliver = client.matches(event)
                            if deliver:
                                # No bloquear: queue con backpressure natural
                                await client.queue.put(event_str)
                        except Exception:
                            # Desconectar si hay error al encolar
                            await self._safe_disconnect(client)
        except asyncio.CancelledError:
            # Cierre limpio
            await pubsub.unsubscribe(WS_PUBSUB_CHANNEL)
            await pubsub.close()
            return


manager = ConnectionManager()


# ================== Hooks de ciclo de vida ==================
@app.on_event("startup")
async def on_startup():
    await manager.start()


@app.on_event("shutdown")
async def on_shutdown():
    await manager.stop()


# ================== Salud ==================
@app.get("/")
def hi():
    return {"msg": "socket", "channel": WS_PUBSUB_CHANNEL, "redis": REDIS_URL}


# ================== WebSockets ==================
# Principal (estricto) — usa exactamente /ws
@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    account_id: Optional[int] = Query(default=None),
    conversation_id: Optional[int] = Query(default=None),
    mps: int = Query(default=DEFAULT_MPS, ge=1, le=MAX_MPS),
):
    """
    Conexión WS con filtros y rate limit:
      /ws?account_id=1&conversation_id=2&mps=10
    - Si omites account_id y/o conversation_id ⇒ recibes todos los eventos.
    - mps: mensajes por segundo (1..MAX_MPS).
    """
    client = await manager.connect(websocket, account_id, conversation_id, mps)
    try:
        # Loop de recepción: consume pings o mensajes del cliente si quieres comandos
        while True:
            # p. ej., podrías leer y hacer ping/pong, pero aquí solo mantenemos vivo
            await websocket.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(client)
    except Exception:
        await manager.disconnect(client)


# Relajado — acepta /ws/, /ws/%20, /ws/cualquier/cosa
@router.websocket("/ws/{_rest:path}")
async def websocket_endpoint_relaxed(
    websocket: WebSocket,
    _rest: str,
    account_id: Optional[int] = Query(default=None),
    conversation_id: Optional[int] = Query(default=None),
    mps: int = Query(default=DEFAULT_MPS, ge=1, le=MAX_MPS),
):
    client = await manager.connect(websocket, account_id, conversation_id, mps)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(client)
    except Exception:
        await manager.disconnect(client)


# Registrar router
app.include_router(router)
