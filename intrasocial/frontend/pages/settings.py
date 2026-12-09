"""Modern Settings page with separate glass cards for Profile, Account, LAN, Theme, and Logout."""

from __future__ import annotations

import html
from typing import Callable, Optional

import streamlit as st

from frontend.api_client import APIError, api_get, api_put, get_health_info


def render_settings_page(
    current_user: dict,
    on_logout: Optional[Callable[[], None]] = None,
) -> None:
    """Render glass cards for Profile, Account, LAN Info, Theme, Admin RBAC, and Logout."""
    st.markdown(
        """
        <div class="intra-section-title">⚙️ Settings</div>
        <div class="intra-section-sub">Customize your glass workspace, inspect LAN connectivity, and manage your account.</div>
        """,
        unsafe_allow_html=True,
    )

    uname = html.escape(current_user.get("username", "User"))
    email = html.escape(current_user.get("email", ""))
    bio = html.escape(current_user.get("bio", "") or "No bio set yet.")
    role = html.escape(current_user.get("role", "user"))

    col_left, col_right = st.columns(2, gap="medium")

    # 1. Profile Settings Card
    with col_left:
        st.markdown(
            f"""
            <div class="intra-card">
                <div style="font-weight:800;font-size:1.05rem;margin-bottom:0.4rem;">👤 Profile Settings</div>
                <div style="font-size:0.86rem;color:var(--intra-muted);margin-bottom:0.75rem;">
                    Manage your public identity, bio, and profile avatar.
                </div>
                <div style="font-size:0.88rem;line-height:1.6;">
                    <strong>Username:</strong> @{uname}<br>
                    <strong>Email:</strong> {email}<br>
                    <strong>Bio:</strong> <span style="color:var(--intra-muted);">{bio}</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("✏️ Edit Profile & Avatar", key="settings_edit_profile_btn", use_container_width=True):
            st.session_state["profile_user_id"] = current_user.get("user_id")
            st.session_state["profile_batches_loaded"] = 1
            st.session_state["current_page"] = "My Profile"
            st.rerun()

    # 2. Theme Settings Card
    with col_right:
        st.markdown(
            """
            <div class="intra-card">
                <div style="font-weight:800;font-size:1.05rem;margin-bottom:0.4rem;">🎨 Theme Settings</div>
                <div style="font-size:0.86rem;color:var(--intra-muted);">
                    Switch between Dark Glassmorphism and Light Glass aesthetics.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        current_theme = st.session_state.get("theme", "dark")
        chosen_theme = st.radio(
            "Interface Theme",
            options=["dark", "light"],
            index=0 if current_theme == "dark" else 1,
            format_func=lambda t: "🌙 Dark Glassmorphism" if t == "dark" else "☀️ Light Glass",
        )
        if chosen_theme != current_theme:
            st.session_state["theme"] = chosen_theme
            st.rerun()

    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)

    col_acc, col_lan = st.columns(2, gap="medium")

    # 3. Account Settings Card
    with col_acc:
        st.markdown(
            f"""
            <div class="intra-card">
                <div style="font-weight:800;font-size:1.05rem;margin-bottom:0.4rem;">🔐 Account Settings</div>
                <div style="font-size:0.88rem;line-height:1.6;">
                    <strong>Role:</strong> <span class="intra-role-badge" style="margin-left:0.2rem;">{role}</span><br>
                    <strong>Session:</strong> JWT Bearer Authentication Active
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        current_batch = int(st.session_state.get("feed_batch_size", 10))
        batch_size = st.select_slider(
            "Feed generator batch size",
            options=[5, 10, 15, 20],
            value=current_batch if current_batch in (5, 10, 15, 20) else 10,
        )
        if batch_size != current_batch:
            st.session_state["feed_batch_size"] = batch_size
            st.session_state["feed_batches_loaded"] = 1
            st.success(f"Feed batch size updated to {batch_size} posts.")

    # 4. LAN Information Card
    with col_lan:
        health = get_health_info()
        lan_ip = html.escape(str(health.get("lan_ip", "127.0.0.1")))
        fe_port = html.escape(str(health.get("frontend_port", 8501)))
        be_port = html.escape(str(health.get("backend_port", 8000)))
        is_online = health.get("status") == "ok"
        dot_cls = "online" if is_online else "offline"
        status_label = "Connected" if is_online else "Offline"

        st.markdown(
            f"""
            <div class="intra-card">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.5rem;">
                    <span style="font-weight:800;font-size:1.05rem;">📡 LAN Information</span>
                    <span class="intra-pill"><span class="intra-status-dot {dot_cls}"></span>{status_label}</span>
                </div>
                <div style="font-size:0.86rem;color:var(--intra-muted);margin-bottom:0.65rem;">
                    Share these URLs with devices on the same Wi-Fi or local network:
                </div>
                <div style="font-size:0.86rem;line-height:1.7;">
                    <strong>Web App:</strong> <code>http://{lan_ip}:{fe_port}</code><br>
                    <strong>REST API:</strong> <code>http://{lan_ip}:{be_port}/docs</code>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # 5. Admin RBAC Panel (only for admins)
    if current_user.get("role") == "admin":
        st.markdown(
            """
            <div class="intra-card" style="margin-top:0.5rem;">
                <div style="font-weight:800;font-size:1.05rem;margin-bottom:0.25rem;">🛡️ Admin Role Management</div>
                <div style="font-size:0.84rem;color:var(--intra-muted);">
                    Assign RBAC roles (user, moderator, admin) across registered LAN members.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        try:
            users_res = api_get("/api/users")
            users = users_res.get("users", [])
            for u in users:
                c1, c2, c3 = st.columns([2, 1.5, 1])
                c1.write(f"**{u['username']}** (`{u['role']}`)")
                new_role = c2.selectbox(
                    "Role",
                    options=["user", "moderator", "admin"],
                    index=["user", "moderator", "admin"].index(u["role"]),
                    key=f"role_select_{u['user_id']}",
                    label_visibility="collapsed",
                )
                if c3.button("Update", key=f"role_btn_{u['user_id']}", type="primary", use_container_width=True):
                    try:
                        api_put(
                            f"/api/users/{u['user_id']}/role",
                            json_data={"role": new_role},
                        )
                        st.success(f"Updated {u['username']} to {new_role}.")
                        if u["user_id"] == current_user["user_id"]:
                            st.session_state["current_user"]["role"] = new_role
                        st.rerun()
                    except APIError as exc:
                        st.error(exc.detail)
        except APIError as exc:
            st.error(exc.detail)

    # 6. Logout Glass Card
    st.markdown(
        """
        <div class="intra-card" style="margin-top:0.65rem;border-color:rgba(244,63,94,0.28);">
            <div style="font-weight:800;font-size:1.05rem;color:#F8FAFC;">🚪 Session & Logout</div>
            <div style="font-size:0.85rem;color:var(--intra-muted);margin-top:0.2rem;">
                End your active JWT session on this browser and return to the sign-in screen.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("🚪 Sign Out of IntraSocial", key="settings_logout_btn", use_container_width=True):
        if on_logout is not None:
            on_logout()
        else:
            st.session_state["auth_token"] = None
            st.session_state["current_user"] = None
        st.rerun()
