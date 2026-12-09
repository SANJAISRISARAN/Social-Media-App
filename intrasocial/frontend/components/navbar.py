"""Floating glass top navigation bar component for IntraSocial."""

from __future__ import annotations

import html
from typing import Optional

import streamlit as st

from frontend.api_client import get_avatar_src, get_health_info


def render_navbar(
    unread_count: int = 0,
    current_user: Optional[dict] = None,
) -> None:
    """Render the floating dark-glass top navigation bar."""
    health = get_health_info()
    is_online = health.get("status") == "ok"
    lan_ip = html.escape(str(health.get("lan_ip", "127.0.0.1")))
    port = html.escape(str(health.get("frontend_port", 8501)))
    theme = st.session_state.get("theme", "dark")
    theme_label = "🌙 Dark Glass" if theme == "dark" else "☀️ Light Glass"

    status_dot_cls = "online" if is_online else "offline"
    status_text = "Connected" if is_online else "Offline"

    unread_html = (
        f'<span class="intra-unread-badge">💬 {unread_count} unread</span>'
        if unread_count > 0
        else '<span class="intra-pill">💬 0 unread</span>'
    )

    user_html = ""
    if current_user:
        uname = html.escape(current_user.get("username", "User"))
        avatar_src = get_avatar_src(current_user.get("profile_picture", ""), uname)
        user_html = (
            '<div class="intra-nav-sep"></div>'
            '<span class="intra-pill" style="padding:0.2rem 0.65rem 0.2rem 0.25rem;">'
            f'<span class="intra-avatar-ring" style="padding:1.5px;">'
            f'<img src="{avatar_src}" class="intra-avatar-sm" style="width:24px;height:24px;border:none;" alt="{uname}" />'
            "</span>"
            f"<span>@{uname}</span>"
            "</span>"
        )

    st.markdown(
        f"""
        <div class="intra-navbar">
            <div class="intra-brand">
                <span class="intra-logo-mark">✦</span>
                <span>IntraSocial</span>
                <span class="intra-brand-badge">LAN</span>
            </div>
            <div class="intra-nav-meta">
                <span class="intra-pill">
                    <span class="intra-status-dot {status_dot_cls}"></span>
                    <span>{status_text}</span>
                </span>
                <span class="intra-pill">📡 {lan_ip}:{port}</span>
                <div class="intra-nav-sep"></div>
                {unread_html}
                <span class="intra-pill">{theme_label}</span>
                {user_html}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
