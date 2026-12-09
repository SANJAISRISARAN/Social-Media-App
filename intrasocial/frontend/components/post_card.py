"""Reusable glassmorphic Post Card component with likes, comments, edit, and delete."""

from __future__ import annotations

import html
from typing import Callable, Optional

import streamlit as st

from frontend.api_client import (
    APIError,
    api_delete,
    api_post,
    api_put,
    format_timestamp,
    get_avatar_src,
    get_post_image_src,
)


def render_post_card(
    post: dict,
    current_user: dict,
    key_prefix: str = "feed",
    on_change: Optional[Callable[[], None]] = None,
) -> None:
    """Render a futuristic glassmorphic social media post card."""
    post_id = post["post_id"]
    author_id = post["user_id"]
    viewer_id = current_user["user_id"]
    viewer_role = current_user.get("role", "user")

    author_name = html.escape(post.get("author_username") or f"User #{author_id}")
    avatar_src = get_avatar_src(post.get("author_profile_picture", ""), author_name)
    created_label = html.escape(format_timestamp(post.get("created_at", "")))
    edited_tag = " · edited" if post.get("updated_at") else ""
    content_html = html.escape(post.get("content", ""))

    image_html = ""
    if post.get("image_path"):
        img_src = get_post_image_src(post["image_path"])
        if img_src:
            image_html = f'<img src="{img_src}" class="intra-post-image" alt="Post attachment" />'

    with st.container():
        st.markdown(
            f"""
            <div class="intra-card">
                <div class="intra-post-header">
                    <div class="intra-author-row">
                        <div class="intra-avatar-ring">
                            <img src="{avatar_src}" class="intra-avatar" alt="{author_name}" />
                        </div>
                        <div>
                            <div class="intra-author-name">{author_name}</div>
                            <div class="intra-timestamp">{created_label}{edited_tag}</div>
                        </div>
                    </div>
                    <span class="intra-pill" style="font-size:0.72rem;color:var(--intra-muted);">#{post_id}</span>
                </div>
                {f'<div class="intra-post-content">{content_html}</div>' if content_html else ''}
                {image_html}
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Interactive glass action bar
        is_liked = bool(post.get("is_liked", False))
        like_count = int(post.get("like_count", 0))
        comment_count = int(post.get("comment_count", 0))
        can_edit = author_id == viewer_id or viewer_role == "admin"
        can_delete = author_id == viewer_id or viewer_role in ("admin", "moderator")

        cols = st.columns([1.3, 1.7, 1.5, 1.0, 1.0])

        with cols[0]:
            like_label = f"❤️ {like_count}" if is_liked else f"🤍 {like_count}"
            like_btn_type = "primary" if is_liked else "secondary"
            if st.button(
                like_label,
                key=f"{key_prefix}_like_{post_id}",
                type=like_btn_type,
                use_container_width=True,
            ):
                try:
                    if is_liked:
                        api_delete(f"/api/posts/{post_id}/like")
                    else:
                        api_post(f"/api/posts/{post_id}/like")
                    if on_change:
                        on_change()
                    st.rerun()
                except APIError as exc:
                    st.error(exc.detail)

        with cols[1]:
            if st.button(
                f"👤 {post.get('author_username', 'Profile')}",
                key=f"{key_prefix}_author_{post_id}",
                use_container_width=True,
            ):
                st.session_state["profile_user_id"] = author_id
                st.session_state["profile_batches_loaded"] = 1
                st.session_state["current_page"] = "My Profile"
                st.rerun()

        with cols[2]:
            st.markdown(
                f'<div style="padding-top:0.45rem;font-size:0.84rem;color:var(--intra-muted);">💬 {comment_count} comments</div>',
                unsafe_allow_html=True,
            )

        edit_state_key = f"editing_post_{key_prefix}_{post_id}"
        with cols[3]:
            if can_edit and st.button("✏️ Edit", key=f"{key_prefix}_edit_btn_{post_id}", use_container_width=True):
                st.session_state[edit_state_key] = not st.session_state.get(edit_state_key, False)
                st.rerun()

        with cols[4]:
            if can_delete and st.button("🗑️ Del", key=f"{key_prefix}_del_btn_{post_id}", use_container_width=True):
                try:
                    api_delete(f"/api/posts/{post_id}")
                    st.toast("Post deleted.")
                    if on_change:
                        on_change()
                    st.rerun()
                except APIError as exc:
                    st.error(exc.detail)

        # Inline edit glass form
        if can_edit and st.session_state.get(edit_state_key, False):
            with st.form(key=f"{key_prefix}_edit_form_{post_id}"):
                new_text = st.text_area(
                    "Edit post content",
                    value=post.get("content", ""),
                    key=f"{key_prefix}_edit_text_{post_id}",
                )
                c1, c2 = st.columns(2)
                save_clicked = c1.form_submit_button("Save Changes", type="primary", use_container_width=True)
                cancel_clicked = c2.form_submit_button("Cancel", use_container_width=True)
                if save_clicked:
                    try:
                        api_put(f"/api/posts/{post_id}", json_data={"content": new_text})
                        st.session_state[edit_state_key] = False
                        st.toast("Post updated!")
                        if on_change:
                            on_change()
                        st.rerun()
                    except APIError as exc:
                        st.error(exc.detail)
                elif cancel_clicked:
                    st.session_state[edit_state_key] = False
                    st.rerun()

        # Expandable comments drawer
        comments = post.get("comments", [])
        with st.expander(f"💬 Comments ({comment_count})", expanded=False):
            if not comments:
                st.caption("No comments yet. Start the conversation below!")
            else:
                for comment in comments:
                    c_id = comment["comment_id"]
                    c_author = html.escape(comment.get("author_username") or f"User #{comment['user_id']}")
                    c_avatar = get_avatar_src(comment.get("author_profile_picture", ""), c_author)
                    c_text = html.escape(comment.get("content", ""))
                    c_time = html.escape(format_timestamp(comment.get("created_at", "")))
                    can_del_comment = (
                        comment["user_id"] == viewer_id or viewer_role in ("admin", "moderator")
                    )

                    ccol1, ccol2 = st.columns([6, 1])
                    with ccol1:
                        st.markdown(
                            f"""
                            <div class="intra-comment">
                                <img src="{c_avatar}" class="intra-avatar-sm" alt="{c_author}" />
                                <div class="intra-comment-body">
                                    <strong>{c_author}</strong>
                                    <span class="intra-timestamp" style="margin-left:0.45rem;">{c_time}</span>
                                    <div style="margin-top:0.2rem;line-height:1.45;">{c_text}</div>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    with ccol2:
                        if can_del_comment:
                            if st.button("🗑️", key=f"{key_prefix}_del_comment_{post_id}_{c_id}", help="Delete comment"):
                                try:
                                    api_delete(f"/api/comments/{c_id}")
                                    if on_change:
                                        on_change()
                                    st.rerun()
                                except APIError as exc:
                                    st.error(exc.detail)

            with st.form(key=f"{key_prefix}_comment_form_{post_id}", clear_on_submit=True):
                c_input, c_btn = st.columns([5, 1.3])
                new_comment = c_input.text_input(
                    "Write a comment...",
                    placeholder="Add a comment...",
                    label_visibility="collapsed",
                    key=f"{key_prefix}_comment_input_{post_id}",
                )
                submitted = c_btn.form_submit_button("Post", type="primary", use_container_width=True)
                if submitted:
                    if not new_comment.strip():
                        st.warning("Please enter a comment.")
                    else:
                        try:
                            api_post(
                                f"/api/posts/{post_id}/comments",
                                json_data={"content": new_comment.strip()},
                            )
                            if on_change:
                                on_change()
                            st.rerun()
                        except APIError as exc:
                            st.error(exc.detail)
