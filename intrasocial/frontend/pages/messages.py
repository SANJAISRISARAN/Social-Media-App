"""Glassmorphic Private Messaging page with conversation list, auto-sync, and live chat."""

from __future__ import annotations

import html
import uuid
from typing import Any, Optional

import streamlit as st

from frontend.api_client import (
    APIError,
    api_gather,
    api_get,
    api_post,
    api_put,
    format_timestamp,
    get_avatar_src,
)


def _on_select_new_chat() -> None:
    """Switch active chat partner from the dropdown and reset the dropdown selection."""
    chosen = st.session_state.get("msg_new_chat_select")
    if chosen is not None:
        st.session_state["active_chat_partner_id"] = chosen
        st.session_state["msg_new_chat_select"] = None


def _compute_sync_sig(hub_data: dict[str, Any]) -> tuple:
    thread = hub_data.get("messages", [])
    conversations = hub_data.get("conversations", [])
    return (
        len(thread),
        thread[-1]["message_id"] if thread else None,
        sum(1 for m in thread if m.get("is_read")),
        int(hub_data.get("unread_count", 0)),
        tuple(
            (c["partner_id"], c.get("last_timestamp"), c.get("unread_count"))
            for c in conversations
        ),
    )


@st.fragment(run_every=3)
def _auto_sync_messages_fragment(partner_id: Optional[int]) -> None:
    """Poll silently every 3s for incoming messages or read updates without interrupting typing."""
    if not st.session_state.get("auto_sync_messages", True):
        return
    if st.session_state.pop("_msg_just_rendered", False):
        return

    hub_path = (
        f"/api/messages/hub?partner_id={partner_id}"
        if partner_id
        else "/api/messages/hub"
    )
    try:
        latest_hub = api_get(hub_path)
    except APIError:
        return

    new_sig = _compute_sync_sig(latest_hub)
    if new_sig != st.session_state.get("_msg_sync_sig"):
        st.session_state["_msg_sync_sig"] = new_sig
        st.rerun(scope="app")


