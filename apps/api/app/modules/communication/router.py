from uuid import UUID

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_current_user, get_tenant_db
from app.core.security import decode_token
from app.modules.communication import service
from app.modules.communication.schemas import MessageCreateRequest, MessageResponse
from app.modules.communication.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1", tags=["Communication"])


@router.get(
    "/athletes/{athlete_id}/messages",
    response_model=list[MessageResponse],
)
async def get_messages(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[MessageResponse]:
    return await service.list_messages(session, current_user, athlete_id)


@router.post(
    "/athletes/{athlete_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_message(
    athlete_id: UUID,
    payload: MessageCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> MessageResponse:
    return await service.create_message(session, current_user, athlete_id, payload)


@router.websocket("/ws/organizations/{org_id}/events")
async def organization_events_ws(
    websocket: WebSocket,
    org_id: UUID,
    token: str | None = Query(default=None),
) -> None:
    if not token:
        await websocket.close(code=4401, reason="Missing token")
        return
    try:
        payload = decode_token(token, expected_type="access")
        token_org_id = UUID(payload["org_id"])
        user_id = UUID(payload["sub"])
    except (ValueError, KeyError):
        await websocket.close(code=4401, reason="Invalid token")
        return

    if token_org_id != org_id:
        await websocket.close(code=4403, reason="Organization mismatch")
        return

    org_key = str(org_id)
    await ws_manager.connect(org_key, websocket, user_id)
    try:
        await ws_manager.run_ping_loop(websocket)
    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect(org_key, websocket)
