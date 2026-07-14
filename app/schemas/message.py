from datetime import datetime
from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, model_validator

class MessageCreate(BaseModel):
    content: str

class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    sender_id: UUID
    content: str
    created_at: datetime
    edited_at: Optional[datetime] = None
    read_by: List[UUID] = []

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="before")
    @classmethod
    def populate_read_by(cls, data: any) -> any:
        # If the input is a dictionary
        if isinstance(data, dict):
            if "read_by" not in data and "reads" in data:
                reads = data["reads"]
                data["read_by"] = [
                    r.user_id if hasattr(r, "user_id") else r.get("user_id") 
                    for r in reads if r is not None
                ]
            return data
        
        # If the input is a SQLAlchemy ORM model
        if hasattr(data, "reads"):
            reads_list = getattr(data, "reads")
            return {
                "id": data.id,
                "conversation_id": data.conversation_id,
                "sender_id": data.sender_id,
                "content": data.content,
                "created_at": data.created_at,
                "edited_at": data.edited_at,
                "read_by": [r.user_id for r in reads_list] if reads_list else []
            }
        return data

class MessageReadSchema(BaseModel):
    message_id: UUID
    user_id: UUID
    read_at: datetime

    model_config = ConfigDict(from_attributes=True)
