"""Unit tests for OOP models and custom Python decorators."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from backend.auth import hash_password
from backend.decorators import admin_required, login_required, permission_required
from backend.models import Comment, Message, Post, User


def test_user_oop_encapsulation_and_password():
    pw_hash = hash_password("secret123")
    user = User(
        user_id=1,
        username="alice",
        email="ALICE@LAN.LOCAL",
        password_hash=pw_hash,
        bio="Hello LAN",
        role="user",
    )
    assert user.email == "alice@lan.local"
    assert user.verify_password("secret123") is True
    assert user.verify_password("wrong") is False
    assert user.is_admin() is False
    assert user.has_permission("post:create") is True
    assert user.can_modify_resource(owner_id=1) is True
    assert user.can_modify_resource(owner_id=2) is False
    assert "password_hash" not in user.to_dict(include_private=True)

    with pytest.raises(ValueError):
        user.username = "ab"
    with pytest.raises(ValueError):
        user.email = "invalid-email"
    with pytest.raises(ValueError):
        user.role = "superhacker"


def test_post_comment_message_oop_relationships():
    user = User(1, "bob", "bob@lan.local", hash_password("pass123"))
    post = Post(post_id=10, user_id=1, content="First post!")
    user.add_post(post)
    assert len(user.posts) == 1

    assert post.add_like(2) is True
    assert post.add_like(2) is False
    assert post.like_count == 1
    assert post.is_liked_by(2) is True
    assert post.remove_like(2) is True
    assert post.like_count == 0

    comment = Comment(comment_id=5, post_id=10, user_id=2, content="Nice post!")
    post.add_comment(comment)
    assert post.comment_count == 1

    msg = Message(message_id=1, sender_id=1, receiver_id=2, content="Hey Bob!")
    assert msg.is_read is False
    assert msg.partner_for(1) == 2
    msg.mark_as_read()
    assert msg.is_read is True

    with pytest.raises(ValueError):
        Message(message_id=2, sender_id=1, receiver_id=1, content="Self")


def test_decorators_sync_enforcement():
    regular = User(1, "norm", "norm@lan.local", hash_password("pass123"), role="user")
    admin = User(2, "root", "root@lan.local", hash_password("pass123"), role="admin")

    @login_required
    def create_item(current_user: User | None = None):
        return f"created by {current_user.username}"

    @admin_required
    def purge_all(current_user: User | None = None):
        return "purged"

    @permission_required("post:delete_any")
    def moderate_post(current_user: User | None = None):
        return "deleted"

    with pytest.raises(PermissionError):
        create_item(current_user=None)
    assert create_item(current_user=regular) == "created by norm"

    with pytest.raises(PermissionError):
        purge_all(current_user=regular)
    assert purge_all(current_user=admin) == "purged"

    with pytest.raises(PermissionError):
        moderate_post(current_user=regular)
    assert moderate_post(current_user=admin) == "deleted"


@pytest.mark.asyncio
async def test_decorators_async_enforcement():
    regular = User(1, "norm", "norm@lan.local", hash_password("pass123"), role="user")

    @admin_required
    async def admin_op(current_user: User | None = None):
        return "ok"

    with pytest.raises(HTTPException) as exc:
        await admin_op(current_user=regular)
    assert exc.value.status_code == 403
