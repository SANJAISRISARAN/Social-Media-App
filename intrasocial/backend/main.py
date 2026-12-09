"""FastAPI application entry point for IntraSocial."""

from __future__ import annotations

import socket
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Ensure `intrasocial/` is on sys.path whether run from root or inside intrasocial/
_BACKEND_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _BACKEND_DIR.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from backend.api import comments, messages, posts, users
from backend.config import settings
from backend.database import async_init_db


def get_local_lan_ip() -> str:
    """Detect the host machine's active LAN IPv4 address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.ensure_directories()
    await async_init_db()
    yield


app = FastAPI(
    title="IntraSocial REST API",
    description="LAN-based internal social media platform backend.",
    version="1.0.0",
    lifespan=lifespan,
)

_cors_wildcard = settings.CORS_ORIGINS == ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=not _cors_wildcard,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

settings.ensure_directories()

app.include_router(users.router)
app.include_router(posts.router)
app.include_router(comments.router)
app.include_router(messages.router)


@app.get("/uploads/{subdir}/{filename}", tags=["Media"])
async def serve_uploaded_file(subdir: str, filename: str) -> FileResponse:
    """Serve uploaded profile and post images safely for all LAN devices."""
    if subdir not in ("profiles", "posts"):
        raise HTTPException(status_code=404, detail="Upload category not found.")
    base_dir = (settings.UPLOAD_DIR / subdir).resolve()
    target = (base_dir / filename).resolve()
    if not target.is_relative_to(base_dir) or not target.is_file():
        raise HTTPException(status_code=404, detail="Image not found.")
    return FileResponse(target)


@app.get("/api/health", tags=["System"])
async def health_check() -> dict:
    """Health and LAN connectivity diagnostic endpoint."""
    lan_ip = get_local_lan_ip()
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "lan_ip": lan_ip,
        "backend_port": settings.BACKEND_PORT,
        "frontend_port": settings.FRONTEND_PORT,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "backend.main:app",
        host=settings.BACKEND_HOST,
        port=settings.BACKEND_PORT,
        reload=False,
    )
