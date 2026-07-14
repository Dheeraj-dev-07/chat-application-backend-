from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.session import get_db
from app.models.user import User
from app.schemas.user import UserResponse, UserBasicResponse, UserUpdate
from app.routers.auth import get_current_user

router = APIRouter(prefix="/users", tags=["users"])

@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """
    Returns the profile information of the currently authenticated user.
    """
    return current_user


@router.put("/me", response_model=UserResponse)
async def update_profile(
    profile_data: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Updates the username and/or avatar URL of the current user.
    Checks that the username is not already claimed by someone else.
    """
    if profile_data.username is not None and profile_data.username != current_user.username:
        # Check if username is already taken
        stmt = select(User).where(User.username == profile_data.username)
        res = await db.execute(stmt)
        if res.scalars().first():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username is already taken"
            )
        current_user.username = profile_data.username

    if profile_data.avatar_url is not None:
        current_user.avatar_url = profile_data.avatar_url

    await db.commit()
    await db.refresh(current_user)
    return current_user


@router.get("", response_model=List[UserBasicResponse])
async def search_users(
    q: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Searches for users by username (case-insensitive). Excludes the currently logged-in user.
    Returns basic user profiles for start-chat search capabilities.
    """
    stmt = select(User).where(User.id != current_user.id)
    if q:
        stmt = stmt.where(User.username.ilike(f"%{q}%"))
    
    # Order by username alphabetically
    stmt = stmt.order_by(User.username.asc())
    
    res = await db.execute(stmt)
    return res.scalars().all()
