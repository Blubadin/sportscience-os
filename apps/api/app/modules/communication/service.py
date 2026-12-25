from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, verify_athlete_access
from app.models import Message, User
from app.modules.communication.schemas import MessageCreateRequest, MessageResponse
from app.modules.communication.ws_manager import ws_manager


async def list_messages(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
) -> list[MessageResponse]:
    await verify_athlete_access(session, current_user, athlete_id, "chat")
    res = await session.execute(
        select(Message)
        .where(Message.athlete_id == athlete_id)
        .order_by(Message.created_at.asc())
        .limit(200)
    )
    messages = list(res.scalars().all())
    if not messages:
        return []

    sender_ids = {m.sender_id for m in messages}
    users = {
        u.id: u
        for u in (
            await session.execute(select(User).where(User.id.in_(sender_ids)))
        )
        .scalars()
        .all()
    }
    return [
        MessageResponse(
            id=m.id,
            organization_id=m.organization_id,
            athlete_id=m.athlete_id,
            sender_id=m.sender_id,
            sender_name=users[m.sender_id].full_name if m.sender_id in users else None,
            sender_role=users[m.sender_id].role if m.sender_id in users else None,
            linked_entity_type=m.linked_entity_type,
            linked_entity_id=m.linked_entity_id,
            body=m.body,
            attachments=m.attachments or [],
            read_at=m.read_at,
            created_at=m.created_at,
        )
        for m in messages
    ]


async def create_message(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    payload: MessageCreateRequest,
    *,
    broadcast: bool = True,
) -> MessageResponse:
    athlete = await verify_athlete_access(session, current_user, athlete_id, "chat")
    msg = Message(
        organization_id=athlete.organization_id,
        athlete_id=athlete.id,
        sender_id=current_user.id,
        linked_entity_type=payload.linked_entity_type,
        linked_entity_id=payload.linked_entity_id,
        body=payload.body.strip(),
        attachments=payload.attachments,
    )
    session.add(msg)
    await session.flush()

    response = MessageResponse(
        id=msg.id,
        organization_id=msg.organization_id,
        athlete_id=msg.athlete_id,
        sender_id=msg.sender_id,
        sender_name=current_user.full_name,
        sender_role=current_user.role,
        linked_entity_type=msg.linked_entity_type,
        linked_entity_id=msg.linked_entity_id,
        body=msg.body,
        attachments=msg.attachments or [],
        read_at=msg.read_at,
        created_at=msg.created_at,
    )

    if broadcast:
        await ws_manager.publish_event(
            session,
            athlete.organization_id,
            "message.created",
            response.model_dump(mode="json"),
        )
    return response
