"""Glassmorphic User Profile page (own profile & other users' profiles)."""

from __future__ import annotations

import html
import streamlit as st

from frontend.api_client import APIError, api_gather, api_post, api_put, get_avatar_src
from frontend.components.post_card import render_post_card


def render_profile_page(current_user: dict) -> None:
    """Render glassmorphic user profile with gradient avatar, stats, edit profile, and posts."""
    target_user_id = st.session_state.get("profile_user_id") or current_user["user_id"]
    is_own_profile = target_user_id == current_user["user_id"]
    batch_size = int(st.session_state.get("feed_batch_size", 10))
    profile_batches = int(st.session_state.get("profile_batches_loaded", 1))

    try:
        with st.spinner("Loading profile concurrently..."):
            paths = [
                f"/api/users/{target_user_id}?page={p}&batch_size={batch_size}"
                for p in range(1, profile_batches + 1)
            ]
            responses = api_gather(paths)
    except APIError as exc:
        st.error(f"Could not load profile: {exc.detail}")
        return

    data = responses[0]
    user = data.get("user")
    stats = data.get("stats", {})
    all_items: list[dict] = []
    has_more = False
    for idx, resp in enumerate(responses):
        posts_chunk = resp.get("posts", {})
        all_items.extend(posts_chunk.get("items", []))
        if idx == len(responses) - 1:
            has_more = bool(posts_chunk.get("has_more", False))
    posts_data = {"items": all_items, "has_more": has_more}

    if not user:
        st.warning("User profile not found.")
        return

    uname = html.escape(user.get("username", "User"))
    bio = html.escape(user.get("bio", "") or "No bio added yet.")
    role = html.escape(user.get("role", "user"))
    avatar_src = get_avatar_src(user.get("profile_picture", ""), uname)

    title_text = "👤 My Profile" if is_own_profile else f"👤 {uname}'s Profile"
    st.markdown(f'<div class="intra-section-title">{title_text}</div>', unsafe_allow_html=True)

    st.markdown(
        f"""
        <div class="intra-card" style="padding:1.4rem;">
            <div class="intra-author-row" style="gap:1.35rem; align-items:center; flex-wrap:wrap;">
                <div class="intra-avatar-ring" style="padding:3px;">
                    <img src="{avatar_src}" class="intra-avatar-lg" alt="{uname}" />
                </div>
                <div style="flex:1; min-width:200px;">
                    <div style="font-size:1.5rem; font-weight:800; color:var(--intra-text); letter-spacing:-0.02em;">
                        {uname}
                        <span class="intra-role-badge">{role}</span>
                    </div>
                    <div style="margin-top:0.4rem; font-size:0.95rem; color:var(--intra-muted); line-height:1.5;">
                        {bio}
                    </div>
                </div>
            </div>
            <div class="intra-stat-grid">
                <div class="intra-stat-box">
                    <div class="intra-stat-num">{stats.get("total_posts", 0)}</div>
                    <div class="intra-stat-label">Posts</div>
                </div>
                <div class="intra-stat-box">
                    <div class="intra-stat-num">{stats.get("likes_received", 0)}</div>
                    <div class="intra-stat-label">Likes Received</div>
                </div>
                <div class="intra-stat-box">
                    <div class="intra-stat-num">{stats.get("comments_written", 0)}</div>
                    <div class="intra-stat-label">Comments</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not is_own_profile:
        a1, a2 = st.columns(2)
        with a1:
            if st.button(f"💬 Message {user['username']}", type="primary", use_container_width=True):
                st.session_state["active_chat_partner_id"] = target_user_id
                st.session_state["current_page"] = "Messages"
                st.rerun()
        with a2:
            if st.button("↩️ Back to My Profile", use_container_width=True):
                st.session_state["profile_user_id"] = current_user["user_id"]
                st.session_state["profile_batches_loaded"] = 1
                st.rerun()
    else:
        with st.expander("✏️ Edit Profile & Avatar", expanded=False):
            col_form, col_avatar = st.columns([1.5, 1])
            with col_form:
                with st.form("edit_profile_form"):
                    new_username = st.text_input("Username", value=user.get("username", ""))
                    new_email = st.text_input("Email", value=user.get("email", ""))
                    new_bio = st.text_area("Bio", value=user.get("bio", ""), max_chars=300)
                    if st.form_submit_button("Save Profile", type="primary", use_container_width=True):
                        try:
                            res = api_put(
                                f"/api/users/{target_user_id}",
                                json_data={
                                    "username": new_username.strip(),
                                    "email": new_email.strip(),
                                    "bio": new_bio.strip(),
                                },
                            )
                            st.session_state["current_user"] = res["user"]
                            st.success("Profile updated!")
                            st.rerun()
                        except APIError as exc:
                            st.error(exc.detail)

            with col_avatar:
                with st.form("upload_avatar_form"):
                    avatar_file = st.file_uploader(
                        "Profile Picture",
                        type=["png", "jpg", "jpeg", "gif", "webp"],
                    )
                    if st.form_submit_button("Upload Picture", type="primary", use_container_width=True):
                        if avatar_file is None:
                            st.warning("Please choose an image file.")
                        else:
                            try:
                                files = {
                                    "file": (
                                        avatar_file.name,
                                        avatar_file.getvalue(),
                                        avatar_file.type or "image/png",
                                    )
                                }
                                res = api_post(f"/api/users/{target_user_id}/avatar", files=files)
                                st.session_state["current_user"] = res["user"]
                                st.success("Profile picture updated!")
                                st.rerun()
                            except APIError as exc:
                                st.error(exc.detail)

    st.markdown('<div class="intra-section-title" style="font-size:1.12rem;margin-top:0.8rem;">📝 Published Posts</div>', unsafe_allow_html=True)
    items = posts_data.get("items", [])
    if not items:
        st.markdown(
            """
            <div class="intra-card" style="text-align:center;padding:2rem;">
                <div style="color:var(--intra-muted);">No posts published yet.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    for post in items:
        render_post_card(post, current_user=current_user, key_prefix=f"prof_{target_user_id}")

    if posts_data.get("has_more"):
        if st.button("⬇️ Load More Posts", type="primary", use_container_width=True):
            st.session_state["profile_batches_loaded"] = profile_batches + 1
            st.rerun()
