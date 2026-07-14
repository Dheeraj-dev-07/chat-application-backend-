import json
from typing import Dict, List
from uuid import UUID
from datetime import datetime, timezone
from fastapi import WebSocket
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.user import User
from app.models.conversation import ConversationMember

class ConnectionManager:
    def __init__(self):
        # Maps user_id to a list of active WebSocket connections
        self.active_connections: Dict[UUID, List[WebSocket]] = {}

    async def connect(self, user_id: UUID, websocket: WebSocket, db: AsyncSession):
        """
        Accepts connection, registers the socket, updates the user's presence in the database,
        and broadcasts their online status to conversation members.
        """
        await websocket.accept()
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        self.active_connections[user_id].append(websocket)
        
        # Mark user as online in DB
        now = datetime.now(timezone.utc)
        await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(is_online=True, last_seen=now)
        )
        await db.commit()
        
        # Broadcast presence update to contact list
        await self.broadcast_presence(user_id, is_online=True, last_seen=now, db=db)

    async def disconnect(self, user_id: UUID, websocket: WebSocket, db: AsyncSession):
        """
        Unregisters the socket. If it was the user's last active socket, sets them offline in DB
        and broadcasts the presence update.
        """
        if user_id in self.active_connections:
            if websocket in self.active_connections[user_id]:
                self.active_connections[user_id].remove(websocket)
            
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]
                
                # Mark user as offline in DB
                now = datetime.now(timezone.utc)
                await db.execute(
                    update(User)
                    .where(User.id == user_id)
                    .values(is_online=False, last_seen=now)
                )
                await db.commit()
                
                # Broadcast presence update to contact list
                await self.broadcast_presence(user_id, is_online=False, last_seen=now, db=db)

    async def send_personal_message(self, user_id: UUID, message_data: dict):
        """
        Sends a JSON payload to all active sockets belonging to a specific user.
        """
        connections = self.active_connections.get(user_id, [])
        for connection in connections:
            try:
                await connection.send_json(message_data)
            except Exception:
                # Connection may be closed, disconnect callback will clean it up
                pass

    async def broadcast_to_conversation(self, conversation_id: UUID, message_data: dict, db: AsyncSession):
        """
        Sends a message to all online members of a specific conversation.
        """
        # Find all members of the conversation
        stmt = select(ConversationMember.user_id).where(ConversationMember.conversation_id == conversation_id)
        result = await db.execute(stmt)
        member_ids = [row[0] for row in result.all()]
        
        for member_id in member_ids:
            if member_id in self.active_connections:
                await self.send_personal_message(member_id, message_data)

    async def broadcast_typing(self, conversation_id: UUID, user_id: UUID, is_typing: bool, db: AsyncSession):
        """
        Broadcasts typing status of a user in a conversation to all other members.
        """
        typing_payload = {
            "type": "typing",
            "conversation_id": str(conversation_id),
            "user_id": str(user_id),
            "is_typing": is_typing
        }
        # Find all members of the conversation EXCEPT the typing user
        stmt = select(ConversationMember.user_id).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.user_id != user_id
        )
        result = await db.execute(stmt)
        member_ids = [row[0] for row in result.all()]
        
        for member_id in member_ids:
            if member_id in self.active_connections:
                await self.send_personal_message(member_id, typing_payload)

    async def broadcast_presence(self, user_id: UUID, is_online: bool, last_seen: datetime, db: AsyncSession):
        """
        Broadcasts the online/offline status of a user to all other users with whom they share a conversation.
        """
        # Find all conversations this user belongs to
        user_convs_stmt = select(ConversationMember.conversation_id).where(ConversationMember.user_id == user_id)
        convs_res = await db.execute(user_convs_stmt)
        conv_ids = [row[0] for row in convs_res.all()]
        
        if not conv_ids:
            return
            
        # Find all unique members of those conversations (excluding this user)
        members_stmt = (
            select(ConversationMember.user_id)
            .where(ConversationMember.conversation_id.in_(conv_ids))
            .where(ConversationMember.user_id != user_id)
            .distinct()
        )
        members_res = await db.execute(members_stmt)
        recipient_ids = [row[0] for row in members_res.all()]
        
        presence_payload = {
            "type": "presence",
            "user_id": str(user_id),
            "is_online": is_online,
            "last_seen": last_seen.isoformat(),
        }
        
        for recipient_id in recipient_ids:
            if recipient_id in self.active_connections:
                await self.send_personal_message(recipient_id, presence_payload)

manager = ConnectionManager()
