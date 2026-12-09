"""Frontend REST API client with AsyncIO concurrent requests and LAN-safe image rendering."""

from __future__ import annotations

import asyncio
import base64
import html
import mimetypes
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx
import streamlit as st

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
_APP_ROOT = Path(__file__).resolve().parent.parent
_UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(_APP_ROOT / "uploads"))).resolve()


class APIError(Exception):
    """Raised when the FastAPI backend returns an error response."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _headers(token: Optional[str] = None) -> dict[str, str]:
    tok = token or st.session_state.get("auth_token")
    return {"Authorization": f"Bearer {tok}"} if tok else {}


def _extract_error(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict) and "detail" in data:
            detail = data["detail"]
            if isinstance(detail, list):
                return "; ".join(str(d.get("msg", d)) for d in detail)
            return str(detail)
    except Exception:
        pass
    return resp.text or f"HTTP {resp.status_code}"


def _run_async(coro: Any) -> Any:
    """Execute an async coroutine safely from Streamlit's synchronous execution thread."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    # Fallback if an event loop is already active
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


async def _async_request(
    method: str,
    path: str,
    token: Optional[str] = None,
    **kwargs: Any,
) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(base_url=API_BASE_URL, timeout=15.0) as client:
            resp = await client.request(method, path, headers=_headers(token), **kwargs)
    except httpx.RequestError as exc:
        raise APIError(
            503,
            f"Cannot reach the backend server at {API_BASE_URL}. Please ensure FastAPI is running.",
        ) from exc
    if resp.status_code >= 400:
        raise APIError(resp.status_code, _extract_error(resp))
    return resp.json()


async def _async_gather_gets(
    paths: list[str],
    token: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Fetch multiple API endpoints concurrently using asyncio.gather and httpx.AsyncClient."""
    headers = _headers(token)
    try:
        async with httpx.AsyncClient(base_url=API_BASE_URL, timeout=15.0) as client:
            responses = await asyncio.gather(
                *(client.get(p, headers=headers) for p in paths)
            )
    except httpx.RequestError as exc:
        raise APIError(
            503,
            f"Cannot reach the backend server at {API_BASE_URL}. Please ensure FastAPI is running.",
        ) from exc
    results: list[dict[str, Any]] = []
    for resp in responses:
        if resp.status_code >= 400:
            raise APIError(resp.status_code, _extract_error(resp))
        results.append(resp.json())
    return results


def api_get(path: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    return _run_async(_async_request("GET", path, params=params))


def api_post(
    path: str,
    json_data: Optional[dict[str, Any]] = None,
    files: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    return _run_async(_async_request("POST", path, json=json_data, files=files))


def api_put(path: str, json_data: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    return _run_async(_async_request("PUT", path, json=json_data))


def api_delete(path: str) -> dict[str, Any]:
    return _run_async(_async_request("DELETE", path))


def api_gather(paths: list[str]) -> list[dict[str, Any]]:
    """Run multiple GET calls concurrently via asyncio.gather()."""
    return _run_async(_async_gather_gets(paths))


@st.cache_data(ttl=15, show_spinner=False)
def get_health_info() -> dict[str, Any]:
    try:
        return api_get("/api/health")
    except Exception:
        return {"status": "offline", "lan_ip": "127.0.0.1", "backend_port": 8000, "frontend_port": 8501}


@st.cache_data(ttl=300, show_spinner=False)
def _load_image_data_uri(image_path: str) -> str:
    """Convert an uploaded image path into a base64 data URI so all LAN clients render it cleanly."""
    if not image_path:
        return ""
    if image_path.startswith("data:image/"):
        return image_path

    raw_bytes: Optional[bytes] = None
    mime_type, _ = mimetypes.guess_type(image_path)
    mime_type = mime_type or "image/png"

    rel = image_path.lstrip("/")
    if rel.startswith("uploads/"):
        rel_sub = rel[len("uploads/"):]
    else:
        rel_sub = rel
    local_candidate = (_UPLOAD_DIR / rel_sub).resolve()
    if local_candidate.is_relative_to(_UPLOAD_DIR) and local_candidate.is_file():
        raw_bytes = local_candidate.read_bytes()
    else:
        try:
            with httpx.Client(base_url=API_BASE_URL, timeout=10.0) as client:
                resp = client.get(image_path)
                if resp.status_code == 200:
                    raw_bytes = resp.content
                    mime_type = resp.headers.get("content-type", mime_type).split(";")[0]
        except Exception:
            return ""

    if not raw_bytes:
        return ""
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def default_avatar_data_uri(username: str) -> str:
    """Generate a crisp circular SVG initials avatar as a data URI."""
    initial = html.escape((username or "U")[0].upper())
    palette = ["#5865F2", "#E1306C", "#00A884", "#F59E0B", "#8B5CF6", "#0EA5E9"]
    color = palette[sum(ord(c) for c in (username or "U")) % len(palette)]
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96">'
        f'<rect width="96" height="96" rx="48" fill="{color}"/>'
        f'<text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" '
        f'fill="#ffffff" font-family="Segoe UI, Arial, sans-serif" font-size="42" font-weight="700">'
        f"{initial}</text></svg>"
    )
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def get_avatar_src(profile_picture: str, username: str) -> str:
    """Return a data URI for the user's profile picture or a fallback SVG avatar."""
    if profile_picture:
        uri = _load_image_data_uri(profile_picture)
        if uri:
            return uri
    return default_avatar_data_uri(username)


def get_post_image_src(image_path: str) -> str:
    """Return a data URI for an uploaded post image."""
    return _load_image_data_uri(image_path)


def format_timestamp(iso_str: str) -> str:
    """Format an ISO timestamp into a human-friendly local display string."""
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        local_dt = dt.astimezone()
        now = datetime.now(timezone.utc).astimezone()
        diff = now - local_dt
        seconds = int(diff.total_seconds())
        if seconds < 60:
            return "Just now"
        if seconds < 3600:
            return f"{seconds // 60}m ago"
        if seconds < 86400:
            return f"{seconds // 3600}h ago"
        return local_dt.strftime("%b %d, %Y · %I:%M %p")
    except Exception:
        return iso_str
