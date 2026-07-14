from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, exists
from sqlalchemy.orm import selectinload, aliased
from app.db.session import get_db
from app.models.user import User
from app.models.conversation import Conversation, ConversationMember
from app.models.message import Message, MessageRead
from app.schemas.conversation import ConversationCreate, ConversationResponse, ConversationMemberResponse
from app.routers.auth import get_current_user

router = APIRouter(prefix="/conversations", tags=["conversations"])

@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    conv_in: ConversationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Creates a new conversation.
    If is_group is False, we check if a 1:1 conversation already exists between the two users
    and return that one instead of creating a duplicate.
    """
    # Filter out current user from input member IDs to avoid duplication,
    # then insert current user to ensure they are always in the conversation
    other_member_ids = list(set([uid for uid in conv_in.member_ids if uid != current_user.id]))
    
    if not conv_in.is_group:
        # A 1:1 conversation must have exactly 1 other member
        if len(other_member_ids) != 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A 1:1 conversation must have exactly one other member"
            )
        
        other_user_id = other_member_ids[0]
        
        # Verify the other user exists
        stmt_verify = select(User).where(User.id == other_user_id)
        res_verify = await db.execute(stmt_verify)
        if not res_verify.scalars().first():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Other member user not found"
            )

        # Check if 1:1 conversation already exists
        cm1 = aliased(ConversationMember)
        cm2 = aliased(ConversationMember)
        stmt_exists = (
            select(Conversation)
            .join(cm1, Conversation.id == cm1.conversation_id)
            .join(cm2, Conversation.id == cm2.conversation_id)
            .where(Conversation.is_group == False)
            .where(cm1.user_id == current_user.id)
            .where(cm2.user_id == other_user_id)
            .options(
                selectinload(Conversation.members).selectinload(ConversationMember.user),
                selectinload(Conversation.messages)
            )
        )
        res_exists = await db.execute(stmt_exists)
        existing_conv = res_exists.scalars().first()
        
        if existing_conv:
            # Calculate unread count and latest message for existing conversation
            return await build_conversation_response(existing_conv, current_user, db)

    else:
        # Group chat name validation
        if not conv_in.name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Group name is required for group chats"
            )
        
        # Verify all group members exist
        if other_member_ids:
            stmt_verify_all = select(func.count(User.id)).where(User.id.in_(other_member_ids))
            count_res = await db.scalar(stmt_verify_all)
            if count_res != len(other_member_ids):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="One or more specified group members do not exist"
                )

    # Create new conversation
    conversation = Conversation(
        is_group=conv_in.is_group,
        name=conv_in.name if conv_in.is_group else None
    )
    db.add(conversation)
    await db.flush() # Flush to populate conversation.id

    # Create membership records
    # Current user is admin if group, else regular member
    creator_role = "admin" if conv_in.is_group else "member"
    creator_member = ConversationMember(
        conversation_id=conversation.id,
        user_id=current_user.id,
        role=creator_role
    )
    db.add(creator_member)

    # Other members are regular members
    for uid in other_member_ids:
        member = ConversationMember(
            conversation_id=conversation.id,
            user_id=uid,
            role="member"
        )
        db.add(member)

    await db.commit()
    
    # Reload conversation with relationships loaded
    stmt_reload = (
        select(Conversation)
        .where(Conversation.id == conversation.id)
        .options(
            selectinload(Conversation.members).selectinload(ConversationMember.user),
            selectinload(Conversation.messages)
        )
    )
    res_reload = await db.execute(stmt_reload)
    conversation = res_reload.scalars().one()

    return await build_conversation_response(conversation, current_user, db)


@router.get("", response_model=List[ConversationResponse])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Lists all conversations the current user is a member of.
    """
    # Fetch conversation ids the user is in
    stmt_user_convs = select(ConversationMember.conversation_id).where(ConversationMember.user_id == current_user.id)
    res_user_convs = await db.execute(stmt_user_convs)
    conv_ids = [row[0] for row in res_user_convs.all()]

    if not conv_ids:
        return []

    # Load conversations with members and users pre-loaded
    stmt_convs = (
        select(Conversation)
        .where(Conversation.id.in_(conv_ids))
        .options(
            selectinload(Conversation.members).selectinload(ConversationMember.user)
        )
        .order_by(Conversation.created_at.desc())
    )
    res_convs = await db.execute(stmt_convs)
    conversations = res_convs.scalars().all()

    responses = []
    for conv in conversations:
        resp = await build_conversation_response(conv, current_user, db)
        responses.append(resp)

    # Sort conversations by latest message timestamp (or creation timestamp if empty)
    responses.sort(
        key=lambda c: c.latest_message.created_at if c.latest_message else c.created_at, 
        reverse=True
    )
    
    return responses


@router.get("/{conversation_id}/members", response_model=List[ConversationMemberResponse])
async def list_members(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Lists members of a conversation. Requires current user to be a member of the conversation.
    """
    # Check membership
    stmt_membership = select(ConversationMember).where(
        ConversationMember.conversation_id == conversation_id,
        ConversationMember.user_id == current_user.id
    )
    membership_res = await db.execute(stmt_membership)
    if not membership_res.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation"
        )

    stmt_members = (
        select(ConversationMember)
        .where(ConversationMember.conversation_id == conversation_id)
        .options(selectinload(ConversationMember.user))
    )
    res_members = await db.execute(stmt_members)
    return res_members.scalars().all()


async def build_conversation_response(
    conversation: Conversation, 
    current_user: User, 
    db: AsyncSession
) -> ConversationResponse:
    """
    Helper to calculate unread counts, latest message, and format conversation responses.
    """
    # Get latest message
    stmt_latest = (
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .options(selectinload(Message.reads))
        .order_by(Message.created_at.desc())
        .limit(1)
    )
    res_latest = await db.execute(stmt_latest)
    latest_msg = res_latest.scalars().first()

    # Calculate unread count (messages NOT sent by current user, AND not in message_reads for current user)
    unread_stmt = (
        select(func.count(Message.id))
        .where(Message.conversation_id == conversation.id)
        .where(Message.sender_id != current_user.id)
        .where(~exists().where(and_(
            MessageRead.message_id == Message.id,
            MessageRead.user_id == current_user.id
        )))
    )
    unread_count = await db.scalar(unread_stmt)

    # Dynamic naming for 1:1 direct messages
    name = conversation.name
    if not conversation.is_group:
        # Find the other member in the conversation
        other_members = [m for m in conversation.members if m.user_id != current_user.id]
        if other_members:
            name = other_members[0].user.username
        else:
            name = "Saved Messages" # Fallback if user is chatting with themselves

    return ConversationResponse(
        id=conversation.id,
        is_group=conversation.is_group,
        name=name,
        created_at=conversation.created_at,
        members=conversation.members,
        latest_message=latest_msg,
        unread_count=unread_count
    )
