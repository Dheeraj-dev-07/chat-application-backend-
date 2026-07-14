from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, exists
from sqlalchemy.orm import selectinload
from app.db.session import get_db
from app.models.user import User
from app.models.conversation import ConversationMember
from app.models.message import Message, MessageRead
from app.schemas.message import MessageResponse
from app.routers.auth import get_current_user
from app.websocket.manager import manager

router = APIRouter(prefix="/conversations", tags=["messages"])

@router.get("/{conversation_id}/messages", response_model=List[MessageResponse])
async def get_messages(
    conversation_id: UUID,
    limit: int = Query(50, ge=1, le=100),
    cursor: Optional[str] = Query(None, description="ISO format datetime cursor of the oldest message currently on client"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns a list of paginated messages in a conversation, ordered by creation date descending.
    Verifies that the user is a member of the conversation.
    Supports cursor pagination via `cursor` (created_at datetime).
    """
    # Verify current user is a member of this conversation
    stmt_member = select(ConversationMember).where(
        ConversationMember.conversation_id == conversation_id,
        ConversationMember.user_id == current_user.id
    )
    member_res = await db.execute(stmt_member)
    if not member_res.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation"
        )

    # Base query for messages
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .options(selectinload(Message.reads))
        .order_by(Message.created_at.desc())
        .limit(limit)
    )

    # If cursor is supplied, paginate using created_at timestamp
    if cursor:
        try:
            cursor_dt = datetime.fromisoformat(cursor.replace("Z", "+00:00"))
            stmt = stmt.where(Message.created_at < cursor_dt)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid cursor format. Must be ISO 8601 datetime."
            )

    res = await db.execute(stmt)
    messages = res.scalars().all()
    
    # Return messages (Pydantic validator will convert reads list to read_by user UUIDs)
    return messages


@router.post("/{conversation_id}/read", status_code=status.HTTP_200_OK)
async def mark_as_read(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Marks all messages in a conversation as read by the current user.
    Creates entries in the message_reads table and broadcasts the read receipt over WebSocket.
    """
    # Verify current user is a member of this conversation
    stmt_member = select(ConversationMember).where(
        ConversationMember.conversation_id == conversation_id,
        ConversationMember.user_id == current_user.id
    )
    member_res = await db.execute(stmt_member)
    if not member_res.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation"
        )

    # Find messages in this conversation that:
    # 1. Are not sent by the current user
    # 2. Have not already been read by the current user
    stmt_unread = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .where(Message.sender_id != current_user.id)
        .where(~exists().where(and_(
            MessageRead.message_id == Message.id,
            MessageRead.user_id == current_user.id
        )))
    )
    res_unread = await db.execute(stmt_unread)
    unread_messages = res_unread.scalars().all()

    now = datetime.now(timezone.utc)
    read_entries = []
    
    for msg in unread_messages:
        read_entry = MessageRead(
            message_id=msg.id,
            user_id=current_user.id,
            read_at=now
        )
        db.add(read_entry)
        read_entries.append(msg.id)

    if read_entries:
        await db.commit()
        
        # Broadcast the messages_read update to all conversation members
        read_event = {
            "type": "messages_read",
            "conversation_id": str(conversation_id),
            "user_id": str(current_user.id),
            "read_at": now.isoformat(),
            "message_ids": [str(mid) for mid in read_entries]
        }
        await manager.broadcast_to_conversation(conversation_id, read_event, db)

    return {"detail": f"Successfully marked {len(read_entries)} messages as read"}
