"""Home Feed page with glassmorphic composer and generator-paginated feed."""

from __future__ import annotations

import streamlit as st

from frontend.api_client import APIError, api_gather, api_post
from frontend.components.post_card import render_post_card


def _publish_post(content: str, uploaded_file) -> bool:
    image_path = ""
    if uploaded_file is not None:
        files = {
            "file": (
                uploaded_file.name,
                uploaded_file.getvalue(),
                uploaded_file.type or "image/png",
            )
        }
        upload_res = api_post("/api/posts/upload", files=files)
        image_path = upload_res.get("image_path", "")

    api_post(
        "/api/posts",
        json_data={"content": content.strip(), "image_path": image_path},
    )
    return True


def render_home_page(current_user: dict) -> None:
    """Render the Home page with glass composer and generator-paginated social feed."""
    st.markdown(
        """
        <div class="intra-section-title">🏠 Home Feed</div>
        <div class="intra-section-sub">Real-time updates, photos, and discussions across your local network.</div>
        """,
        unsafe_allow_html=True,
    )

    # Glassmorphic Create Post section at the top
    st.markdown(
        """
        <div class="intra-composer-header">
            <div>
                <div style="font-weight:700;font-size:0.96rem;">✨ Share a moment</div>
                <div style="font-size:0.8rem;color:var(--intra-muted);">Post text or images to everyone on your LAN</div>
            </div>
            <span class="intra-brand-badge">LIVE FEED</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.form("home_quick_post_form", clear_on_submit=True):
        content = st.text_area(
            "What's on your mind?",
            placeholder="Share an update, idea, or announcement with your team...",
            height=96,
            label_visibility="collapsed",
        )
        c1, c2 = st.columns([3.2, 1.2])
        uploaded_file = c1.file_uploader(
            "Attach an image (optional)",
            type=["png", "jpg", "jpeg", "gif", "webp"],
            label_visibility="collapsed",
        )
        submitted = c2.form_submit_button(
            "🚀 Publish", type="primary", use_container_width=True
        )
        if submitted:
            if not content.strip() and uploaded_file is None:
                st.warning("Please enter text or attach an image before publishing.")
            else:
                try:
                    with st.spinner("Publishing post..."):
                        _publish_post(content, uploaded_file)
                    st.success("Post published to the feed!")
                    st.session_state["feed_batches_loaded"] = 1
                    st.rerun()
                except APIError as exc:
                    st.error(exc.detail)

    batch_size = int(st.session_state.get("feed_batch_size", 10))
    batches_loaded = int(st.session_state.get("feed_batches_loaded", 1))

    top_col1, top_col2 = st.columns([4, 1.2])
    with top_col1:
        st.markdown(
            f'<div style="padding-top:0.45rem;font-size:0.82rem;color:var(--intra-muted);">⚡ Generator feed · {batch_size} posts per batch</div>',
            unsafe_allow_html=True,
        )
    with top_col2:
        if st.button("🔄 Refresh", key="home_refresh_btn", use_container_width=True):
            st.rerun()

    try:
        with st.spinner("Loading feed..."):
            paths = [
                f"/api/posts?page={p}&batch_size={batch_size}"
                for p in range(1, batches_loaded + 1)
            ]
            batch_responses = api_gather(paths)
    except APIError as exc:
        st.error(f"Could not load feed: {exc.detail}")
        return

    all_posts: list[dict] = []
    has_more = False
    total_posts = 0
    for idx, resp in enumerate(batch_responses):
        all_posts.extend(resp.get("items", []))
        total_posts = resp.get("total_posts", total_posts)
        if idx == len(batch_responses) - 1:
            has_more = bool(resp.get("has_more", False))

    if not all_posts:
        st.markdown(
            """
            <div class="intra-card" style="text-align:center;padding:2.5rem 1.5rem;">
                <div style="font-size:1.6rem;margin-bottom:0.4rem;">🌌</div>
                <div style="font-weight:700;font-size:1.05rem;">Your LAN feed is quiet</div>
                <div style="color:var(--intra-muted);font-size:0.88rem;margin-top:0.25rem;">
                    Publish the first post above to start the conversation.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    for post in all_posts:
        render_post_card(post, current_user=current_user, key_prefix="home")

    st.markdown(
        f'<div style="text-align:center;font-size:0.8rem;color:var(--intra-muted);margin:0.5rem 0;">Showing {len(all_posts)} of {total_posts} posts</div>',
        unsafe_allow_html=True,
    )
    if has_more:
        if st.button("⬇️ Load More Posts", type="primary", use_container_width=True):
            st.session_state["feed_batches_loaded"] = batches_loaded + 1
            st.rerun()
