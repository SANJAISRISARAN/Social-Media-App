"""Asynchronous services using asyncio.gather(), aiosqlite, httpx, and aiohttp."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Optional

import aiohttp
import httpx

from backend.database import get_async_db
from backend.models import Comment, Message, Post, User
from backend.services.feed_service import get_paginated_feed_via_generator


async def fetch_user_info_async(
    user_id: int,
    db_path: Optional[Path | str] = None,
) -> Optional[User]:
    """Asynchronously fetch a User object from SQLite."""
    async with get_async_db(db_path) as db:
        cursor = await db.execute(
            "SELECT * FROM users WHERE user_id = ?",
            (user_id,),
        )
        row = await cursor.fetchone()
    return User.from_row(row) if row is not None else None


async def fetch_user_stats_async(
    user_id: int,
    db_path: Optional[Path | str] = None,
) -> dict[str, int]:
    """Asynchronously fetch post, like, and comment counts for a user."""
    async with get_async_db(db_path) as db:
        posts_cur = await db.execute(
            "SELECT COUNT(*) AS cnt FROM posts WHERE user_id = ?",
            (user_id,),
        )
        likes_cur = await db.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM likes l
            JOIN posts p ON p.post_id = l.post_id
            WHERE p.user_id = ?
            """,
            (user_id,),
        )
        comments_cur = await db.execute(
            "SELECT COUNT(*) AS cnt FROM comments WHERE user_id = ?",
            (user_id,),
        )
        p_row = await posts_cur.fetchone()
        l_row = await likes_cur.fetchone()
        c_row = await comments_cur.fetchone()
        post_count = int(p_row["cnt"]) if p_row is not None else 0
        likes_received = int(l_row["cnt"]) if l_row is not None else 0
        comments_written = int(c_row["cnt"]) if c_row is not None else 0

    return {
        "total_posts": post_count,
        "likes_received": likes_received,
        "comments_written": comments_written,
    }


