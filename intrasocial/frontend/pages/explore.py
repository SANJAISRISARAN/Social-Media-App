"""Explore Users discovery page with glassmorphic user cards."""

from __future__ import annotations

import html
import streamlit as st

from frontend.api_client import APIError, api_get, get_avatar_src


def render_explore_page(current_user: dict) -> None:
    """Render the registered users directory with glass cards, search, and DM actions."""
    st.markdown(
        """
        <div class="intra-section-title">🧭 Explore Users</div>
        <div class="intra-section-sub">Discover teammates and start private conversations on your LAN.</div>
        """,
        unsafe_allow_html=True,
    )

    search_query = st.text_input(
        "Search users by username or bio",
        placeholder="🔍 Search by username or bio...",
        key="explore_search_input",
        label_visibility="collapsed",
    )

    try:
        with st.spinner("Loading user directory..."):
            data = api_get("/api/users", params={"search": search_query.strip()})
    except APIError as exc:
        st.error(f"Failed to load users: {exc.detail}")
        return

    users = data.get("users", [])
    if not users:
        st.markdown(
            """
            <div class="intra-card" style="text-align:center;padding:2rem;">
                <div style="font-weight:700;">No matching users found</div>
                <div style="color:var(--intra-muted);font-size:0.86rem;margin-top:0.25rem;">
                    Try a different username or clear the search filter.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    cols = st.columns(2, gap="medium")
    for idx, user in enumerate(users):
        uid = user["user_id"]
        uname = html.escape(user.get("username", "User"))
        bio = html.escape(user.get("bio", "") or "No bio provided yet.")
        role = html.escape(user.get("role", "user"))
        post_count = int(user.get("post_count", 0))
        avatar_src = get_avatar_src(user.get("profile_picture", ""), uname)
        is_self = uid == current_user["user_id"]

        with cols[idx % 2]:
            st.markdown(
                f"""
                <div class="intra-card">
                    <div class="intra-author-row">
                        <div class="intra-avatar-ring">
                            <img src="{avatar_src}" class="intra-avatar" alt="{uname}" />
                        </div>
                        <div style="min-width:0;flex:1;">
                            <div class="intra-author-name">
                                {uname}
                                <span class="intra-role-badge">{role}</span>
                            </div>
                            <div class="intra-timestamp">{post_count} posts</div>
                        </div>
                    </div>
                    <div style="margin-top:0.8rem; font-size:0.88rem; color:var(--intra-muted); min-height:2.5rem; line-height:1.45;">
                        {bio}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            b1, b2 = st.columns(2)
            with b1:
                if st.button(
                    "👤 View Profile",
                    key=f"explore_view_{uid}",
                    use_container_width=True,
                ):
                    st.session_state["profile_user_id"] = uid
                    st.session_state["profile_batches_loaded"] = 1
                    st.session_state["current_page"] = "My Profile"
                    st.rerun()
            with b2:
                if not is_self:
                    if st.button(
                        "💬 Message",
                        key=f"explore_msg_{uid}",
                        type="primary",
                        use_container_width=True,
                    ):
                        st.session_state["active_chat_partner_id"] = uid
                        st.session_state["current_page"] = "Messages"
                        st.rerun()
                else:
                    st.button(
                        "✦ That's You",
                        key=f"explore_self_{uid}",
                        disabled=True,
                        use_container_width=True,
                    )
