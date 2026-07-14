from datetime import datetime
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, EmailStr, ConfigDict

class UserBase(BaseModel):
    username: str
    avatar_url: Optional[str] = None

class UserBasicResponse(UserBase):
    id: UUID
    is_online: bool
    last_seen: datetime

    model_config = ConfigDict(from_attributes=True)

class UserResponse(UserBasicResponse):
    email: EmailStr
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class UserUpdate(BaseModel):
    username: Optional[str] = None
    avatar_url: Optional[str] = None
