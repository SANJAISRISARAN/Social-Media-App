"""Comments REST API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from backend.auth import get_current_user
from backend.database import get_async_db
from backend.decorators import login_required, permission_required
from backend.models import Comment, User, utc_now_iso
from backend.schemas import CommentCreateRequest
from backend.services.async_service import fetch_comments_async

router = APIRouter(prefix="/api", tags=["Comments"])


@router.get("/posts/{post_id}/comments")
@login_required
async def list_post_comments(
    post_id: int,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Fetch all comments for a specific post asynchronously."""
    async with get_async_db() as db:
        post_cur = await db.execute(
            "SELECT post_id FROM posts WHERE post_id = ?",
            (post_id,),
        )
        if await post_cur.fetchone() is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Post not found.",
            )

    comments = await fetch_comments_async(post_id)
    return {
        "post_id": post_id,
        "comments": [c.to_dict() for c in comments],
        "count": len(comments),
    }


@router.post("/posts/{post_id}/comments", status_code=status.HTTP_201_CREATED)
@login_required
@permission_required("comment:create")
async def create_comment(
    post_id: int,
    payload: CommentCreateRequest,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Add a comment to a post."""
    if current_user.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user session.",
        )
    async with get_async_db() as db:
        post_cur = await db.execute(
            "SELECT post_id FROM posts WHERE post_id = ?",
            (post_id,),
        )
        if await post_cur.fetchone() is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Post not found.",
            )

        try:
            comment_obj = Comment(
                comment_id=None,
                post_id=post_id,
                user_id=current_user.user_id,
                content=payload.content,
                created_at=utc_now_iso(),
                author_username=current_user.username,
                author_profile_picture=current_user.profile_picture,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        cursor = await db.execute(
            """
            INSERT INTO comments (post_id, user_id, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                comment_obj.post_id,
                comment_obj.user_id,
                comment_obj.content,
                comment_obj.created_at,
            ),
        )
        await db.commit()
        saved_cur = await db.execute(
            """
            SELECT c.*, u.username AS author_username, u.profile_picture AS author_profile_picture
            FROM comments c
            JOIN users u ON u.user_id = c.user_id
            WHERE c.comment_id = ?
            """,
            (cursor.lastrowid,),
        )
        saved_row = await saved_cur.fetchone()

    if saved_row is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load created comment.",
        )
    saved_comment = Comment.from_row(saved_row)
    return {"comment": saved_comment.to_dict()}


@router.delete("/comments/{comment_id}")
@login_required
async def delete_comment(
    comment_id: int,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Delete a comment (comment author, moderator, or admin)."""
    async with get_async_db() as db:
        cursor = await db.execute(
            "SELECT * FROM comments WHERE comment_id = ?",
            (comment_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Comment not found.",
            )

        comment = Comment.from_row(row)
        if not current_user.can_modify_resource(
            comment.user_id, any_permission="comment:delete_any"
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only delete your own comments.",
            )

        await db.execute(
            "DELETE FROM comments WHERE comment_id = ?",
            (comment_id,),
        )
        await db.commit()

    return {"message": "Comment deleted successfully.", "comment_id": comment_id}