async def fetch_posts_async(
    viewer_id: Optional[int] = None,
    page: int = 1,
    batch_size: int = 10,
    author_id: Optional[int] = None,
    db_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Asynchronously fetch a paginated batch of posts using the feed generator."""
    return await get_paginated_feed_via_generator(
        viewer_id=viewer_id,
        page=page,
        batch_size=batch_size,
        author_id=author_id,
        db_path=db_path,
    )


async def fetch_comments_async(
    post_id: int,
    db_path: Optional[Path | str] = None,
) -> list[Comment]:
    """Asynchronously fetch all comments for a given post."""
    async with get_async_db(db_path) as db:
        cursor = await db.execute(
            """
            SELECT
                c.comment_id,
                c.post_id,
                c.user_id,
                c.content,
                c.created_at,
                u.username AS author_username,
                u.profile_picture AS author_profile_picture
            FROM comments c
            JOIN users u ON u.user_id = c.user_id
            WHERE c.post_id = ?
            ORDER BY c.created_at ASC, c.comment_id ASC
            """,
            (post_id,),
        )
        rows = await cursor.fetchall()
    return [Comment.from_row(row) for row in rows]


async def fetch_messages_async(
    user_id: int,
    partner_id: int,
    db_path: Optional[Path | str] = None,
) -> list[Message]:
    """Asynchronously fetch conversation history between two users."""
    async with get_async_db(db_path) as db:
        cursor = await db.execute(
            """
            SELECT
                m.message_id,
                m.sender_id,
                m.receiver_id,
                m.content,
                m.timestamp,
                m.is_read,
                su.username AS sender_username,
                ru.username AS receiver_username
            FROM messages m
            JOIN users su ON su.user_id = m.sender_id
            JOIN users ru ON ru.user_id = m.receiver_id
            WHERE (m.sender_id = ? AND m.receiver_id = ?)
               OR (m.sender_id = ? AND m.receiver_id = ?)
            ORDER BY m.timestamp ASC, m.message_id ASC
            """,
            (user_id, partner_id, partner_id, user_id),
        )
        rows = await cursor.fetchall()
    return [Message.from_row(row) for row in rows]


async def fetch_unread_count_async(
    user_id: int,
    db_path: Optional[Path | str] = None,
) -> int:
    """Asynchronously count unread messages addressed to user_id."""
    async with get_async_db(db_path) as db:
        cursor = await db.execute(
            "SELECT COUNT(*) AS cnt FROM messages WHERE receiver_id = ? AND is_read = 0",
            (user_id,),
        )
        row = await cursor.fetchone()
    return int(row["cnt"]) if row else 0


async def fetch_conversations_async(
    user_id: int,
    db_path: Optional[Path | str] = None,
) -> list[dict[str, Any]]:
    """Asynchronously build the conversation list with last message and unread counts."""
    async with get_async_db(db_path) as db:
        cursor = await db.execute(
            """
            SELECT
                u.user_id,
                u.username,
                u.profile_picture,
                u.bio,
                m.content AS last_message,
                m.timestamp AS last_timestamp,
                m.sender_id AS last_sender_id,
                (
                    SELECT COUNT(*)
                    FROM messages um
                    WHERE um.sender_id = u.user_id
                      AND um.receiver_id = ?
                      AND um.is_read = 0
                ) AS unread_count
            FROM users u
            JOIN messages m ON m.message_id = (
                SELECT m2.message_id
                FROM messages m2
                WHERE (m2.sender_id = ? AND m2.receiver_id = u.user_id)
                   OR (m2.sender_id = u.user_id AND m2.receiver_id = ?)
                ORDER BY m2.timestamp DESC, m2.message_id DESC
                LIMIT 1
            )
            WHERE u.user_id != ?
            ORDER BY m.timestamp DESC, m.message_id DESC
            """,
            (user_id, user_id, user_id, user_id),
        )
        rows = await cursor.fetchall()
    return [
        {
            "partner_id": row["user_id"],
            "username": row["username"],
            "profile_picture": row["profile_picture"],
            "bio": row["bio"],
            "last_message": row["last_message"],
            "last_timestamp": row["last_timestamp"],
            "last_sender_id": row["last_sender_id"],
            "unread_count": row["unread_count"],
        }
        for row in rows
    ]


async def fetch_home_context_concurrently(
    user_id: int,
    page: int = 1,
    batch_size: int = 10,
    db_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Concurrently fetch user info, feed posts, and unread message count via asyncio.gather."""
    user, feed_data, unread_count = await asyncio.gather(
        fetch_user_info_async(user_id, db_path=db_path),
        fetch_posts_async(
            viewer_id=user_id,
            page=page,
            batch_size=batch_size,
            db_path=db_path,
        ),
        fetch_unread_count_async(user_id, db_path=db_path),
    )
    return {
        "user": user.to_dict(include_private=True) if user else None,
        "feed": feed_data,
        "unread_messages": unread_count,
    }


async def fetch_user_profile_concurrently(
    viewer_id: int,
    target_user_id: int,
    page: int = 1,
    batch_size: int = 10,
    db_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Concurrently fetch user profile, user stats, and user's posts via asyncio.gather."""
    target_user, stats, posts_page = await asyncio.gather(
        fetch_user_info_async(target_user_id, db_path=db_path),
        fetch_user_stats_async(target_user_id, db_path=db_path),
        fetch_posts_async(
            viewer_id=viewer_id,
            page=page,
            batch_size=batch_size,
            author_id=target_user_id,
            db_path=db_path,
        ),
    )
    return {
        "user": (
            target_user.to_dict(include_private=(viewer_id == target_user_id))
            if target_user
            else None
        ),
        "stats": stats,
        "posts": posts_page,
    }


async def fetch_messaging_hub_concurrently(
    user_id: int,
    partner_id: Optional[int] = None,
    db_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Concurrently fetch conversation list, unread count, and active thread via asyncio.gather."""
    if partner_id is not None:
        conversations, thread, partner, unread_count = await asyncio.gather(
            fetch_conversations_async(user_id, db_path=db_path),
            fetch_messages_async(user_id, partner_id, db_path=db_path),
            fetch_user_info_async(partner_id, db_path=db_path),
            fetch_unread_count_async(user_id, db_path=db_path),
        )
        return {
            "conversations": conversations,
            "messages": [m.to_dict() for m in thread],
            "partner": partner.to_dict() if partner else None,
            "unread_count": unread_count,
        }

    conversations, unread_count = await asyncio.gather(
        fetch_conversations_async(user_id, db_path=db_path),
        fetch_unread_count_async(user_id, db_path=db_path),
    )
    return {
        "conversations": conversations,
        "messages": [],
        "partner": None,
        "unread_count": unread_count,
    }


async def api_get_concurrent(
    base_url: str,
    paths: list[str],
    token: Optional[str] = None,
    timeout: float = 10.0,
) -> list[dict[str, Any]]:
    """Make multiple concurrent GET requests to the REST API using httpx.AsyncClient and asyncio.gather."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with httpx.AsyncClient(base_url=base_url, timeout=timeout) as client:
        responses = await asyncio.gather(
            *(client.get(path, headers=headers) for path in paths)
        )
    results: list[dict[str, Any]] = []
    for resp in responses:
        resp.raise_for_status()
        results.append(resp.json())
    return results


async def aiohttp_fetch_json(
    url: str,
    token: Optional[str] = None,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Fetch JSON from a REST API endpoint asynchronously using aiohttp."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    client_timeout = aiohttp.ClientTimeout(total=timeout)
    async with aiohttp.ClientSession(timeout=client_timeout) as session:
        async with session.get(url, headers=headers) as response:
            response.raise_for_status()
            return await response.json()
