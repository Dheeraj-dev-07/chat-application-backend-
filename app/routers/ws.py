import json
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.db.session import AsyncSessionLocal
from app.core.security import decode_token
from app.websocket.manager import manager
from app.models.user import User
from app.models.conversation import ConversationMember
from app.models.message import Message
from app.schemas.message import MessageResponse

router = APIRouter(tags=["websockets"])

@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: Optional[str] = None
):
    """
    WebSocket endpoint handling real-time chat, typing events, and presence updates.
    Verifies JWT token upon connection request.
    Uses discrete scoped sessions inside the loop to avoid connection leaks.
    """
    # Try getting token from query parameters if not supplied directly
    if not token:
        token = websocket.query_params.get("token")

    if not token:
        await websocket.close(code=4001, reason="Missing authentication token")
        return

    # Verify access token
    payload = decode_token(token, is_refresh=False)
    if not payload:
        await websocket.close(code=4002, reason="Invalid or expired token")
        return

    user_id_str = payload.get("sub")
    try:
        user_id = UUID(user_id_str)
    except (ValueError, TypeError):
        await websocket.close(code=4003, reason="Invalid token payload identity")
        return

    # Perform connection handshake and verify user existence with a brief session
    async with AsyncSessionLocal() as db:
        stmt = select(User).where(User.id == user_id)
        res = await db.execute(stmt)
        user = res.scalars().first()
        if not user:
            await websocket.close(code=4004, reason="User does not exist")
            return
        
        # Connect socket and broadcast online presence
        await manager.connect(user_id, websocket, db)

    try:
        while True:
            # Continuous receive loop
            raw_data = await websocket.receive_text()
            try:
                event = json.loads(raw_data)
            except json.JSONDecodeError:
                continue

            event_type = event.get("type")

            if event_type == "send_message":
                conv_id_str = event.get("conversation_id")
                content = event.get("content")
                
                if not conv_id_str or not content or not content.strip():
                    continue

                try:
                    conv_id = UUID(conv_id_str)
                except ValueError:
                    continue

                # Open a brief session to write message and find conversation members
                async with AsyncSessionLocal() as db:
                    # Verify user is a member of the conversation
                    stmt_member = select(ConversationMember).where(
                        ConversationMember.conversation_id == conv_id,
                        ConversationMember.user_id == user_id
                    )
                    member_res = await db.execute(stmt_member)
                    if not member_res.scalars().first():
                        continue  # Not a member, ignore event

                    # Create and persist message
                    message = Message(
                        conversation_id=conv_id,
                        sender_id=user_id,
                        content=content.strip()
                    )
                    db.add(message)
                    await db.commit()
                    
                    # Reload with reads preloaded for schema serialization
                    stmt_reload = (
                        select(Message)
                        .where(Message.id == message.id)
                        .options(selectinload(Message.reads))
                    )
                    res_reload = await db.execute(stmt_reload)
                    message = res_reload.scalars().one()

                    # Serialize message response
                    msg_resp = MessageResponse.model_validate(message)
                    payload = {
                        "type": "new_message",
                        "message": {
                            "id": str(msg_resp.id),
                            "conversation_id": str(msg_resp.conversation_id),
                            "sender_id": str(msg_resp.sender_id),
                            "content": msg_resp.content,
                            "created_at": msg_resp.created_at.isoformat(),
                            "edited_at": msg_resp.edited_at.isoformat() if msg_resp.edited_at else None,
                            "read_by": [str(uid) for uid in msg_resp.read_by]
                        }
                    }

                    # Broadcast message payload
                    await manager.broadcast_to_conversation(conv_id, payload, db)

            elif event_type == "typing":
                conv_id_str = event.get("conversation_id")
                is_typing = event.get("is_typing", False)
                
                if not conv_id_str:
                    continue

                try:
                    conv_id = UUID(conv_id_str)
                except ValueError:
                    continue

                # Broadcast typing indicator to conversation members
                async with AsyncSessionLocal() as db:
                    await manager.broadcast_typing(conv_id, user_id, is_typing, db)

    except WebSocketDisconnect:
        # Clean up connection and broadcast offline status
        async with AsyncSessionLocal() as db:
            await manager.disconnect(user_id, websocket, db)
