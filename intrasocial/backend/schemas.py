"""Pydantic request and response schemas for IntraSocial API validation."""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


# --- Authentication Schemas ---


class UserRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")
    email: str = Field(..., min_length=5, max_length=120, pattern=EMAIL_PATTERN)
    password: str = Field(..., min_length=6, max_length=72)
    bio: str = Field(default="", max_length=300)


class UserLoginRequest(BaseModel):
    username_or_email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=1, max_length=72)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict


# --- User Schemas ---


class UserUpdateRequest(BaseModel):
    username: Optional[str] = Field(
        default=None, min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$"
    )
    email: Optional[str] = Field(
        default=None, min_length=5, max_length=120, pattern=EMAIL_PATTERN
    )
    bio: Optional[str] = Field(default=None, max_length=300)
    profile_picture: Optional[str] = Field(default=None, max_length=500)


class UserRoleUpdateRequest(BaseModel):
    role: str = Field(..., pattern=r"^(user|moderator|admin)$")


# --- Post Schemas ---


class PostCreateRequest(BaseModel):
    content: str = Field(default="", max_length=2000)
    image_path: str = Field(default="", max_length=500)


class PostUpdateRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)


# --- Comment Schemas ---


class CommentCreateRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)


# --- Message Schemas ---


class MessageCreateRequest(BaseModel):
    receiver_id: int = Field(..., gt=0)
    content: str = Field(..., min_length=1, max_length=2000)
    client_message_id: Optional[str] = Field(default=None, max_length=64)
