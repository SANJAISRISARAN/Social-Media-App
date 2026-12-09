"""IntraSocial Streamlit Web Application Entry Point (Dark Glassmorphism UI)."""

from __future__ import annotations

import html
import sys
from pathlib import Path

# Ensure `intrasocial/` is importable regardless of launch CWD
_FRONTEND_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _FRONTEND_DIR.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import streamlit as st

from frontend.api_client import APIError, api_get, api_post, get_health_info
from frontend.components.navbar import render_navbar
from frontend.components.sidebar import render_sidebar
from frontend.pages.create_post import render_create_post_page
from frontend.pages.explore import render_explore_page
from frontend.pages.home import render_home_page
from frontend.pages.messages import render_messages_page
from frontend.pages.profile import render_profile_page
from frontend.pages.settings import render_settings_page

st.set_page_config(
    page_title="IntraSocial · LAN Social Network",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _inject_theme_and_styles() -> None:
    theme = st.session_state.get("theme", "dark")
    if theme == "dark":
        vars_css = """
        :root {
            --intra-bg: #080B16;
            --intra-bg-2: #0D1224;
            --intra-sidebar-bg: rgba(13, 18, 36, 0.72);
            --intra-glass: rgba(255, 255, 255, 0.045);
            --intra-glass-strong: rgba(255, 255, 255, 0.065);
            --intra-border: rgba(255, 255, 255, 0.12);
            --intra-accent: #8B5CF6;
            --intra-accent-2: #06B6D4;
            --intra-highlight: #A78BFA;
            --intra-text: #F8FAFC;
            --intra-muted: #94A3B8;
            --intra-success: #22C55E;
            --intra-danger: #F43F5E;
            --intra-orb-purple: rgba(139, 92, 246, 0.20);
            --intra-orb-blue: rgba(59, 130, 246, 0.16);
            --intra-orb-cyan: rgba(6, 182, 212, 0.16);
        }
        """
    else:
        vars_css = """
        :root {
            --intra-bg: #EEF2FF;
            --intra-bg-2: #E2E8F0;
            --intra-sidebar-bg: rgba(255, 255, 255, 0.74);
            --intra-glass: rgba(255, 255, 255, 0.58);
            --intra-glass-strong: rgba(255, 255, 255, 0.78);
            --intra-border: rgba(15, 23, 42, 0.12);
            --intra-accent: #8B5CF6;
            --intra-accent-2: #06B6D4;
            --intra-highlight: #7C3AED;
            --intra-text: #0F172A;
            --intra-muted: #475569;
            --intra-success: #22C55E;
            --intra-danger: #F43F5E;
            --intra-orb-purple: rgba(139, 92, 246, 0.14);
            --intra-orb-blue: rgba(59, 130, 246, 0.12);
            --intra-orb-cyan: rgba(6, 182, 212, 0.12);
        }
        """

    css_path = _FRONTEND_DIR / "styles" / "style.css"
    custom_css = css_path.read_text(encoding="utf-8") if css_path.exists() else ""
    st.markdown(f"<style>{vars_css}\n{custom_css}</style>", unsafe_allow_html=True)


def _init_session_defaults() -> None:
    defaults = {
        "auth_token": None,
        "current_user": None,
        "current_page": "Home",
        "theme": "dark",
        "feed_batch_size": 10,
        "feed_batches_loaded": 1,
        "profile_batches_loaded": 1,
        "profile_user_id": None,
        "active_chat_partner_id": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _handle_logout() -> None:
    try:
        if st.session_state.get("auth_token"):
            api_post("/api/logout")
    except Exception:
        pass
    st.session_state["auth_token"] = None
    st.session_state["current_user"] = None
    st.session_state["current_page"] = "Home"
    st.session_state["profile_user_id"] = None
    st.session_state["active_chat_partner_id"] = None
    st.session_state["feed_batches_loaded"] = 1
    st.session_state["profile_batches_loaded"] = 1


def _render_auth_screen() -> None:
    health = get_health_info()
    lan_ip = html.escape(str(health.get("lan_ip", "127.0.0.1")))
    fe_port = html.escape(str(health.get("frontend_port", 8501)))
    is_online = health.get("status") == "ok"
    dot_cls = "online" if is_online else "offline"

    _, center_col, _ = st.columns([1, 1.55, 1])
    with center_col:
        st.markdown(
            f"""
            <div class="intra-card" style="text-align:center; padding: 2rem 1.6rem;">
                <div class="intra-logo-mark" style="width:52px;height:52px;font-size:1.5rem;margin:0 auto 0.8rem auto;border-radius:16px;">✦</div>
                <div style="font-size:2rem; font-weight:800; letter-spacing:-0.03em;
                            background: linear-gradient(135deg, #F8FAFC 20%, #A78BFA 70%, #06B6D4 100%);
                            -webkit-background-clip: text; -webkit-text-fill-color: transparent;">
                    IntraSocial
                </div>
                <div style="color:var(--intra-muted); margin-top:0.35rem; font-size:0.94rem;">
                    Private LAN Social Network · Dark Glass Experience
                </div>
                <div style="margin-top:0.9rem; display:flex; justify-content:center; gap:0.5rem; flex-wrap:wrap;">
                    <span class="intra-pill">
                        <span class="intra-status-dot {dot_cls}"></span>
                        <span>{"API Connected" if is_online else "API Offline"}</span>
                    </span>
                    <span class="intra-pill">📡 http://{lan_ip}:{fe_port}</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if not is_online:
            st.error(
                "⚠️ FastAPI backend is not reachable. Start the backend server first "
                "(`uvicorn backend.main:app --host 0.0.0.0 --port 8000`)."
            )

        tab_login, tab_register = st.tabs(["🔐 Sign In", "✨ Create Account"])

        with tab_login:
            with st.form("login_form"):
                identifier = st.text_input("Username or Email")
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Sign In", type="primary", use_container_width=True):
                    if not identifier.strip() or not password:
                        st.warning("Please enter both username/email and password.")
                    else:
                        try:
                            with st.spinner("Authenticating..."):
                                res = api_post(
                                    "/api/login",
                                    json_data={
                                        "username_or_email": identifier.strip(),
                                        "password": password,
                                    },
                                )
                            st.session_state["auth_token"] = res["access_token"]
                            st.session_state["current_user"] = res["user"]
                            st.session_state["current_page"] = "Home"
                            st.rerun()
                        except APIError as exc:
                            st.error(exc.detail)

        with tab_register:
            with st.form("register_form"):
                username = st.text_input(
                    "Username",
                    help="3–32 characters (letters, numbers, _, ., -)",
                )
                email = st.text_input("Email")
                password = st.text_input("Password (min 6 characters)", type="password")
                bio = st.text_area("Short Bio (optional)", max_chars=300)
                if st.form_submit_button("Create Account", type="primary", use_container_width=True):
                    if not username.strip() or not email.strip() or not password:
                        st.warning("Username, email, and password are required.")
                    else:
                        try:
                            with st.spinner("Creating your account..."):
                                res = api_post(
                                    "/api/register",
                                    json_data={
                                        "username": username.strip(),
                                        "email": email.strip(),
                                        "password": password,
                                        "bio": bio.strip(),
                                    },
                                )
                            st.session_state["auth_token"] = res["access_token"]
                            st.session_state["current_user"] = res["user"]
                            st.session_state["current_page"] = "Home"
                            st.success("Account created! Welcome to IntraSocial.")
                            st.rerun()
                        except APIError as exc:
                            st.error(exc.detail)


def main() -> None:
    _init_session_defaults()
    _inject_theme_and_styles()

    if not st.session_state.get("auth_token") or not st.session_state.get("current_user"):
        _render_auth_screen()
        return

    current_user = st.session_state["current_user"]

    unread_count = 0
    try:
        unread_res = api_get("/api/messages/unread-count")
        unread_count = int(unread_res.get("unread_count", 0))
    except APIError as exc:
        if exc.status_code == 401:
            _handle_logout()
            st.rerun()
        st.warning(exc.detail)

    render_navbar(unread_count=unread_count, current_user=current_user)
    selected_page = render_sidebar(
        current_user=current_user,
        unread_count=unread_count,
        on_logout=_handle_logout,
    )

    if selected_page == "Home":
        render_home_page(current_user)
    elif selected_page == "Explore Users":
        render_explore_page(current_user)
    elif selected_page == "Messages":
        render_messages_page(current_user)
    elif selected_page == "My Profile":
        render_profile_page(current_user)
    elif selected_page == "Create Post":
        render_create_post_page(current_user)
    elif selected_page == "Settings":
        render_settings_page(current_user, on_logout=_handle_logout)
    else:
        render_home_page(current_user)


if __name__ == "__main__":
    main()
