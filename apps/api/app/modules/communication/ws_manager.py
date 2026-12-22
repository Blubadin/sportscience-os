import asyncio
import json
from collections import defaultdict
from typing import Any
from uuid import UUID

import redis.asyncio as aioredis
from fastapi import WebSocket

from app.core.config import settings


class OrgWebSocketManager:
    """Real-time org-scoped WebSocket hub backed by Redis Pub/Sub (with local fallback)."""

    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._redis: aioredis.Redis | None = None

    def _channel(self, org_id: str) -> str:
        return f"sportscience:org:{org_id}:events"

    async def connect(self, org_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[org_id].add(websocket)

    def disconnect(self, org_id: str, websocket: WebSocket) -> None:
        if org_id in self._connections:
            self._connections[org_id].discard(websocket)
            if not self._connections[org_id]:
                del self._connections[org_id]

    async def _broadcast_local(self, org_id: str, message_text: str) -> None:
        stale: list[WebSocket] = []
        for ws in list(self._connections.get(org_id, set())):
            try:
                await ws.send_text(message_text)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(org_id, ws)

    async def publish_event(
        self,
        organization_id: UUID | str,
        event_type: str,
        payload: dict[str, Any],
    ) -> None:
        org_key = str(organization_id)
        message_text = json.dumps(
            {"type": event_type, "organization_id": org_key, "payload": payload},
            default=str,
            ensure_ascii=False,
        )
        # Always fan out to local sockets immediately
        await self._broadcast_local(org_key, message_text)
        # Also publish to Redis Pub/Sub for multi-worker deployments
        try:
            if self._redis is None:
                self._redis = aioredis.from_url(settings.redis_url, decode_responses=True)
            await self._redis.publish(self._channel(org_key), message_text)
        except Exception:
            # Do not break API transactions if Redis is temporarily unavailable
            pass

    async def close(self) -> None:
        if self._redis is not None:
            try:
                await self._redis.aclose()
            except Exception:
                pass
            self._redis = None

    async def run_ping_loop(self, websocket: WebSocket) -> None:
        try:
            while True:
                data = await websocket.receive_text()
                if data == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
        except asyncio.CancelledError:
            raise
        except Exception:
            return


ws_manager = OrgWebSocketManager()
