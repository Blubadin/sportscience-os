import asyncio
import json
from collections import defaultdict
from typing import Any
from uuid import UUID

import redis.asyncio as aioredis
from fastapi import HTTPException, WebSocket
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.rbac import AccessScope, CurrentUser, verify_athlete_access
from app.models import User

# Scope a viewer needs on the event's athlete, matching the REST endpoint that serves the
# same data. An event type missing here raises instead of being sent to the whole org.
EVENT_SCOPES: dict[str, AccessScope] = {
    "message.created": "chat",
    "food_log.ai_processed": "detailed_food_logs",
    "food_log.status_changed": "detailed_food_logs",
    "food_log.review_ready": "detailed_food_logs",
    "plan.published": "meal_plan",
    "streak.updated": "profile_core",
    "streak.nudge": "profile_core",
    "attention.alert_created": "nutrition_summary",
}


class OrgWebSocketManager:
    """Real-time WebSocket hub that delivers each event only to users allowed to see it."""

    def __init__(self) -> None:
        self._connections: dict[str, dict[WebSocket, UUID]] = defaultdict(dict)
        self._redis: aioredis.Redis | None = None

    def _channel(self, org_id: str) -> str:
        return f"sportscience:org:{org_id}:events"

    async def connect(self, org_id: str, websocket: WebSocket, user_id: UUID) -> None:
        await websocket.accept()
        self._connections[org_id][websocket] = user_id

    def disconnect(self, org_id: str, websocket: WebSocket) -> None:
        if org_id in self._connections:
            self._connections[org_id].pop(websocket, None)
            if not self._connections[org_id]:
                del self._connections[org_id]

    async def _allowed_user_ids(
        self,
        session: AsyncSession,
        candidate_ids: set[UUID],
        athlete_id: UUID,
        scope: AccessScope,
    ) -> set[UUID]:
        """Check access per event, so revoked consent or assignment applies immediately."""
        users = (
            await session.execute(
                select(User).where(User.id.in_(candidate_ids), User.is_active.is_(True))
            )
        ).scalars()
        allowed: set[UUID] = set()
        for user in users.all():
            viewer = CurrentUser(
                id=user.id,
                organization_id=user.organization_id,
                email=user.email,
                full_name=user.full_name,
                role=user.role,
            )
            try:
                await verify_athlete_access(session, viewer, athlete_id, scope)
            except HTTPException:
                continue
            allowed.add(user.id)
        return allowed

    async def _send_local(self, org_id: str, allowed: set[UUID], message_text: str) -> None:
        stale: list[WebSocket] = []
        for ws, user_id in list(self._connections.get(org_id, {}).items()):
            if user_id not in allowed:
                continue
            try:
                await ws.send_text(message_text)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(org_id, ws)

    async def publish_event(
        self,
        session: AsyncSession,
        organization_id: UUID | str,
        event_type: str,
        payload: dict[str, Any],
        *,
        recipient_user_id: UUID | None = None,
    ) -> None:
        """Publish an event about payload["athlete_id"].

        `recipient_user_id` narrows delivery to one user, who still needs the event's scope.
        """
        scope = EVENT_SCOPES[event_type]
        athlete_id = UUID(str(payload["athlete_id"]))
        org_key = str(organization_id)
        message_text = json.dumps(
            {"type": event_type, "organization_id": org_key, "payload": payload},
            default=str,
            ensure_ascii=False,
        )
        candidates = set(self._connections.get(org_key, {}).values())
        if recipient_user_id is not None:
            candidates &= {recipient_user_id}
        if candidates:
            allowed = await self._allowed_user_ids(session, candidates, athlete_id, scope)
            await self._send_local(org_key, allowed, message_text)
        # Also publish to Redis Pub/Sub for multi-worker deployments. The channel carries every
        # event of the org: a future subscriber must apply the same access check before sending.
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
