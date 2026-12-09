"""Glassmorphic sidebar navigation component for IntraSocial."""

from __future__ import annotations

import html
from typing import Callable

import streamlit as st

from frontend.api_client import get_avatar_src

NAV_ITEMS = [
    ("Home", "🏠  Home"),
    ("Explore Users", "🧭  Explore"),
    ("Create Post", "✍️  Create Post"),
    ("Messages", "💬  Messages"),
    ("My Profile", "👤  My Profile"),
    ("Settings", "⚙️  Settings"),
    ("Logout", "🚪  Logout"),
]


def render_sidebar(
    current_user: dict,
    unread_count: int,
    on_logout: Callable[[], None],
) -> str:
    """Render the glass sidebar navigation with user profile card anchored at the bottom."""
    with st.sidebar:
        st.markdown(
            """
            <div class="intra-sidebar-brand">
                <div class="intra-sidebar-title">✦ IntraSocial</div>
                <span class="intra-brand-badge" style="font-size:0.64rem;">GLASS</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        active_page = st.session_state.get("current_page", "Home")
        for key, label in NAV_ITEMS:
            display = label
            if key == "Messages" and unread_count > 0:
                display = f"{label}  •  {unread_count}"
            btn_type = "primary" if active_page == key else "secondary"
            if st.button(display, key=f"nav_{key}", use_container_width=True, type=btn_type):
                if key == "Logout":
                    on_logout()
                    st.rerun()
                else:
                    st.session_state["current_page"] = key
                    if key == "My Profile":
                        st.session_state["profile_user_id"] = current_user.get("user_id")
                        st.session_state["profile_batches_loaded"] = 1
                    st.rerun()

        st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)

        theme = st.session_state.get("theme", "dark")
        toggle_label = "☀️  Light Glass" if theme == "dark" else "🌙  Dark Glass"
        if st.button(toggle_label, key="sidebar_theme_toggle", use_container_width=True):
            st.session_state["theme"] = "light" if theme == "dark" else "dark"
            st.rerun()

        # User profile glass card at the bottom of the sidebar
        avatar_src = get_avatar_src(
            current_user.get("profile_picture", ""),
            current_user.get("username", "User"),
        )
        username = html.escape(current_user.get("username", "User"))
        role = html.escape(current_user.get("role", "user"))
        bio = html.escape(current_user.get("bio", "") or "Connected to IntraSocial LAN")

        st.markdown(
            f"""
            <div class="intra-sidebar-profile">
                <div class="intra-author-row">
                    <div class="intra-avatar-ring">
                        <img src="{avatar_src}" class="intra-avatar" alt="{username}" />
                    </div>
                    <div style="min-width:0;">
                        <div class="intra-author-name" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
                            {username}
                        </div>
                        <span class="intra-role-badge" style="margin-left:0;margin-top:0.2rem;">{role}</span>
                    </div>
                </div>
                <div style="margin-top:0.65rem; font-size:0.8rem; color:var(--intra-muted); line-height:1.4;">
                    {bio}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    return st.session_state.get("current_page", "Home")
