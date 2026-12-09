"""Targeted regression tests for IntraSocial Private Messaging fixes."""

from __future__ import annotations

import pytest


async def _reg(client, username: str, email: str):
    resp = await client.post(
        "/api/register",
        json={"username": username, "email": email, "password": "password123"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_messaging_full_workflow_isolation_ordering_and_dedup(client):
    alice = await _reg(client, "alice_m", "alice_m@example.com")
    bob = await _reg(client, "bob_m", "bob_m@example.com")
    charlie = await _reg(client, "charlie_m", "charlie_m@example.com")

    a_id = alice["user"]["user_id"]
    b_id = bob["user"]["user_id"]
    c_id = charlie["user"]["user_id"]

    ah = {"Authorization": f"Bearer {alice['access_token']}"}
    bh = {"Authorization": f"Bearer {bob['access_token']}"}
    ch = {"Authorization": f"Bearer {charlie['access_token']}"}

    # 8. Empty conversation list & empty thread with Charlie do not error
    empty_hub = await client.get("/api/messages/hub", headers=ah)
    assert empty_hub.status_code == 200
    assert empty_hub.json()["conversations"] == []

    empty_thread = await client.get(f"/api/messages/hub?partner_id={c_id}", headers=ah)
    assert empty_thread.status_code == 200
    assert empty_thread.json()["messages"] == []
    assert empty_thread.json()["partner"]["username"] == "charlie_m"

    # Missing partner returns 404 cleanly
    missing = await client.get("/api/messages/hub?partner_id=99999", headers=ah)
    assert missing.status_code == 404

    # 1. User A sends a message to User B (and duplicate client_message_id does not duplicate)
    nonce = "nonce-msg-1"
    s1 = await client.post(
        "/api/messages",
        json={"receiver_id": b_id, "content": "Hi Bob, first message!", "client_message_id": nonce},
        headers=ah,
    )
    s1_dup = await client.post(
        "/api/messages",
        json={"receiver_id": b_id, "content": "Hi Bob, first message!", "client_message_id": nonce},
        headers=ah,
    )
    assert s1.status_code == 201
    assert s1_dup.status_code == 201
    assert s1.json()["message"]["message_id"] == s1_dup.json()["message"]["message_id"]

    # 2. User B receives and opens conversation
    b_unread = await client.get("/api/messages/unread-count", headers=bh)
    assert b_unread.json()["unread_count"] == 1

    b_open = await client.get(f"/api/messages/{a_id}", headers=bh)
    assert b_open.status_code == 200
    assert len(b_open.json()["messages"]) == 1
    assert b_open.json()["messages"][0]["content"] == "Hi Bob, first message!"
    assert (await client.get("/api/messages/unread-count", headers=bh)).json()["unread_count"] == 0

    # 3. User B replies to User A
    r1 = await client.post(
        "/api/messages",
        json={"receiver_id": a_id, "content": "Hey Alice! Got it."},
        headers=bh,
    )
    assert r1.status_code == 201

    # 4. Both users see complete ordered history
    a_hub = await client.get(f"/api/messages/hub?partner_id={b_id}", headers=ah)
    b_hub = await client.get(f"/api/messages/hub?partner_id={a_id}", headers=bh)
    assert [m["content"] for m in a_hub.json()["messages"]] == [
        "Hi Bob, first message!",
        "Hey Alice! Got it.",
    ]
    assert [m["content"] for m in b_hub.json()["messages"]] == [
        "Hi Bob, first message!",
        "Hey Alice! Got it.",
    ]

    # 6. Third user (Charlie) cannot access A<->B conversations
    c_vs_a = await client.get(f"/api/messages/hub?partner_id={a_id}", headers=ch)
    c_vs_b = await client.get(f"/api/messages/hub?partner_id={b_id}", headers=ch)
    assert c_vs_a.json()["messages"] == []
    assert c_vs_b.json()["messages"] == []
    assert (await client.get("/api/messages/conversations", headers=ch)).json()["conversations"] == []

    # 7. Switching across multiple conversations for Alice (B and C)
    await client.post(
        "/api/messages",
        json={"receiver_id": c_id, "content": "Hey Charlie!"},
        headers=ah,
    )
    convs = (await client.get("/api/messages/conversations", headers=ah)).json()["conversations"]
    assert len(convs) == 2
    assert {c["partner_id"] for c in convs} == {b_id, c_id}
