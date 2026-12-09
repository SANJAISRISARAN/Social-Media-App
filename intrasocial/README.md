# IntraSocial – LAN & Cloud-Ready Internal Social Media Platform

**IntraSocial** is a modern, full-stack internal social media platform built for teams, classrooms, labs, and households connected to the same local network (LAN / Mobile Hotspot) or deployed on an Ubuntu VPS via Docker + Caddy HTTPS. It combines a **FastAPI** asynchronous REST API, **SQLite** persistent relational storage, and a dark glassmorphic **Streamlit** web interface.

> **Deployment Guide:** See [DEPLOYMENT.md](./DEPLOYMENT.md) for complete step-by-step instructions covering local Windows startup, Mobile Hotspot LAN sharing, Docker Compose, Caddy HTTPS, Ubuntu VPS setup, and database backup/migration.

---

## Project Structure

```text
intrasocial/
├── backend/
│   ├── main.py                  # FastAPI entry point, LAN IP detection, media serving
│   ├── config.py                # Environment & path configuration
│   ├── database.py              # SQLite schema initialization (WAL mode) & async/sync helpers
│   ├── models.py                # OOP models: User, Post, Comment, Message
│   ├── schemas.py               # Pydantic request/response validation schemas
│   ├── auth.py                  # Bcrypt hashing, JWT sessions, token revocation, upload validation
│   ├── decorators.py            # @login_required, @admin_required, @permission_required
│   ├── api/
│   │   ├── users.py             # Auth, user directory, profile updates, avatars, RBAC roles
│   │   ├── posts.py             # Generator feed, CRUD posts, image upload, likes
│   │   ├── comments.py          # Post comments CRUD
│   │   └── messages.py          # Private messaging, conversations, unread tracking
│   └── services/
│       ├── feed_service.py      # Python generator feed pagination (yield)
│       └── async_service.py     # AsyncIO concurrent queries (asyncio.gather, aiosqlite, httpx, aiohttp)
├── frontend/
│   ├── app.py                   # Streamlit entry point & auth/session router
│   ├── api_client.py            # Async HTTPX client + LAN-safe image rendering
│   ├── components/
│   │   ├── navbar.py            # Top status bar with LAN IP & unread count
│   │   ├── sidebar.py           # Sidebar navigation & theme switcher
│   │   └── post_card.py         # Interactive post cards (like, comment, edit, delete)
│   ├── pages/
│   │   ├── home.py              # Quick composer + paginated generator feed
│   │   ├── explore.py           # User directory & search
│   │   ├── messages.py          # Discord/Messenger-style private chat
│   │   ├── profile.py           # User profile, stats, avatar upload, edit profile
│   │   ├── create_post.py       # Dedicated post & image publisher
│   │   └── settings.py          # Theme, batch size, LAN info, admin RBAC panel
│   └── styles/
│       └── style.css            # Custom responsive social UI styling
├── uploads/
│   ├── profiles/                # Uploaded profile avatars
│   └── posts/                   # Uploaded post images
├── scripts/
│   └── seed_dev_users.py        # Optional dev-only sample users script
├── tests/                       # Pytest unit & integration test suite
├── .env.example
└── requirements.txt
```

---

## Installation & Setup

### 1. Navigate to the Project Directory
```bash
cd intrasocial
```

### 2. (Recommended) Create & Activate a Virtual Environment
**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables
```bash
# Windows PowerShell
Copy-Item .env.example .env

# macOS / Linux
cp .env.example .env
```
Edit `.env` and set a strong random `SECRET_KEY`.

### 5. Database Initialization
The SQLite database (`intrasocial.db`) and tables (`users`, `posts`, `comments`, `likes`, `messages`) are automatically initialized in WAL mode when the FastAPI backend starts. You can also initialize it manually:
```bash
python -c "from backend.database import init_db; init_db()"
```

*(Optional, development only)* Seed sample users (`admin`, `alice`, `bob`):
```bash
python scripts/seed_dev_users.py
```

---

## Running the Application (LAN-Ready)

Open **two terminals** inside `intrasocial/`:

### Terminal 1 — Start FastAPI Backend (`0.0.0.0:8000`)
```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```
- API Docs (Swagger UI): `http://127.0.0.1:8000/docs`
- Health & LAN Check: `http://127.0.0.1:8000/api/health`

### Terminal 2 — Start Streamlit Frontend (`0.0.0.0:8501`)
```bash
streamlit run frontend/app.py --server.address 0.0.0.0 --server.port 8501
```
- Local Browser: `http://localhost:8501`

---

## LAN Connectivity & Firewall Guide

### 1. Find Your Host Computer's Local IP Address
- **Windows:** Open Command Prompt / PowerShell and run:
  ```powershell
  ipconfig
  ```
  Look for **IPv4 Address** under your active Wi-Fi or Ethernet adapter (e.g., `192.168.1.42`).
- **macOS:**
  ```bash
  ipconfig getifaddr en0
  ```
- **Linux:**
  ```bash
  hostname -I
  ```
- IntraSocial also automatically detects and displays the LAN IP in the top navbar and in **Settings → LAN Access Information**.

### 2. Connect from Other Devices on the Same Wi-Fi / LAN
On any laptop, tablet, or phone connected to the same local network, open a browser and visit:
```text
http://<HOST_LAN_IP>:8501
```
For example: `http://192.168.1.42:8501`.

### 3. Firewall & Port Configuration
Allow inbound TCP traffic on ports **8501** (Streamlit UI) and **8000** (FastAPI REST API if clients call the API directly):
- **Windows Defender Firewall (Run PowerShell as Administrator):**
  ```powershell
  New-NetFirewallRule -DisplayName "IntraSocial Frontend" -Direction Inbound -LocalPort 8501 -Protocol TCP -Action Allow
  New-NetFirewallRule -DisplayName "IntraSocial Backend" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow
  ```
- **Linux (UFW):**
  ```bash
  sudo ufw allow 8501/tcp
  sudo ufw allow 8000/tcp
  ```

---

## Mandatory Python Concepts Implemented

| Concept | File | Implementation Details |
| :--- | :--- | :--- |
| **Object-Oriented Programming** | `backend/models.py` | `User`, `Post`, `Comment`, and `Message` classes with private attributes, `@property` validation, bcrypt password verification, RBAC permission checks, `add_like()`/`remove_like()`, `mark_as_read()`, and object relationships. |
| **Custom Decorators** | `backend/decorators.py` | `@login_required`, `@admin_required`, and `@permission_required(permission)` implemented with `functools.wraps` supporting both sync and async functions, applied directly to FastAPI routes. |
| **Python Generators** | `backend/services/feed_service.py` | `generate_feed(user_id, batch_size=10)` and `async_generate_feed(...)` using `yield` with SQL `LIMIT`/`OFFSET` batching so feeds load incrementally without loading all posts into memory. |
| **AsyncIO Concurrency** | `backend/services/async_service.py`, `frontend/api_client.py` | Non-blocking SQLite queries via `aiosqlite` and concurrent execution via `asyncio.gather()` (`fetch_home_context_concurrently`, `fetch_user_profile_concurrently`, `fetch_messaging_hub_concurrently`, `api_get_concurrent` via `httpx`, plus `aiohttp_fetch_json`). |
| **REST API (FastAPI)** | `backend/api/*.py`, `backend/main.py` | Modular routers for Auth, Users, Posts, Likes, Comments, and Messages with Pydantic validation, HTTP status codes, JWT bearer auth, and image serving. |

---

## Running Tests

```bash
cd intrasocial
pytest -v
```
