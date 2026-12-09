"""Integration tests for IntraSocial REST API endpoints."""

from __future__ import annotations

import io
import pytest
from PIL import Image


def _make_test_png_bytes() -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (32, 32), color=(88, 101, 242))
    img.save(buf, format="PNG")
    return buf.getvalue()


async def _register(client, username: str, email: str, password: str = "secret123"):
    resp = await client.post(
        "/api/register",
        json={
            "username": username,
            "email": email,
            "password": password,
            "bio": f"Bio for {username}",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_auth_lifecycle_and_rbac(client):
    # First registered user becomes admin
    admin_data = await _register(client, "alice_admin", "alice@lan.local")
    assert admin_data["user"]["role"] == "admin"
    admin_token = admin_data["access_token"]

    # Second registered user becomes normal user
    bob_data = await _register(client, "bob_user", "bob@lan.local")
    assert bob_data["user"]["role"] == "user"
    bob_token = bob_data["access_token"]
    bob_id = bob_data["user"]["user_id"]

    # Duplicate registration fails with 409
    dup = await client.post(
        "/api/register",
        json={"username": "bob_user", "email": "other@lan.local", "password": "secret123"},
    )
    assert dup.status_code == 409

    # Login with valid and invalid credentials
    bad_login = await client.post(
        "/api/login",
        json={"username_or_email": "bob_user", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    good_login = await client.post(
        "/api/login",
        json={"username_or_email": "bob@lan.local", "password": "secret123"},
    )
    assert good_login.status_code == 200

    # Protected route rejects unauthenticated access
    unauth = await client.get("/api/users")
    assert unauth.status_code == 401

    # Non-admin cannot change roles (@admin_required)
    forbidden = await client.put(
        f"/api/users/{bob_id}/role",
        json={"role": "moderator"},
        headers={"Authorization": f"Bearer {bob_token}"},
    )
    assert forbidden.status_code == 403

    # Admin can change role
    promoted = await client.put(
        f"/api/users/{bob_id}/role",
        json={"role": "moderator"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert promoted.status_code == 200
    assert promoted.json()["user"]["role"] == "moderator"

    # Logout invalidates token
    logout_res = await client.post(
        "/api/logout",
        headers={"Authorization": f"Bearer {bob_token}"},
    )
    assert logout_res.status_code == 200
    after_logout = await client.get(
        "/api/me",
        headers={"Authorization": f"Bearer {bob_token}"},
    )
    assert after_logout.status_code == 401


@pytest.mark.asyncio
async def test_posts_images_likes_comments_and_ownership(client):
    alice = await _register(client, "alice", "alice@lan.local")
    bob = await _register(client, "bob", "bob@lan.local")
    charlie = await _register(client, "charlie", "charlie@lan.local")

    alice_h = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_h = {"Authorization": f"Bearer {bob['access_token']}"}
    charlie_h = {"Authorization": f"Bearer {charlie['access_token']}"}

    # Upload profile avatar for bob
    avatar_res = await client.post(
        f"/api/users/{bob['user']['user_id']}/avatar",
        files={"file": ("avatar.png", _make_test_png_bytes(), "image/png")},
        headers=bob_h,
    )
    assert avatar_res.status_code == 200
    avatar_url = avatar_res.json()["profile_picture"]
    assert avatar_url.startswith("/uploads/profiles/")

    # Serve uploaded image over static mount for LAN clients
    static_check = await client.get(avatar_url)
    assert static_check.status_code == 200

    # Upload post image & create post as bob
    up_res = await client.post(
        "/api/posts/upload",
        files={"file": ("photo.png", _make_test_png_bytes(), "image/png")},
        headers=bob_h,
    )
    assert up_res.status_code == 200
    post_img = up_res.json()["image_path"]

    create_res = await client.post(
        "/api/posts",
        json={"content": "Hello IntraSocial LAN!", "image_path": post_img},
        headers=bob_h,
    )
    assert create_res.status_code == 201
    post = create_res.json()["post"]
    post_id = post["post_id"]
    assert post["image_path"] == post_img

    # Charlie cannot edit or delete Bob's post
    assert (
        await client.put(
            f"/api/posts/{post_id}",
            json={"content": "Hacked"},
            headers=charlie_h,
        )
    ).status_code == 403
    assert (
        await client.delete(f"/api/posts/{post_id}", headers=charlie_h)
    ).status_code == 403

    # Bob can edit his own post
    edited = await client.put(
        f"/api/posts/{post_id}",
        json={"content": "Updated IntraSocial post!"},
        headers=bob_h,
    )
    assert edited.status_code == 200
    assert edited.json()["post"]["content"] == "Updated IntraSocial post!"

    # Charlie likes and unlikes
    like_res = await client.post(f"/api/posts/{post_id}/like", headers=charlie_h)
    assert like_res.status_code == 200
    assert like_res.json()["like_count"] == 1
    assert like_res.json()["is_liked"] is True

    unlike_res = await client.delete(f"/api/posts/{post_id}/like", headers=charlie_h)
    assert unlike_res.status_code == 200
    assert unlike_res.json()["like_count"] == 0
    assert unlike_res.json()["is_liked"] is False

    # Comments: Charlie adds a comment, Bob cannot delete Charlie's comment, Charlie can
    c_res = await client.post(
        f"/api/posts/{post_id}/comments",
        json={"content": "Great update!"},
        headers=charlie_h,
    )
    assert c_res.status_code == 201
    comment_id = c_res.json()["comment"]["comment_id"]

    assert (
        await client.delete(f"/api/comments/{comment_id}", headers=bob_h)
    ).status_code == 403
    assert (
        await client.delete(f"/api/comments/{comment_id}", headers=charlie_h)
    ).status_code == 200

    # Admin (alice) can delete Bob's post
    assert (
        await client.delete(f"/api/posts/{post_id}", headers=alice_h)
    ).status_code == 200


@pytest.mark.asyncio
async def test_private_messaging_and_unread_tracking(client):
    alice = await _register(client, "alice", "alice@lan.local")
    bob = await _register(client, "bob", "bob@lan.local")
    alice_id = alice["user"]["user_id"]
    bob_id = bob["user"]["user_id"]
    alice_h = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_h = {"Authorization": f"Bearer {bob['access_token']}"}

    # Alice sends 2 messages to Bob
    for body in ("Hey Bob!", "Are you on the LAN?"):
        res = await client.post(
            "/api/messages",
            json={"receiver_id": bob_id, "content": body},
            headers=alice_h,
        )
        assert res.status_code == 201

    # Bob sees 2 unread messages
    unread = await client.get("/api/messages/unread-count", headers=bob_h)
    assert unread.status_code == 200
    assert unread.json()["unread_count"] == 2

    # Bob opens conversation with Alice (marks messages as read)
    thread = await client.get(f"/api/messages/{alice_id}", headers=bob_h)
    assert thread.status_code == 200
    assert len(thread.json()["messages"]) == 2

    unread_after = await client.get("/api/messages/unread-count", headers=bob_h)
    assert unread_after.json()["unread_count"] == 0

    # Health endpoint returns LAN info
    health = await client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert "lan_ip" in health.json()
