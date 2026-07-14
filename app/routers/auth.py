from datetime import datetime, timezone
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Response, Cookie, Header
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import UserRegister, UserLogin, LoginResponse
from app.schemas.user import UserResponse
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# Setup OAuth2 scheme
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

async def get_current_user(
    token: Optional[str] = Depends(oauth2_scheme), 
    db: AsyncSession = Depends(get_db)
) -> User:
    """
    Dependency to authenticate and retrieve the current user from the JWT access token.
    """
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    payload = decode_token(token, is_refresh=False)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user_id_str = payload.get("sub")
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token payload is missing user identity",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    try:
        user_id = UUID(user_id_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID format in token",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
    stmt = select(User).where(User.id == user_id)
    res = await db.execute(stmt)
    user = res.scalars().first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user

@router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
async def register(
    user_in: UserRegister,
    response: Response,
    db: AsyncSession = Depends(get_db)
):
    """
    Registers a new user, hashes their password, stores in DB, and logs them in.
    """

    print("=" * 60)
    print("REGISTER ENDPOINT CALLED")
    print(f"Username: {user_in.username}")
    print(f"Email: {user_in.email}")

    try:
        # Check if username or email already exists
        stmt = select(User).where(
            (User.username == user_in.username) |
            (User.email == user_in.email)
        )

        res = await db.execute(stmt)
        existing_user = res.scalars().first()

        if existing_user:
            print("User already exists.")

            if existing_user.email == user_in.email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email is already registered"
                )

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username is already taken"
            )

        print("Creating new user...")

        hashed_pwd = hash_password(user_in.password)

        user = User(
            username=user_in.username,
            email=user_in.email,
            hashed_password=hashed_pwd
        )

        print("Adding user to session...")
        db.add(user)

        print("Committing transaction...")
        await db.commit()

        print("Refreshing user...")
        await db.refresh(user)

        print("User saved successfully!")
        print(f"User ID: {user.id}")

        # Generate tokens
        access_token = create_access_token(subject=user.id)
        refresh_token = create_refresh_token(subject=user.id)

        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            samesite="lax",
            secure=False,
            max_age=7 * 24 * 3600
        )

        print("Registration completed successfully.")
        print("=" * 60)

        return {
            "access_token": access_token,
            "token_type": "bearer",
            "user": user
        }

    except Exception as e:
        print("=" * 60)
        print("REGISTRATION FAILED")
        print(type(e).__name__)
        print(str(e))
        print("=" * 60)
        raise
# @router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
# async def register(
#     user_in: UserRegister, 
#     response: Response, 
#     db: AsyncSession = Depends(get_db)
# ):
#     """
#     Registers a new user, hashes their password, stores in DB, and logs them in.
#     """
#     # Check if username or email is already registered
#     stmt = select(User).where((User.username == user_in.username) | (User.email == user_in.email))
#     res = await db.execute(stmt)
#     existing_user = res.scalars().first()
#     if existing_user:
#         if existing_user.email == user_in.email:
#             raise HTTPException(
#                 status_code=status.HTTP_400_BAD_REQUEST,
#                 detail="Email is already registered"
#             )
#         else:
#             raise HTTPException(
#                 status_code=status.HTTP_400_BAD_REQUEST,
#                 detail="Username is already taken"
#             )

#     # Create user
#     hashed_pwd = hash_password(user_in.password)
#     user = User(
#         username=user_in.username,
#         email=user_in.email,
#         hashed_password=hashed_pwd
#     )
#     db.add(user)
#     await db.commit()
#     await db.refresh(user)

#     # Generate tokens
#     access_token = create_access_token(subject=user.id)
#     refresh_token = create_refresh_token(subject=user.id)

#     # Set refresh token in HttpOnly cookie
#     response.set_cookie(
#         key="refresh_token",
#         value=refresh_token,
#         httponly=True,
#         samesite="lax",
#         secure=False,  # Set to True in production (requires HTTPS)
#         max_age=7 * 24 * 3600  # 7 days
#     )

#     return {
#         "access_token": access_token,
#         "token_type": "bearer",
#         "user": user
#     }


@router.post("/login", response_model=LoginResponse)
async def login(
    credentials: UserLogin, 
    response: Response, 
    db: AsyncSession = Depends(get_db)
):
    """
    Verifies credentials, issues tokens, and sets refresh token in HttpOnly cookie.
    """
    stmt = select(User).where(User.email == credentials.email)
    res = await db.execute(stmt)
    user = res.scalars().first()

    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Generate tokens
    access_token = create_access_token(subject=user.id)
    refresh_token = create_refresh_token(subject=user.id)

    # Set refresh token in HttpOnly cookie
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=7 * 24 * 3600
    )

    # Update last_seen on login
    user.last_seen = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }


@router.post("/refresh")
async def refresh(
    response: Response,
    refresh_token: Optional[str] = Cookie(None),
    x_refresh_token: Optional[str] = Header(None, alias="X-Refresh-Token"),
    db: AsyncSession = Depends(get_db)
):
    """
    Refreshes the access token using a refresh token from either Cookie or Header fallback.
    """
    # Accept token from Header if Cookie is not available (useful for API testing / cross-origin setups)
    token = refresh_token or x_refresh_token
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token is missing"
        )

    payload = decode_token(token, is_refresh=True)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token"
        )

    user_id_str = payload.get("sub")
    try:
        user_id = UUID(user_id_str)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload"
        )

    stmt = select(User).where(User.id == user_id)
    res = await db.execute(stmt)
    user = res.scalars().first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )

    # Generate new tokens
    access_token = create_access_token(subject=user.id)
    new_refresh_token = create_refresh_token(subject=user.id)

    # Update cookie with new refresh token
    response.set_cookie(
        key="refresh_token",
        value=new_refresh_token,
        httponly=True,
        samesite="lax",
        secure=False,   
        max_age=7 * 24 * 3600
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


@router.post("/logout")
async def logout(response: Response):
    """
    Logs out the user by clearing their HttpOnly refresh token cookie.
    """
    response.delete_cookie(key="refresh_token")
    return {"detail": "Successfully logged out"}
