"""Comprehensive audit tests covering security, FK integrity, concurrency, uploads, and all endpoints."""

from __future__ import annotations

import asyncio
import io
import time

import pytest
from PIL import Image

from backend.database import get_async_db
from backend.services import async_service


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (24, 24), color=(20, 120, 220)).save(buf, format="PNG")
    return buf.getvalue()


async def _register(client, username: str, email: str, password: str = "secret123"):
    resp = await client.post(
        "/api/register",
        json={
            "username": username,
            "email": email,
            "password": password,
            "bio": f"Bio of {username}",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_upload_validation_and_path_traversal_blocked(client):
    alice = await _register(client, "alice", "alice@example.com")
    headers = {"Authorization": f"Bearer {alice['access_token']}"}

    # Unsupported extension
    bad_ext = await client.post(
        "/api/posts/upload",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        headers=headers,
    )
    assert bad_ext.status_code == 400

    # Fake PNG (invalid image bytes with .png extension)
    fake_png = await client.post(
        "/api/posts/upload",
        files={"file": ("fake.png", b"not-a-real-image", "image/png")},
        headers=headers,
    )
    assert fake_png.status_code == 400

    # Empty file
    empty_file = await client.post(
        "/api/posts/upload",
        files={"file": ("empty.png", b"", "image/png")},
        headers=headers,
    )
    assert empty_file.status_code == 400

    # Path traversal in POST /api/posts image_path
    trav_post = await client.post(
        "/api/posts",
        json={"content": "Test", "image_path": "/uploads/posts/../../backend/auth.py"},
        headers=headers,
    )
    assert trav_post.status_code == 400

    # Path traversal in PUT /api/users/{id} profile_picture
    trav_user = await client.put(
        f"/api/users/{alice['user']['user_id']}",
        json={"profile_picture": "../../etc/passwd"},
        headers=headers,
    )
    assert trav_user.status_code == 400


@pytest.mark.asyncio
async def test_password_over_72_bytes_rejected_cleanly(client):
    long_pw = "a" * 80
    resp = await client.post(
        "/api/register",
        json={"username": "longpwuser", "email": "long@example.com", "password": long_pw},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_all_endpoints_and_unauthorized_message_isolation(client):
    alice = await _register(client, "alice", "alice@example.com")
    bob = await _register(client, "bob", "bob@example.com")
    charlie = await _register(client, "charlie", "charlie@example.com")

    ah = {"Authorization": f"Bearer {alice['access_token']}"}
    bh = {"Authorization": f"Bearer {bob['access_token']}"}
    ch = {"Authorization": f"Bearer {charlie['access_token']}"}

    # GET /api/me & GET /api/users?search=bob
    assert (await client.get("/api/me", headers=ah)).status_code == 200
    search_res = await client.get("/api/users?search=bob", headers=ah)
    assert search_res.status_code == 200
    assert len(search_res.json()["users"]) == 1

    # PUT /api/users/{id}
    upd = await client.put(
        f"/api/users/{bob['user']['user_id']}",
        json={"bio": "Updated Bob bio"},
        headers=bh,
    )
    assert upd.status_code == 200
    assert upd.json()["user"]["bio"] == "Updated Bob bio"

    # Non-owner cannot edit Bob's profile
    assert (
        await client.put(
            f"/api/users/{bob['user']['user_id']}",
            json={"bio": "Hacked"},
            headers=ch,
        )
    ).status_code == 403

    # Create post + get post + feed-context + comments + profile
    up = await client.post(
        "/api/posts/upload",
        files={"file": ("img.png", _png_bytes(), "image/png")},
        headers=ah,
    )
    assert up.status_code == 200
    p_res = await client.post(
        "/api/posts",
        json={"content": "Audit post", "image_path": up.json()["image_path"]},
        headers=ah,
    )
    assert p_res.status_code == 201
    post_id = p_res.json()["post"]["post_id"]

    assert (await client.get(f"/api/posts/{post_id}", headers=bh)).status_code == 200
    assert (await client.get("/api/posts/feed-context", headers=bh)).status_code == 200
    assert (await client.post(f"/api/posts/{post_id}/comments", json={"content": "Nice"}, headers=bh)).status_code == 201
    c_list = await client.get(f"/api/posts/{post_id}/comments", headers=bh)
    assert c_list.status_code == 200 and c_list.json()["count"] == 1
    assert (await client.get(f"/api/users/{alice['user']['user_id']}", headers=bh)).status_code == 200

    # Private messaging isolation: Alice -> Bob; Charlie cannot see it
    await client.post(
        "/api/messages",
        json={"receiver_id": bob["user"]["user_id"], "content": "Secret A->B"},
        headers=ah,
    )
    charlie_sees_alice = await client.get(
        f"/api/messages/{alice['user']['user_id']}",
        headers=ch,
    )
    assert charlie_sees_alice.status_code == 200
    assert charlie_sees_alice.json()["messages"] == []

    # Bob conversations, hub, mark read
    convs = await client.get("/api/messages/conversations", headers=bh)
    assert convs.status_code == 200 and len(convs.json()["conversations"]) == 1
    hub = await client.get(f"/api/messages/hub?partner_id={alice['user']['user_id']}", headers=bh)
    assert hub.status_code == 200 and len(hub.json()["messages"]) == 1
    mark = await client.put(f"/api/messages/{alice['user']['user_id']}/read", headers=bh)
    assert mark.status_code == 200 and mark.json()["marked_read"] == 1


@pytest.mark.asyncio
async def test_sqlite_foreign_keys_and_concurrent_writes(client, isolated_env):
    # Register 5 users concurrently via asyncio.gather
    results = await asyncio.gather(
        *(
            client.post(
                "/api/register",
                json={
                    "username": f"user_{i}",
                    "email": f"user_{i}@example.com",
                    "password": "password123",
                },
            )
            for i in range(5)
        )
    )
    assert all(r.status_code == 201 for r in results)

    # Foreign key cascade check: deleting a user cascades posts
    u0 = results[0].json()
    u0_id = u0["user"]["user_id"]
    h0 = {"Authorization": f"Bearer {u0['access_token']}"}
    p_res = await client.post("/api/posts", json={"content": "Cascade test"}, headers=h0)
    post_id = p_res.json()["post"]["post_id"]

    async with get_async_db(isolated_env) as db:
        await db.execute("DELETE FROM users WHERE user_id = ?", (u0_id,))
        await db.commit()
        cur = await db.execute("SELECT * FROM posts WHERE post_id = ?", (post_id,))
        assert await cur.fetchone() is None


@pytest.mark.asyncio
async def test_asyncio_gather_true_concurrency(monkeypatch, isolated_env):
    """Prove asyncio.gather() runs independent async fetches concurrently rather than sequentially."""
    delay = 0.15

    async def slow_user(*args, **kwargs):
        await asyncio.sleep(delay)
        return None

    async def slow_posts(*args, **kwargs):
        await asyncio.sleep(delay)
        return {"items": [], "page": 1, "batch_size": 10, "total_posts": 0, "has_more": False}

    async def slow_unread(*args, **kwargs):
        await asyncio.sleep(delay)
        return 0

    monkeypatch.setattr(async_service, "fetch_user_info_async", slow_user)
    monkeypatch.setattr(async_service, "fetch_posts_async", slow_posts)
    monkeypatch.setattr(async_service, "fetch_unread_count_async", slow_unread)

    t0 = time.perf_counter()
    res = await async_service.fetch_home_context_concurrently(user_id=1, db_path=isolated_env)
    elapsed = time.perf_counter() - t0

    assert res["unread_messages"] == 0
    # 3 tasks * 0.15s = 0.45s if sequential; concurrent must be well under 0.35s
    assert elapsed < 0.35, f"Expected concurrent execution, took {elapsed:.3f}s"
