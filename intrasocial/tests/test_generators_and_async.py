"""Tests for Python generator feed pagination and AsyncIO concurrent fetching."""

from __future__ import annotations

import pytest

from backend.auth import hash_password
from backend.database import get_async_db
from backend.models import utc_now_iso
from backend.services.async_service import (
    fetch_home_context_concurrently,
    fetch_messaging_hub_concurrently,
    fetch_user_profile_concurrently,
)
from backend.services.feed_service import async_generate_feed, generate_feed


@pytest.mark.asyncio
async def test_feed_generator_batching_and_asyncio_gather(isolated_env, client):
    db_path = isolated_env

    # Seed 2 users, 7 posts, comments, and a message directly into SQLite
    async with get_async_db(db_path) as db:
        cur1 = await db.execute(
            "INSERT INTO users (username, email, password_hash, bio, role, is_active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("alice", "alice@lan.local", hash_password("secret123"), "Admin", "admin", 1, utc_now_iso()),
        )
        cur2 = await db.execute(
            "INSERT INTO users (username, email, password_hash, bio, role, is_active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("bob", "bob@lan.local", hash_password("secret123"), "Dev", "user", 1, utc_now_iso()),
        )
        alice_id = cur1.lastrowid
        bob_id = cur2.lastrowid

        for i in range(1, 8):
            await db.execute(
                "INSERT INTO posts (user_id, content, image_path, created_at) VALUES (?, ?, ?, ?)",
                (alice_id, f"Post #{i}", "", f"2026-12-07T10:00:0{i}+00:00"),
            )
        await db.execute(
            "INSERT INTO messages (sender_id, receiver_id, content, timestamp, is_read) VALUES (?, ?, ?, ?, ?)",
            (bob_id, alice_id, "Ping!", utc_now_iso(), 0),
        )
        await db.commit()

    # 1. Test synchronous yield generator `generate_feed(user_id, batch_size=3)`
    gen = generate_feed(user_id=alice_id, batch_size=3, db_path=db_path)
    batches = list(gen)
    assert [len(b) for b in batches] == [3, 3, 1]
    # Latest post appears first
    assert batches[0][0].content == "Post #7"
    assert batches[-1][0].content == "Post #1"

    # Verify lazy evaluation: pulling 1 batch only yields 3 posts
    lazy_gen = generate_feed(user_id=alice_id, batch_size=3, db_path=db_path)
    first_batch = next(lazy_gen)
    assert len(first_batch) == 3
    lazy_gen.close()

    # 2. Test async generator
    async_batches = []
    async for batch in async_generate_feed(user_id=alice_id, batch_size=4, db_path=db_path):
        async_batches.append(batch)
    assert [len(b) for b in async_batches] == [4, 3]

    # 3. Test asyncio.gather() concurrent dashboard/home/messaging operations
    home_ctx = await fetch_home_context_concurrently(
        user_id=alice_id, page=1, batch_size=5, db_path=db_path
    )
    assert home_ctx["user"]["username"] == "alice"
    assert len(home_ctx["feed"]["items"]) == 5
    assert home_ctx["feed"]["has_more"] is True
    assert home_ctx["unread_messages"] == 1

    profile_ctx = await fetch_user_profile_concurrently(
        viewer_id=bob_id, target_user_id=alice_id, page=1, batch_size=5, db_path=db_path
    )
    assert profile_ctx["stats"]["total_posts"] == 7
    assert "email" not in profile_ctx["user"]

    msg_hub = await fetch_messaging_hub_concurrently(
        user_id=alice_id, partner_id=bob_id, db_path=db_path
    )
    assert msg_hub["unread_count"] == 1
    assert len(msg_hub["messages"]) == 1
    assert msg_hub["partner"]["username"] == "bob"

    # 4. Verify REST API pagination endpoint uses generator
    login_res = await client.post(
        "/api/login",
        json={"username_or_email": "alice", "password": "secret123"},
    )
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    page1 = await client.get("/api/posts?page=1&batch_size=3", headers=headers)
    page3 = await client.get("/api/posts?page=3&batch_size=3", headers=headers)
    assert page1.status_code == 200
    assert len(page1.json()["items"]) == 3
    assert page1.json()["has_more"] is True
    assert len(page3.json()["items"]) == 1
    assert page3.json()["has_more"] is False
