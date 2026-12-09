"""Authentication, JWT session handling, password hashing, and upload helpers."""

from __future__ import annotations

import io
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, UploadFile, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from PIL import Image, UnidentifiedImageError

from backend.config import settings
from backend.database import get_async_db
from backend.models import User

bearer_scheme = HTTPBearer(auto_error=False)

# In-memory token revocation store (cleared on restart; valid within token lifetime)
_REVOKED_TOKENS: set[str] = set()


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password securely with bcrypt."""
    if not plain_password or len(plain_password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    encoded = plain_password.encode("utf-8")
    if len(encoded) > 72:
        raise ValueError("Password cannot exceed 72 bytes.")
    hashed = bcrypt.hashpw(encoded, bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against its bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    encoded = plain_password.encode("utf-8")
    if len(encoded) > 72:
        return False
    try:
        return bcrypt.checkpw(
            encoded,
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def create_access_token(
    user: User,
    expires_minutes: Optional[int] = None,
) -> str:
    """Issue a signed JWT access token for an authenticated User."""
    if user.user_id is None:
        raise ValueError("Cannot create token for unsaved user.")
    expire_delta = timedelta(
        minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.user_id),
        "username": user.username,
        "role": user.role,
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + expire_delta).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    if token in _REVOKED_TOKENS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been logged out. Please sign in again.",
        )
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        return payload
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc


def revoke_token(token: str) -> None:
    """Revoke a JWT on logout (in-memory only; use async_revoke_token for DB persistence)."""
    if token:
        _REVOKED_TOKENS.add(token)


async def async_revoke_token(token: str) -> None:
    """Revoke a JWT on logout in both memory and SQLite so logout survives server restarts."""
    if not token:
        return
    _REVOKED_TOKENS.add(token)
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"verify_exp": False},
        )
        jti = payload.get("jti")
        exp = int(payload.get("exp") or 0)
        if jti:
            async with get_async_db() as db:
                await db.execute(
                    "INSERT OR IGNORE INTO revoked_tokens (jti, expires_at) VALUES (?, ?)",
                    (str(jti), exp),
                )
                await db.commit()
    except Exception:
        pass


async def is_jti_revoked(jti: Optional[str]) -> bool:
    """Check whether a JWT ID has been revoked in SQLite."""
    if not jti:
        return False
    async with get_async_db() as db:
        cur = await db.execute(
            "SELECT 1 FROM revoked_tokens WHERE jti = ?",
            (jti,),
        )
        return (await cur.fetchone()) is not None


def clear_revoked_tokens() -> None:
    """Clear revoked tokens (useful in test isolation)."""
    _REVOKED_TOKENS.clear()


async def fetch_user_by_id(user_id: int) -> Optional[User]:
    """Fetch a User OOP object asynchronously by user_id."""
    async with get_async_db() as db:
        cursor = await db.execute(
            "SELECT * FROM users WHERE user_id = ?",
            (user_id,),
        )
        row = await cursor.fetchone()
    if row is None:
        return None
    return User.from_row(row)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> User:
    """FastAPI dependency returning the authenticated User or raising 401."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(credentials.credentials)
    if await is_jti_revoked(payload.get("jti")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been logged out. Please sign in again.",
        )
    sub = payload.get("sub")
    if not sub or not str(sub).isdigit():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed authentication token.",
        )
    user = await fetch_user_by_id(int(sub))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or deactivated.",
        )
    return user


async def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Optional[User]:
    """FastAPI dependency returning User if authenticated, else None."""
    if credentials is None or not credentials.credentials:
        return None
    try:
        return await get_current_user(credentials)
    except HTTPException:
        return None


async def save_uploaded_image(file: UploadFile, subdir: str) -> str:
    """Validate and save an uploaded image under uploads/<subdir>/ and return relative URL path."""
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must have a filename.",
        )
    ext = Path(file.filename).suffix.lower()
    if ext not in settings.ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported image format '{ext}'. Allowed: {', '.join(sorted(settings.ALLOWED_IMAGE_EXTENSIONS))}",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image file is empty.",
        )
    if len(raw_bytes) > settings.MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    # Verify the file is genuinely a valid image using Pillow
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is not a valid image.",
        ) from exc

    target_dir = settings.UPLOAD_DIR / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex}{ext}"
    destination = target_dir / safe_name
    destination.write_bytes(raw_bytes)
    return f"/uploads/{subdir}/{safe_name}"
