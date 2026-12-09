"""Posts and Likes REST API endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from backend.auth import get_current_user, save_uploaded_image
from backend.database import get_async_db
from backend.decorators import login_required, permission_required
from backend.models import Comment, Post, User, utc_now_iso
from backend.schemas import PostCreateRequest, PostUpdateRequest
from backend.services.async_service import (
    fetch_home_context_concurrently,
    fetch_posts_async,
)

router = APIRouter(prefix="/api/posts", tags=["Posts & Likes"])


async def _load_post_by_id(post_id: int) -> Optional[Post]:
    """Load a full Post OOP object including likes and comments."""
    async with get_async_db() as db:
        cursor = await db.execute(
            """
            SELECT p.*, u.username AS author_username, u.profile_picture AS author_profile_picture
            FROM posts p
            JOIN users u ON u.user_id = p.user_id
            WHERE p.post_id = ?
            """,
            (post_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return None

        like_cur = await db.execute(
            "SELECT user_id FROM likes WHERE post_id = ?",
            (post_id,),
        )
        likes = [r["user_id"] for r in await like_cur.fetchall()]

        comment_cur = await db.execute(
            """
            SELECT c.*, u.username AS author_username, u.profile_picture AS author_profile_picture
            FROM comments c
            JOIN users u ON u.user_id = c.user_id
            WHERE c.post_id = ?
            ORDER BY c.created_at ASC, c.comment_id ASC
            """,
            (post_id,),
        )
        comments = [Comment.from_row(r) for r in await comment_cur.fetchall()]

    return Post.from_row(row, likes=likes, comments=comments)


@router.get("")
@login_required
async def list_posts(
    page: int = Query(default=1, ge=1),
    batch_size: int = Query(default=10, ge=1, le=50),
    author_id: Optional[int] = Query(default=None, gt=0),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Fetch paginated feed posts using the memory-efficient feed generator."""
    return await fetch_posts_async(
        viewer_id=current_user.user_id,
        page=page,
        batch_size=batch_size,
        author_id=author_id,
    )


@router.get("/feed-context")
@login_required
async def get_feed_context(
    page: int = Query(default=1, ge=1),
    batch_size: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Concurrently fetch home user info, generator feed batch, and unread message count."""
    if current_user.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user session.",
        )
    return await fetch_home_context_concurrently(
        user_id=current_user.user_id,
        page=page,
        batch_size=batch_size,
    )


@router.post("/upload")
@login_required
@permission_required("post:create")
async def upload_post_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Upload an image for a post and return its relative path."""
    image_path = await save_uploaded_image(file, subdir="posts")
    return {"image_path": image_path}


@router.post("", status_code=status.HTTP_201_CREATED)
@login_required
@permission_required("post:create")
async def create_post(
    payload: PostCreateRequest,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Create a new text and/or image post."""
    img_path = payload.image_path.strip()
    if img_path and (not img_path.startswith("/uploads/posts/") or ".." in img_path):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid post image path.",
        )
    if current_user.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user session.",
        )
    try:
        post_obj = Post(
            post_id=None,
            user_id=current_user.user_id,
            content=payload.content,
            image_path=img_path,
            created_at=utc_now_iso(),
            author_username=current_user.username,
            author_profile_picture=current_user.profile_picture,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    async with get_async_db() as db:
        cursor = await db.execute(
            """
            INSERT INTO posts (user_id, content, image_path, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                post_obj.user_id,
                post_obj.content,
                post_obj.image_path,
                post_obj.created_at,
                post_obj.updated_at,
            ),
        )
        await db.commit()
        new_id = cursor.lastrowid

    if new_id is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist post.",
        )
    created_post = await _load_post_by_id(new_id)
    if created_post is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load newly created post.",
        )
    current_user.add_post(created_post)
    return {"post": created_post.to_dict(viewer_id=current_user.user_id)}


@router.get("/{post_id}")
@login_required
async def get_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Get a single post by ID."""
    post = await _load_post_by_id(post_id)
    if post is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        )
    return {"post": post.to_dict(viewer_id=current_user.user_id)}


@router.put("/{post_id}")
@login_required
async def update_post(
    post_id: int,
    payload: PostUpdateRequest,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Edit a post's content (post owner or admin only)."""
    post = await _load_post_by_id(post_id)
    if post is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        )

    if post.user_id != current_user.user_id and not current_user.is_admin():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only edit your own posts.",
        )

    try:
        post.content = payload.content
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    async with get_async_db() as db:
        await db.execute(
            "UPDATE posts SET content = ?, updated_at = ? WHERE post_id = ?",
            (post.content, post.updated_at, post_id),
        )
        await db.commit()

    return {"post": post.to_dict(viewer_id=current_user.user_id)}


@router.delete("/{post_id}")
@login_required
async def delete_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Delete a post (post owner, moderator, or admin)."""
    post = await _load_post_by_id(post_id)
    if post is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        )

    if not current_user.can_modify_resource(post.user_id, any_permission="post:delete_any"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to delete this post.",
        )

    async with get_async_db() as db:
        await db.execute("DELETE FROM posts WHERE post_id = ?", (post_id,))
        await db.commit()

    return {"message": "Post deleted successfully.", "post_id": post_id}


@router.post("/{post_id}/like")
@login_required
@permission_required("like:toggle")
async def like_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Like a post (idempotent if already liked)."""
    post = await _load_post_by_id(post_id)
    if post is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        )

    if current_user.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user session.",
        )
    added = post.add_like(current_user.user_id)
    if added:
        async with get_async_db() as db:
            await db.execute(
                """
                INSERT OR IGNORE INTO likes (post_id, user_id, created_at)
                VALUES (?, ?, ?)
                """,
                (post_id, current_user.user_id, utc_now_iso()),
            )
            await db.commit()

    return {
        "post_id": post_id,
        "like_count": post.like_count,
        "is_liked": True,
    }


@router.delete("/{post_id}/like")
@login_required
@permission_required("like:toggle")
async def unlike_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Remove the current user's like from a post."""
    post = await _load_post_by_id(post_id)
    if post is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        )

    if current_user.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user session.",
        )
    removed = post.remove_like(current_user.user_id)
    if removed:
        async with get_async_db() as db:
            await db.execute(
                "DELETE FROM likes WHERE post_id = ? AND user_id = ?",
                (post_id, current_user.user_id),
            )
            await db.commit()

    return {
        "post_id": post_id,
        "like_count": post.like_count,
        "is_liked": False,
    }
