"""Generator-based memory-efficient social media feed loading."""

from __future__ import annotations

from pathlib import Path
from typing import AsyncGenerator, Generator, Optional

from backend.database import get_async_db, get_db_connection
from backend.models import Comment, Post


def generate_feed(
    user_id: Optional[int],
    batch_size: int = 10,
    author_id: Optional[int] = None,
    db_path: Optional[Path | str] = None,
) -> Generator[list[Post], None, None]:
    """Yield social media feed posts in fixed-size batches without loading all rows at once.

    Args:
        user_id: Viewer user ID (used for viewer-specific context such as like state).
        batch_size: Number of posts to fetch per batch (yielded slice).
        author_id: Optional filter to yield posts only from a specific author.
        db_path: Optional SQLite path override.

    Yields:
        A list of Post OOP objects (up to ``batch_size`` per yield), newest first.
    """
    if batch_size <= 0:
        raise ValueError("batch_size must be a positive integer.")

    offset = 0
    while True:
        with get_db_connection(db_path) as conn:
            where_clause = "WHERE p.user_id = ?" if author_id is not None else ""
            params: tuple = (
                (author_id, batch_size, offset)
                if author_id is not None
                else (batch_size, offset)
            )
            post_rows = conn.execute(
                f"""
                SELECT
                    p.post_id,
                    p.user_id,
                    p.content,
                    p.image_path,
                    p.created_at,
                    p.updated_at,
                    u.username AS author_username,
                    u.profile_picture AS author_profile_picture
                FROM posts p
                JOIN users u ON u.user_id = p.user_id
                {where_clause}
                ORDER BY p.created_at DESC, p.post_id DESC
                LIMIT ? OFFSET ?
                """,
                params,
            ).fetchall()

            if not post_rows:
                break

            post_ids = [row["post_id"] for row in post_rows]
            placeholders = ",".join("?" for _ in post_ids)

            like_rows = conn.execute(
                f"SELECT post_id, user_id FROM likes WHERE post_id IN ({placeholders})",
                tuple(post_ids),
            ).fetchall()
            likes_by_post: dict[int, list[int]] = {}
            for lr in like_rows:
                likes_by_post.setdefault(lr["post_id"], []).append(lr["user_id"])

            comment_rows = conn.execute(
                f"""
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
                WHERE c.post_id IN ({placeholders})
                ORDER BY c.created_at ASC, c.comment_id ASC
                """,
                tuple(post_ids),
            ).fetchall()
            comments_by_post: dict[int, list[Comment]] = {}
            for cr in comment_rows:
                comments_by_post.setdefault(cr["post_id"], []).append(
                    Comment.from_row(cr)
                )

            batch = [
                Post.from_row(
                    row,
                    likes=likes_by_post.get(row["post_id"], []),
                    comments=comments_by_post.get(row["post_id"], []),
                )
                for row in post_rows
            ]

        yield batch

        if len(post_rows) < batch_size:
            break
        offset += batch_size


async def async_generate_feed(
    user_id: Optional[int],
    batch_size: int = 10,
    author_id: Optional[int] = None,
    db_path: Optional[Path | str] = None,
) -> AsyncGenerator[list[Post], None]:
    """Async generator yielding feed Post batches via aiosqlite without full table loads."""
    if batch_size <= 0:
        raise ValueError("batch_size must be a positive integer.")

    offset = 0
    while True:
        async with get_async_db(db_path) as db:
            where_clause = "WHERE p.user_id = ?" if author_id is not None else ""
            params: tuple = (
                (author_id, batch_size, offset)
                if author_id is not None
                else (batch_size, offset)
            )
            cursor = await db.execute(
                f"""
                SELECT
                    p.post_id,
                    p.user_id,
                    p.content,
                    p.image_path,
                    p.created_at,
                    p.updated_at,
                    u.username AS author_username,
                    u.profile_picture AS author_profile_picture
                FROM posts p
                JOIN users u ON u.user_id = p.user_id
                {where_clause}
                ORDER BY p.created_at DESC, p.post_id DESC
                LIMIT ? OFFSET ?
                """,
                params,
            )
            post_rows = await cursor.fetchall()

            if not post_rows:
                break

            post_ids = [row["post_id"] for row in post_rows]
            placeholders = ",".join("?" for _ in post_ids)

            like_cursor = await db.execute(
                f"SELECT post_id, user_id FROM likes WHERE post_id IN ({placeholders})",
                tuple(post_ids),
            )
            like_rows = await like_cursor.fetchall()
            likes_by_post: dict[int, list[int]] = {}
            for lr in like_rows:
                likes_by_post.setdefault(lr["post_id"], []).append(lr["user_id"])

            comment_cursor = await db.execute(
                f"""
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
                WHERE c.post_id IN ({placeholders})
                ORDER BY c.created_at ASC, c.comment_id ASC
                """,
                tuple(post_ids),
            )
            comment_rows = await comment_cursor.fetchall()
            comments_by_post: dict[int, list[Comment]] = {}
            for cr in comment_rows:
                comments_by_post.setdefault(cr["post_id"], []).append(
                    Comment.from_row(cr)
                )

            batch = [
                Post.from_row(
                    row,
                    likes=likes_by_post.get(row["post_id"], []),
                    comments=comments_by_post.get(row["post_id"], []),
                )
                for row in post_rows
            ]

        yield batch

        if len(post_rows) < batch_size:
            break
        offset += batch_size


async def get_paginated_feed_via_generator(
    viewer_id: Optional[int],
    page: int = 1,
    batch_size: int = 10,
    author_id: Optional[int] = None,
    db_path: Optional[Path | str] = None,
) -> dict:
    """Return a single page of posts by advancing the async feed generator."""
    if page < 1:
        raise ValueError("page must be >= 1.")

    async with get_async_db(db_path) as db:
        if author_id is not None:
            cnt_cur = await db.execute(
                "SELECT COUNT(*) AS total FROM posts WHERE user_id = ?",
                (author_id,),
            )
        else:
            cnt_cur = await db.execute("SELECT COUNT(*) AS total FROM posts")
        cnt_row = await cnt_cur.fetchone()
        total_posts = int(cnt_row["total"]) if cnt_row is not None else 0

    target_batch: list[Post] = []
    batch_index = 0
    gen = async_generate_feed(
        user_id=viewer_id,
        batch_size=batch_size,
        author_id=author_id,
        db_path=db_path,
    )
    try:
        async for batch in gen:
            batch_index += 1
            if batch_index == page:
                target_batch = batch
                break
    finally:
        await gen.aclose()

    has_more = (page * batch_size) < total_posts
    return {
        "items": [post.to_dict(viewer_id=viewer_id) for post in target_batch],
        "page": page,
        "batch_size": batch_size,
        "total_posts": total_posts,
        "has_more": has_more,
    }
