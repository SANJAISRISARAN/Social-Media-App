"""Dedicated glassmorphic Create Post page."""

from __future__ import annotations

import html
import streamlit as st

from frontend.api_client import APIError, api_post


def render_create_post_page(current_user: dict) -> None:
    """Render the dedicated Create Post page with text input, image upload, and preview."""
    uname = html.escape(current_user["username"])
    st.markdown(
        f"""
        <div class="intra-section-title">✍️ Create Post</div>
        <div class="intra-section-sub">Publishing to the LAN feed as @{uname}</div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div class="intra-composer-header">
            <div>
                <div style="font-weight:700;">Compose New Post</div>
                <div style="font-size:0.8rem;color:var(--intra-muted);">Supports rich text and PNG / JPG / GIF / WEBP images up to 5 MB</div>
            </div>
            <span class="intra-brand-badge">STUDIO</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.form("dedicated_create_post_form", clear_on_submit=True):
        content = st.text_area(
            "Post Content",
            placeholder="Share thoughts, project updates, photos, or announcements with everyone on your LAN...",
            height=160,
            max_chars=2000,
        )
        uploaded_file = st.file_uploader(
            "Upload Image (PNG, JPG, GIF, WEBP — max 5 MB)",
            type=["png", "jpg", "jpeg", "gif", "webp"],
        )

        if uploaded_file is not None:
            st.image(uploaded_file, caption="Image Preview", use_container_width=True)

        publish = st.form_submit_button(
            "🚀 Publish Post", type="primary", use_container_width=True
        )
        if publish:
            if not content.strip() and uploaded_file is None:
                st.warning("Please write some text or upload an image.")
            else:
                try:
                    with st.spinner("Uploading and publishing..."):
                        image_path = ""
                        if uploaded_file is not None:
                            files = {
                                "file": (
                                    uploaded_file.name,
                                    uploaded_file.getvalue(),
                                    uploaded_file.type or "image/png",
                                )
                            }
                            up = api_post("/api/posts/upload", files=files)
                            image_path = up.get("image_path", "")

                        api_post(
                            "/api/posts",
                            json_data={
                                "content": content.strip(),
                                "image_path": image_path,
                            },
                        )
                    st.success("✅ Your post is live on IntraSocial!")
                    st.session_state["feed_batches_loaded"] = 1
                except APIError as exc:
                    st.error(exc.detail)

    if st.button("🏠 Go to Home Feed", use_container_width=True):
        st.session_state["current_page"] = "Home"
        st.rerun()
