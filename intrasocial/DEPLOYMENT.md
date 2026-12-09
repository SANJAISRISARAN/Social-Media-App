# IntraSocial Deployment Guide (LAN, Mobile Hotspot & Ubuntu VPS)

This beginner-friendly guide walks you step-by-step through running **IntraSocial** locally, sharing it across laptops via a Wi-Fi / Mobile Hotspot (Phase 1), and deploying it to a public **Ubuntu VPS** with Docker and automatic HTTPS via **Caddy** (Phase 2).

---

## 1. How to Run the Application Locally (Windows)

Open PowerShell in `intrasocial/`:

```powershell
cd intrasocial
pip install -r requirements.txt
Copy-Item .env.example .env
```

Start the FastAPI backend and Streamlit frontend in two PowerShell terminals (or run the single launcher):

- **Terminal 1 (Backend on `0.0.0.0:8000`):**
  ```powershell
  .\scripts\start_backend.ps1
  ```
- **Terminal 2 (Frontend on `0.0.0.0:8501`):**
  ```powershell
  .\scripts\start_frontend.ps1
  ```
- **Or launch both together:**
  ```powershell
  .\scripts\start_lan.ps1
  ```

Open in your browser: `http://localhost:8501`

---

## 2. How to Deploy on a LAN (Wi-Fi / Ethernet)

1. Run `.\scripts\start_lan.ps1` on the host Windows PC.
2. Find your host PC's IPv4 address:
   ```powershell
   ipconfig
   ```
   Look for **IPv4 Address** under your active Wi-Fi adapter (e.g., `192.168.1.42` or `10.198.73.86`).
3. Allow inbound TCP ports `8501` and `8000` in Windows Defender Firewall (run PowerShell **as Administrator**):
   ```powershell
   New-NetFirewallRule -DisplayName "IntraSocial Frontend" -Direction Inbound -LocalPort 8501 -Protocol TCP -Action Allow
   New-NetFirewallRule -DisplayName "IntraSocial Backend"  -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow
   ```
4. Share `http://<HOST_IP>:8501` with any device on the same network. All devices share the same SQLite database and `uploads/` folder on the host PC.

---

## 3. How to Connect Other Laptops Through a Mobile Hotspot

1. **Create the Hotspot:**
   - Enable **Mobile Hotspot** on your phone (or Windows **Settings → Network & internet → Mobile hotspot**).
2. **Connect All Devices:**
   - Connect the **host laptop** (running IntraSocial) and the **other laptops/phones** to that **exact same hotspot Wi-Fi**.
3. **Avoid Duplicate Streamlit Processes:**
   - Use `.\scripts\start_lan.ps1` (it checks ports `8000` and `8501` before starting so duplicate Streamlit/Uvicorn servers are not spawned).
4. **Set Network Profile to Private (Windows):**
   - On the host laptop, set the hotspot Wi-Fi connection profile to **Private** (`Settings → Network & internet → Wi-Fi → <Hotspot Name> → Network profile type: Private`) so Windows Firewall does not block incoming LAN traffic.
5. **Find Hotspot IP & Connect:**
   - Run `ipconfig` on the host laptop (Windows Mobile Hotspot typically assigns an address like `192.168.137.1` or `172.20.10.x` on phone hotspots).
   - On the other laptops, open a browser and visit:
     ```text
     http://<HOST_HOTSPOT_IP>:8501
     ```

---

## 4. How to Create an Ubuntu VPS (Public Cloud)

1. Sign up with a cloud provider (DigitalOcean, Hetzner, Linode, AWS Lightsail, or Vultr).
2. Create a new server:
   - **OS:** Ubuntu 24.04 LTS (or 22.04 LTS)
   - **Size:** At least 1–2 vCPU, 2 GB RAM, 25+ GB SSD
   - **Authentication:** Add your SSH public key
3. Connect from your Windows PowerShell terminal:
   ```powershell
   ssh root@<YOUR_VPS_IP>
   ```
4. Enable the Ubuntu firewall (allow SSH, HTTP, and HTTPS **only** — do **not** open port `8000` or `8501` publicly):
   ```bash
   sudo ufw allow OpenSSH
   sudo ufw allow 80/tcp
   sudo ufw allow 443/tcp
   sudo ufw enable
   sudo ufw status
   ```

---

## 5. How to Install Docker on Ubuntu VPS

Run on the Ubuntu VPS:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg

sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
docker --version
docker compose version
```

---

## 6. How to Upload the Project Through GitHub

1. **On your Windows PC** (verify `.gitignore` blocks `.env`, `.env.prod`, `*.db`, and `uploads/`):
   ```powershell
   cd intrasocial
   git init
   git status
   git add .
   git commit -m "Prepare IntraSocial for LAN and Docker deployment"
   git branch -M main
   git remote add origin https://github.com/<YOUR_USER>/intrasocial.git
   git push -u origin main
   ```
2. **On the Ubuntu VPS:**
   ```bash
   sudo apt-get install -y git
   git clone https://github.com/<YOUR_USER>/intrasocial.git
   cd intrasocial
   ```

---

## 7. How to Configure Production Environment Variables

On the Ubuntu VPS inside `intrasocial/`:

```bash
cp .env.prod.example .env.prod
openssl rand -hex 32
```

Edit `.env.prod` (`nano .env.prod`) and set:

```dotenv
ENVIRONMENT=production
SECRET_KEY=<PASTE_64_CHAR_HEX_KEY_FROM_OPENSSL>
DATABASE_PATH=/app/data/intrasocial.db
UPLOAD_DIR=/app/uploads
API_BASE_URL=http://backend:8000
DOMAIN=social.yourdomain.com
CORS_ORIGINS=https://social.yourdomain.com
```

> **Security Note:** Never commit `.env` or `.env.prod` to GitHub, and keep `chmod 600 .env.prod`.

---

## 8. How to Configure a Domain

1. Log in to your domain registrar (Cloudflare, Namecheap, GoDaddy, etc.).
2. Create an **A Record**:
   - **Host / Name:** `social` (or `@` for root domain)
   - **Value / Target:** `<YOUR_VPS_IP>`
   - **TTL:** Automatic / 300s
3. Wait 1–5 minutes and verify DNS propagation from your PC or VPS:
   ```bash
   nslookup social.yourdomain.com
   ```

---

## 9. How to Configure Caddy and HTTPS

`Caddyfile` is already configured in `intrasocial/Caddyfile`:
- Reads `{$DOMAIN:localhost}` from `.env.prod`.
- Automatically obtains and renews free **Let's Encrypt TLS certificates** over ports `80` and `443`.
- Proxies all HTTP and WebSocket (`/_stcore/stream`) traffic to `frontend:8501`.
- Keeps `backend:8000` isolated on the internal Docker bridge network `intrasocial_net` (never exposed publicly).

---

## 10. How to Start and Stop Containers

On the Ubuntu VPS inside `intrasocial/`:

- **Build and start in detached mode:**
  ```bash
  docker compose up -d --build
  ```
- **Check container health status:**
  ```bash
  docker compose ps
  ```
- **Stop containers (preserves `db_data` and `uploads_data` volumes):**
  ```bash
  docker compose down
  ```
- **Restart containers:**
  ```bash
  docker compose restart
  ```

---

## 11. How to View Logs

```bash
# All services (live stream)
docker compose logs -f

# Specific service logs
docker compose logs -f backend
docker compose logs -f frontend
docker compose logs -f caddy
```

---

## 12. How to Back Up and Restore the Database

### A. SQLite Hot Backup & Restore (Local / LAN)
Uses Python's online `sqlite3.Connection.backup()` API (safe while WAL mode is active):

```powershell
# Create timestamped backup in intrasocial/backups/
python scripts/backup_db.py

# Restore from a backup (automatically saves a pre-restore snapshot first)
python scripts/backup_db.py --restore .\backups\intrasocial_backup_YYYYMMDD_HHMMSS.db
```

### B. Docker Volume Backup & Restore (Ubuntu VPS)
```bash
# Back up SQLite DB from running backend container
docker compose exec backend python scripts/backup_db.py --source /app/data/intrasocial.db --output-dir /app/data/backups
docker cp intrasocial-backend:/app/data/backups ./backups_host

# Back up uploads volume
docker run --rm -v intrasocial_uploads_data:/data -v "$(pwd)":/backup alpine \
  tar czf /backup/uploads_backup_$(date +%Y%m%d).tar.gz -C /data .
```

### C. Non-Destructive SQLite → PostgreSQL Migration (Optional for Larger Scale)
1. Install `psycopg[binary]` and provision a PostgreSQL database on the VPS (`CREATE DATABASE intrasocial;`).
2. Inspect the SQLite source read-only (`--dry-run`):
   ```bash
   python scripts/migrate_sqlite_to_postgres.py --sqlite-path /path/to/intrasocial.db --dry-run
   ```
3. Run the migration (never modifies or deletes the SQLite `.db` file):
   ```bash
   python scripts/migrate_sqlite_to_postgres.py \
     --sqlite-path /path/to/intrasocial.db \
     --pg-dsn "postgresql://intrasocial_user:STRONG_PASS@localhost:5432/intrasocial"
   ```
   *(Note: The application runtime itself currently executes SQLite queries via `aiosqlite`/`sqlite3`; migrating to PostgreSQL at runtime also requires a PostgreSQL query adapter if you switch away from SQLite.)*

---

## 13. How to Update the Deployed Application

On the Ubuntu VPS:

```bash
cd intrasocial
# 1. Back up database first
docker compose exec backend python scripts/backup_db.py --source /app/data/intrasocial.db --output-dir /app/data/backups

# 2. Pull latest changes from GitHub
git pull origin main

# 3. Rebuild and restart containers without deleting persistent volumes
docker compose up -d --build
```

