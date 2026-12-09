"""Private Messaging REST API endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.auth import get_current_user
from backend.database import get_async_db
from backend.decorators import login_required, permission_required
from backend.models import Message, User, utc_now_iso
from backend.schemas import MessageCreateRequest
from backend.services.async_service import (
    fetch_conversations_async,
    fetch_messages_async,
    fetch_messaging_hub_concurrently,
    fetch_unread_count_async,
)

router = APIRouter(prefix="/api/messages", tags=["Messages"])

# Short-lived idempotency map for client_message_id deduplication: (sender_id, client_message_id) -> message_id
_RECENT_CLIENT_MSG_IDS: dict[tuple[int, str], int] = {}


@router.get("/conversations")
@login_required
async def list_conversations(
    current_user: User = Depends(get_current_user),
) -> dict:
    """List all private conversations for the current user."""
    if current_user.user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user session.")
    conversations = await fetch_conversations_async(current_user.user_id)
    return {"conversations": conversations}


@router.get("/unread-count")
@login_required
async def get_unread_count(
    current_user: User = Depends(get_current_user),
) -> dict:
    """Return total unread message count for the current user."""
    if current_user.user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user session.")
    count = await fetch_unread_count_async(current_user.user_id)
    return {"unread_count": count}


@router.get("/hub")
@login_required
async def get_messaging_hub(
    partner_id: Optional[int] = Query(default=None, gt=0),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Concurrently fetch conversations, active thread, and unread count via asyncio.gather."""
    if current_user.user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user session.")
    if partner_id is not None and partner_id == current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot open a private conversation with yourself.",
        )
    hub_data = await fetch_messaging_hub_concurrently(
        user_id=current_user.user_id,
        partner_id=partner_id,
    )
    if partner_id is not None and hub_data.get("partner") is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation partner not found.",
        )
    return hub_data


@router.get("/{user_id}")
@login_required
async def get_conversation_history(
    user_id: int,
    mark_read: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Fetch conversation history between current_user and user_id."""
    if current_user.user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user session.")
    if user_id == current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot view a conversation with yourself.",
        )

    async with get_async_db() as db:
        partner_cur = await db.execute(
            "SELECT user_id, username, profile_picture, bio FROM users WHERE user_id = ?",
            (user_id,),
        )
        partner_row = await partner_cur.fetchone()
        if partner_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation partner not found.",
            )

        if mark_read:
            await db.execute(
                """
                UPDATE messages
                SET is_read = 1
                WHERE sender_id = ? AND receiver_id = ? AND is_read = 0
                """,
                (user_id, current_user.user_id),
            )
            await db.commit()

    messages = await fetch_messages_async(current_user.user_id, user_id)
    return {
        "partner": dict(partner_row),
        "messages": [m.to_dict() for m in messages],
    }


@router.put("/{user_id}/read")
@login_required
async def mark_conversation_read(
    user_id: int,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Mark all messages from user_id to current_user as read."""
    if current_user.user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user session.")
    async with get_async_db() as db:
        cursor = await db.execute(
            """
            UPDATE messages
            SET is_read = 1
            WHERE sender_id = ? AND receiver_id = ? AND is_read = 0
            """,
            (user_id, current_user.user_id),
        )
        await db.commit()
    return {"marked_read": cursor.rowcount}


@router.post("", status_code=status.HTTP_201_CREATED)
@login_required
@permission_required("message:send")
async def send_message(
    payload: MessageCreateRequest,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Send a private message to another registered user."""
    if current_user.user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user session.")
    if payload.receiver_id == current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot send a private message to yourself.",
        )

    # Idempotency check if client supplied a client_message_id
    client_key: Optional[tuple[int, str]] = None
    if payload.client_message_id:
        client_key = (current_user.user_id, payload.client_message_id.strip())
        existing_msg_id = _RECENT_CLIENT_MSG_IDS.get(client_key)
        if existing_msg_id is not None:
            async with get_async_db() as db:
                existing_cur = await db.execute(
                    """
                    SELECT m.*, su.username AS sender_username, ru.username AS receiver_username
                    FROM messages m
                    JOIN users su ON su.user_id = m.sender_id
                    JOIN users ru ON ru.user_id = m.receiver_id
                    WHERE m.message_id = ? AND m.sender_id = ?
                    """,
                    (existing_msg_id, current_user.user_id),
                )
                existing_row = await existing_cur.fetchone()
            if existing_row is not None:
                return {"message": Message.from_row(existing_row).to_dict()}

    async with get_async_db() as db:
        rec_cur = await db.execute(
            "SELECT user_id, username FROM users WHERE user_id = ? AND is_active = 1",
            (payload.receiver_id,),
        )
        rec_row = await rec_cur.fetchone()
        if rec_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Recipient user not found.",
            )

        try:
            msg_obj = Message(
                message_id=None,
                sender_id=current_user.user_id,
                receiver_id=payload.receiver_id,
                content=payload.content,
                timestamp=utc_now_iso(),
                is_read=False,
                sender_username=current_user.username,
                receiver_username=rec_row["username"],
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        cursor = await db.execute(
            """
            INSERT INTO messages (sender_id, receiver_id, content, timestamp, is_read)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                msg_obj.sender_id,
                msg_obj.receiver_id,
                msg_obj.content,
                msg_obj.timestamp,
                0,
            ),
        )
        await db.commit()
        saved_cur = await db.execute(
            """
            SELECT m.*, su.username AS sender_username, ru.username AS receiver_username
            FROM messages m
            JOIN users su ON su.user_id = m.sender_id
            JOIN users ru ON ru.user_id = m.receiver_id
            WHERE m.message_id = ?
            """,
            (cursor.lastrowid,),
        )
        saved_row = await saved_cur.fetchone()

    if saved_row is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load sent message.",
        )
    if client_key is not None and cursor.lastrowid is not None:
        if len(_RECENT_CLIENT_MSG_IDS) > 2000:
            _RECENT_CLIENT_MSG_IDS.clear()
        _RECENT_CLIENT_MSG_IDS[client_key] = cursor.lastrowid
    return {"message": Message.from_row(saved_row).to_dict()}