def render_messages_page(current_user: dict) -> None:
    """Render Discord/Messenger-style glassmorphic private messaging interface."""
    st.markdown(
        """
        <div class="intra-section-title">💬 Messages</div>
        <div class="intra-section-sub">Private, asynchronous conversations across your local network.</div>
        """,
        unsafe_allow_html=True,
    )

    if "auto_sync_messages" not in st.session_state:
        st.session_state["auto_sync_messages"] = True
    if "msg_submit_nonce" not in st.session_state:
        st.session_state["msg_submit_nonce"] = uuid.uuid4().hex

    partner_id = st.session_state.get("active_chat_partner_id")
    if partner_id == current_user["user_id"]:
        partner_id = None
        st.session_state["active_chat_partner_id"] = None

    try:
        with st.spinner("Syncing conversations..."):
            hub_path = (
                f"/api/messages/hub?partner_id={partner_id}"
                if partner_id
                else "/api/messages/hub"
            )
            hub_data, users_data = api_gather([hub_path, "/api/users"])
    except APIError as exc:
        if exc.status_code == 404 and partner_id is not None:
            st.session_state["active_chat_partner_id"] = None
            partner_id = None
            try:
                hub_data, users_data = api_gather(["/api/messages/hub", "/api/users"])
            except APIError as inner_exc:
                st.error(f"Could not load messages: {inner_exc.detail}")
                return
        else:
            st.error(f"Could not load messages: {exc.detail}")
            return

    # Mark incoming unread messages in active thread as read and refresh badges immediately
    if partner_id and any(
        not m.get("is_read") and m.get("receiver_id") == current_user["user_id"]
        for m in hub_data.get("messages", [])
    ):
        try:
            api_put(f"/api/messages/{partner_id}/read")
            st.rerun()
        except APIError:
            pass

    st.session_state["_msg_sync_sig"] = _compute_sync_sig(hub_data)
    st.session_state["_msg_just_rendered"] = True

    conversations = hub_data.get("conversations", [])
    all_users = [
        u for u in users_data.get("users", []) if u["user_id"] != current_user["user_id"]
    ]

    left_col, right_col = st.columns([1.35, 2.65], gap="large")

    with left_col:
        st.markdown(
            """
            <div class="intra-conv-panel">
                <div style="font-weight:700;font-size:0.95rem;">Direct Messages</div>
                <div style="font-size:0.78rem;color:var(--intra-muted);">Select a thread or start a new chat</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if all_users:
            options = {u["user_id"]: u["username"] for u in all_users}
            st.selectbox(
                "Start a new conversation",
                options=[None] + list(options.keys()),
                format_func=lambda uid: (
                    "➕ Start new conversation..." if uid is None else f"@{options[uid]}"
                ),
                key="msg_new_chat_select",
                on_change=_on_select_new_chat,
                label_visibility="collapsed",
            )
        else:
            st.info("No other registered users yet. Once another user registers, you can message them here.")

        if not conversations:
            st.markdown(
                """
                <div class="intra-card" style="text-align:center;padding:1.4rem;">
                    <div style="font-size:0.88rem;color:var(--intra-muted);">
                        No conversations yet. Pick a user above to start chatting!
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            for conv in conversations:
                pid = conv["partner_id"]
                pname = html.escape(conv["username"])
                p_avatar = get_avatar_src(conv.get("profile_picture", ""), pname)
                unread = int(conv.get("unread_count", 0))
                raw_preview = conv.get("last_message") or ""
                prefix = "You: " if conv.get("last_sender_id") == current_user["user_id"] else ""
                full_preview = f"{prefix}{raw_preview}"
                preview = html.escape(
                    full_preview[:34] + ("..." if len(full_preview) > 34 else "")
                )
                last_time = html.escape(format_timestamp(conv.get("last_timestamp", "")))
                is_active = pid == partner_id
                active_cls = "active" if is_active else ""
                unread_html = (
                    f'<span class="intra-unread-badge">{unread}</span>'
                    if unread > 0
                    else ""
                )

                st.markdown(
                    f"""
                    <div class="intra-conv-preview-card {active_cls}">
                        <div class="intra-avatar-ring" style="padding:1.5px;">
                            <img src="{p_avatar}" class="intra-avatar-sm" style="width:36px;height:36px;border:none;" alt="{pname}" />
                        </div>
                        <div style="flex:1;min-width:0;">
                            <div style="display:flex;justify-content:space-between;align-items:center;gap:0.4rem;">
                                <span style="font-weight:700;font-size:0.88rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">{pname}</span>
                                <span style="font-size:0.68rem;color:var(--intra-muted);white-space:nowrap;">{last_time}</span>
                            </div>
                            <div style="display:flex;justify-content:space-between;align-items:center;gap:0.4rem;margin-top:0.15rem;">
                                <span style="font-size:0.76rem;color:var(--intra-muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
                                    {preview}
                                </span>
                                {unread_html}
                            </div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                btn_label = f"Active · @{conv['username']}" if is_active else f"Open @{conv['username']}"
                if st.button(
                    btn_label,
                    key=f"conv_btn_{pid}",
                    type="primary" if is_active else "secondary",
                    use_container_width=True,
                ):
                    st.session_state["active_chat_partner_id"] = pid
                    st.rerun()

    with right_col:
        if not partner_id or not hub_data.get("partner"):
            st.markdown(
                """
                <div class="intra-card" style="text-align:center; padding: 3.5rem 1.5rem;">
                    <div style="font-size:2rem;margin-bottom:0.5rem;">💬</div>
                    <div style="font-weight:800;font-size:1.15rem;">Select a conversation</div>
                    <div style="color:var(--intra-muted);font-size:0.9rem;margin-top:0.35rem;">
                        Choose an existing thread on the left or pick any LAN user to start messaging.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            _auto_sync_messages_fragment(None)
            return

        partner = hub_data["partner"]
        pname = html.escape(partner["username"])
        p_avatar = get_avatar_src(partner.get("profile_picture", ""), pname)

        h1, h2, h3 = st.columns([3.4, 1.1, 1.1])
        with h1:
            st.markdown(
                f"""
                <div class="intra-card" style="padding:0.8rem 1rem;margin-bottom:0.75rem;">
                    <div class="intra-author-row">
                        <div class="intra-avatar-ring">
                            <img src="{p_avatar}" class="intra-avatar" alt="{pname}" />
                        </div>
                        <div>
                            <div class="intra-author-name">{pname}</div>
                            <div class="intra-timestamp">{html.escape(partner.get("bio", "") or "LAN teammate")}</div>
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with h2:
            st.toggle("Live", key="auto_sync_messages", help="Auto-refresh incoming messages every 3s")
        with h3:
            if st.button("🔄 Refresh", key="refresh_chat_btn", use_container_width=True):
                st.rerun()

        thread = hub_data.get("messages", [])
        if not thread:
            st.markdown(
                f"""
                <div class="intra-chat-container" style="justify-content:center;align-items:center;min-height:220px;">
                    <div style="color:var(--intra-muted);font-size:0.9rem;">
                        No messages with @{pname} yet. Say hello below!
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            bubbles_html = ['<div class="intra-chat-container"><div class="intra-chat-thread">']
            for msg in thread:
                is_mine = msg["sender_id"] == current_user["user_id"]
                cls = "mine" if is_mine else "theirs"
                sender_label = (
                    "You"
                    if is_mine
                    else html.escape(msg.get("sender_username") or partner["username"])
                )
                text = html.escape(msg["content"]).replace("\n", "<br>")
                ts = html.escape(format_timestamp(msg["timestamp"]))
                status_icon = (
                    " · ✓✓"
                    if (is_mine and msg.get("is_read"))
                    else (" · ✓" if is_mine else "")
                )
                bubbles_html.append(
                    f"""
                    <div class="intra-msg-row {cls}">
                        <div class="intra-msg-sender">{sender_label}</div>
                        <div class="intra-msg-bubble {cls}">{text}</div>
                        <div class="intra-msg-meta">{ts}{status_icon}</div>
                    </div>
                    """
                )
            bubbles_html.append("</div></div>")
            st.markdown("".join(bubbles_html), unsafe_allow_html=True)

        with st.form("send_message_form", clear_on_submit=True):
            m1, m2 = st.columns([5, 1.35])
            msg_text = m1.text_input(
                "Type a message...",
                placeholder=f"Message @{partner['username']}...",
                label_visibility="collapsed",
            )
            send_clicked = m2.form_submit_button(
                "Send ➤", type="primary", use_container_width=True
            )
            if send_clicked:
                cleaned_msg = msg_text.strip()
                if not cleaned_msg:
                    st.warning("Cannot send an empty message.")
                else:
                    try:
                        with st.spinner("Sending..."):
                            api_post(
                                "/api/messages",
                                json_data={
                                    "receiver_id": partner_id,
                                    "content": cleaned_msg,
                                    "client_message_id": st.session_state["msg_submit_nonce"],
                                },
                            )
                        st.session_state["msg_submit_nonce"] = uuid.uuid4().hex
                        st.rerun()
                    except APIError as exc:
                        st.error(exc.detail)

    _auto_sync_messages_fragment(partner_id)
