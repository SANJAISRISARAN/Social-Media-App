"""Authentication and Users REST API endpoints."""

from __future__ import annotations

from typing import Optional

import aiosqlite
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.security import HTTPAuthorizationCredentials

from backend.auth import (
    async_revoke_token,
    bearer_scheme,
    create_access_token,
    get_current_user,
    hash_password,
    save_uploaded_image,
)
from backend.database import get_async_db
from backend.decorators import admin_required, login_required
from backend.models import User, utc_now_iso
from backend.schemas import (
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserRoleUpdateRequest,
    UserUpdateRequest,
)
from backend.services.async_service import fetch_user_profile_concurrently

router = APIRouter(prefix="/api", tags=["Auth & Users"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register_user(payload: UserRegisterRequest) -> TokenResponse:
    """Register a new user account and return an access token."""
    username = payload.username.strip()
    email = payload.email.strip().lower()
    password_hash = hash_password(payload.password)
    created_at = utc_now_iso()

    async with get_async_db() as db:
        # Check uniqueness
        existing = await db.execute(
            "SELECT user_id FROM users WHERE username = ? OR email = ?",
            (username, email),
        )
        if await existing.fetchone() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username or email is already registered.",
            )

        # First registered user becomes admin automatically; subsequent users get 'user'
        count_cur = await db.execute("SELECT COUNT(*) AS cnt FROM users")
        count_row = await count_cur.fetchone()
        user_count = int(count_row["cnt"]) if count_row is not None else 0
        role = "admin" if user_count == 0 else "user"

        # Validate via OOP User class before inserting
        user_obj = User(
            user_id=None,
            username=username,
            email=email,
            password_hash=password_hash,
            bio=payload.bio,
            role=role,
            is_active=True,
            created_at=created_at,
        )

        try:
            cursor = await db.execute(
                """
                INSERT INTO users (username, email, password_hash, profile_picture, bio, role, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_obj.username,
                    user_obj.email,
                    user_obj.password_hash,
                    user_obj.profile_picture,
                    user_obj.bio,
                    user_obj.role,
                    1,
                    user_obj.created_at,
                ),
            )
            await db.commit()
        except aiosqlite.IntegrityError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username or email is already registered.",
            ) from exc
        if cursor.lastrowid is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create user record.",
            )
        user_obj.user_id = cursor.lastrowid

    token = create_access_token(user_obj)
    return TokenResponse(
        access_token=token,
        user=user_obj.to_dict(include_private=True),
    )


@router.post("/login", response_model=TokenResponse)
async def login_user(payload: UserLoginRequest) -> TokenResponse:
    """Authenticate an existing user by username or email."""
    identifier = payload.username_or_email.strip()

    async with get_async_db() as db:
        cursor = await db.execute(
            "SELECT * FROM users WHERE username = ? OR email = ?",
            (identifier, identifier.lower()),
        )
        row = await cursor.fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )

    user = User.from_row(row)
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )
    if not user.verify_password(payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )

    token = create_access_token(user)
    return TokenResponse(
        access_token=token,
        user=user.to_dict(include_private=True),
    )


@router.post("/logout")
@login_required
async def logout_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Invalidate the caller's active JWT session."""
    if credentials and credentials.credentials:
        await async_revoke_token(credentials.credentials)
    return {"message": f"User '{current_user.username}' logged out successfully."}


@router.get("/me")
@login_required
async def get_me(current_user: User = Depends(get_current_user)) -> dict:
    """Return the currently authenticated user's profile."""
    return current_user.to_dict(include_private=True)


@router.get("/users")
@login_required
async def list_users(
    search: str = Query(default="", max_length=64),
    current_user: User = Depends(get_current_user),
) -> dict:
    """List all registered users, optionally filtered by username or bio."""
    query_term = f"%{search.strip()}%"
    async with get_async_db() as db:
        if search.strip():
            cursor = await db.execute(
                """
                SELECT u.*,
                       (SELECT COUNT(*) FROM posts p WHERE p.user_id = u.user_id) AS post_count
                FROM users u
                WHERE u.username LIKE ? OR u.bio LIKE ?
                ORDER BY u.username ASC
                """,
                (query_term, query_term),
            )
        else:
            cursor = await db.execute(
                """
                SELECT u.*,
                       (SELECT COUNT(*) FROM posts p WHERE p.user_id = u.user_id) AS post_count
                FROM users u
                ORDER BY u.username ASC
                """
            )
        rows = await cursor.fetchall()

    users_list = []
    for row in rows:
        user_dict = User.from_row(row).to_dict(
            include_private=(row["user_id"] == current_user.user_id or current_user.is_admin())
        )
        user_dict["post_count"] = row["post_count"]
        users_list.append(user_dict)

    return {"users": users_list, "total": len(users_list)}


@router.get("/users/{user_id}")
@login_required
async def get_user_profile(
    user_id: int,
    page: int = Query(default=1, ge=1),
    batch_size: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Concurrently fetch user details, statistics, and paginated posts."""
    if current_user.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user session.",
        )
    profile_data = await fetch_user_profile_concurrently(
        viewer_id=current_user.user_id,
        target_user_id=user_id,
        page=page,
        batch_size=batch_size,
    )
    if profile_data["user"] is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    return profile_data


@router.put("/users/{user_id}")
@login_required
async def update_user_profile(
    user_id: int,
    payload: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Update profile information (own account or admin)."""
    if not current_user.can_modify_resource(user_id, any_permission="user:manage"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only update your own profile.",
        )

    async with get_async_db() as db:
        cursor = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )

        target_user = User.from_row(row)
        try:
            if payload.username is not None:
                target_user.username = payload.username
            if payload.email is not None:
                target_user.email = payload.email
            if payload.bio is not None:
                target_user.bio = payload.bio
            if payload.profile_picture is not None:
                pic = payload.profile_picture.strip()
                if pic and (not pic.startswith("/uploads/profiles/") or ".." in pic):
                    raise ValueError("Invalid profile picture path.")
                target_user.profile_picture = pic
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        conflict = await db.execute(
            "SELECT user_id FROM users WHERE (username = ? OR email = ?) AND user_id != ?",
            (target_user.username, target_user.email, user_id),
        )
        if await conflict.fetchone() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username or email already in use by another user.",
            )

        await db.execute(
            """
            UPDATE users
            SET username = ?, email = ?, bio = ?, profile_picture = ?
            WHERE user_id = ?
            """,
            (
                target_user.username,
                target_user.email,
                target_user.bio,
                target_user.profile_picture,
                user_id,
            ),
        )
        await db.commit()

    return {"user": target_user.to_dict(include_private=True)}


@router.post("/users/{user_id}/avatar")
@login_required
async def upload_user_avatar(
    user_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Upload and assign a profile picture for the user."""
    if not current_user.can_modify_resource(user_id, any_permission="user:manage"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only update your own profile picture.",
        )

    image_url = await save_uploaded_image(file, subdir="profiles")
    async with get_async_db() as db:
        cursor = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )
        await db.execute(
            "UPDATE users SET profile_picture = ? WHERE user_id = ?",
            (image_url, user_id),
        )
        await db.commit()
        updated_cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        updated_row = await updated_cur.fetchone()

    if updated_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    updated_user = User.from_row(updated_row)
    return {
        "profile_picture": image_url,
        "user": updated_user.to_dict(include_private=True),
    }


@router.put("/users/{user_id}/role")
@admin_required
async def update_user_role(
    user_id: int,
    payload: UserRoleUpdateRequest,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Admin-only endpoint to change a user's RBAC role."""
    async with get_async_db() as db:
        cursor = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )
        target = User.from_row(row)
        target.role = payload.role
        await db.execute(
            "UPDATE users SET role = ? WHERE user_id = ?",
            (target.role, user_id),
        )
        await db.commit()

    return {"user": target.to_dict(include_private=True)}
