from datetime import datetime
from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict
from app.schemas.user import UserBasicResponse
from app.schemas.message import MessageResponse

class ConversationCreate(BaseModel):
    is_group: bool = False
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    member_ids: List[UUID]

class ConversationMemberResponse(BaseModel):
    joined_at: datetime
    role: str
    user: UserBasicResponse

    model_config = ConfigDict(from_attributes=True)

class ConversationResponse(BaseModel):
    id: UUID
    is_group: bool
    name: Optional[str]
    created_at: datetime
    members: List[ConversationMemberResponse]
    latest_message: Optional[MessageResponse] = None
    unread_count: int = 0

    model_config = ConfigDict(from_attributes=True)
