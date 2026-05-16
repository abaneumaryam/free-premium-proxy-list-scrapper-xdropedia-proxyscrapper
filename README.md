<div align="center">

<!-- LOGO / HEADER -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/-%F0%9F%9B%B8%20Proxy%20Scraper-050508?style=for-the-badge&labelColor=050508&color=4ade80&logoColor=4ade80">
  <img src="https://img.shields.io/badge/-%F0%9F%9B%B8%20Proxy%20Scraper-f8fafc?style=for-the-badge&labelColor=f1f5f9&color=16a34a" alt="Proxy Scraper">
</picture>

# 🛸 XDROPEDIA Proxy Scraper

**A production-grade, multi-source free proxy scraper with a public proxy list web UI and REST API.**

Scrapes **37 sources** (12 GitHub + 25 websites), tests every proxy concurrently, and serves a beautiful, filterable public proxy list — ready to fork and deploy anywhere.

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/License-MIT-4ade80?style=flat-square)](LICENSE)
[![Sources](https://img.shields.io/badge/Sources-37%20providers-a78bfa?style=flat-square)](README.md#-proxy-sources)
[![Protocols](https://img.shields.io/badge/Protocols-HTTP%20%7C%20HTTPS%20%7C%20SOCKS4%20%7C%20SOCKS5-22d3ee?style=flat-square)](README.md#-protocol-support)

---

**[Live Demo →](https://xdropedia.com/free-premium-proxy-list)** &nbsp;|&nbsp;
**[JSON API →](https://xdropedia.com/api/proxy-list)** &nbsp;|&nbsp;
**[Quick Start →](#-quick-start)** &nbsp;|&nbsp;
**[Python SDK →](#-python-sdk)**

---

> 🔗 **Powered by [xdropedia.com/free-premium-proxy-list](https://xdropedia.com/free-premium-proxy-list)** — the live proxy list that inspired this open-source release.

</div>

---

## 📋 Table of Contents

- [Overview](#-overview)
- [Features](#-features)
- [Proxy Sources](#-proxy-sources)
- [Protocol Support](#-protocol-support)
- [Quick Start](#-quick-start)
- [Configuration](#-configuration)
- [Python SDK](#-python-sdk)
- [REST API Reference](#-rest-api-reference)
- [Admin Dashboard](#-admin-dashboard)
- [Deploy to Production](#-deploy-to-production)
- [Fork & Integrate](#-fork--integrate)
- [How It Works](#-how-it-works)
- [Contributing](#-contributing)
- [License](#-license)

---

## 🔭 Overview

This repository extracts the **proxy scraper and public proxy list** from the [xdropedia.com](https://xdropedia.com/free-premium-proxy-list) toolset into a **standalone, forkable project** that anyone can:

- 🚀 **Deploy as a standalone website** — a fully functional public proxy list page
- 🐍 **Use as a Python library** — drop `proxy_manager.py` into any project
- 🌐 **Consume via REST API** — JSON and plain-text endpoints ready to go
- 🔌 **Embed in any scraper** — rotating proxy pool with auto-refresh and scoring

The scraper pulls from **37 sources**, validates every IP, tests every proxy concurrently across multiple test URLs, and persists the working pool in a local SQLite database that survives restarts.

---

## ✨ Features

### 🔍 Scraping Engine
- **37 proxy sources** — 12 GitHub repositories + 25 web-scraped sites
- **Concurrent fetching** — all sources fetched in parallel using `ThreadPoolExecutor`
- **Concurrent testing** — up to 50 workers test proxies simultaneously
- **Smart deduplication** — proxies seen across multiple sources are never tested twice
- **Auto-refresh** — background thread refreshes the pool every 60 minutes (configurable)
- **IP validation** — filters out private IPs (RFC-1918), loopback, link-local, and broadcast ranges
- **Protocol auto-detection** — probes unknown-type proxies across SOCKS5 → SOCKS4 → HTTPS → HTTP
- **Batch country lookup** — uses `ip-api.com/batch` (100 IPs per request) to enrich country data

### 🏆 Proxy Scoring & Quality Control
- **Weighted scoring algorithm** — `win_rate × 100 - latency × 0.1`
- **Per-protocol latency thresholds** — HTTP/HTTPS ≤ 2,000ms; SOCKS4/5 ≤ 5,000ms (higher overhead)
- **Failure tracking** — proxies accumulating ≥ 3 consecutive failures are blacklisted
- **`mark_good()` / `mark_bad()` feedback** — caller rewards or penalizes proxies based on real usage
- **Balanced per-type pool** — up to 500 proxies per protocol type (HTTP/HTTPS/SOCKS4/SOCKS5)
- **Full DB replace on refresh** — stale/dead proxies are never retained across cycles

### 🌐 Web UI
- **Beautiful public proxy list page** — dark-themed, filterable, sortable
- **Real-time stats bar** — alive count, per-protocol breakdown, average latency
- **Filters** — by protocol, country, IP search, and sort order
- **One-click copy** — click any row to copy the `protocol://ip:port` string
- **Export buttons** — download as plain `.txt` or `.json`
- **Pagination** — 50 proxies per page, full navigation

### ⚡ REST API
- `GET /api/proxy-list` — paginated, filterable JSON proxy list
- `GET /api/proxy-list.txt` — plain-text one-proxy-per-line format
- `GET /api/stats` — pool statistics (alive count, by type, avg latency)
- `GET /health` — health check
- `POST /api/admin/proxy-refresh` — trigger manual refresh (admin token required)

### 🛡️ Admin Dashboard
- Token-protected admin panel at `/admin`
- Pool statistics: alive/dead/total, average latency, per-type breakdown
- Manual refresh trigger with force-clear option
- List all 37 scraping sources
- Top 10 proxy table by latency

---

## 📡 Proxy Sources

### 🐙 GitHub Sources (12)

These are plain-text `ip:port` lists maintained by the community and updated frequently:

| Source | Protocol |
|--------|----------|
| `TheSpeedX/PROXY-List` | HTTP, HTTPS, SOCKS4, SOCKS5 |
| `monosans/proxy-list` | HTTP, HTTPS, SOCKS4, SOCKS5 |
| `clarketm/proxy-list` | HTTP |
| `proxifly/free-proxy-list` | HTTP |
| `zloi-user/hideip.me` | HTTP |
| `hookzof/socks5_list` | SOCKS5 |

### 🌐 Web-Scraped Sources (25)

The scraper includes dedicated parsers for each of these sites:

| Site | Parser Type |
|------|-------------|
| geonode.com | JSON API (multi-page, 500/page) |
| proxyscrape.com | Text API (all protocols) |
| free-proxy-list.net | HTML table |
| proxiware.com | JSON API + HTML fallback |
| iproyal.com | HTML table |
| advanced.name | HTML table |
| proxydb.net | Paginated HTML table |
| hide.mn | HTML table |
| nodemaven.com | HTML table |
| proxyrack.com | Plain text + HTML fallback |
| proxylite.com | JSON + HTML fallback |
| databay.com | HTML table |
| proxybros.com | HTML table |
| okkproxy.com | HTML table |
| proxy-tools.com | Per-protocol HTML |
| lumiproxy.com | HTML table |
| roundproxies.com | HTML table |
| geonix.com | HTML table |
| proxyway.com | JSON + HTML fallback |
| spys.one | Per-type HTML |
| proxy5.net | Plain text API |
| floppydata.com | JSON + HTML fallback |
| proxynova.com | HTML table + regex fallback |
| freeproxy.world | Paginated HTML table |
| pubproxy.com | JSON API (rate-limited, free tier) |

> **Web scraping can be disabled** via the admin settings: set `proxy_web_scraping: false` in `settings.json`. Only GitHub sources will be used.

---

## 🔌 Protocol Support

| Protocol | Supported | Notes |
|----------|-----------|-------|
| **HTTP** | ✅ | Most common; works with standard `requests` |
| **HTTPS** | ✅ | Tunneled HTTP proxy for HTTPS traffic |
| **SOCKS4** | ✅ | Requires `PySocks` (`pip install requests[socks]`) |
| **SOCKS5** | ✅ | Requires `PySocks`; used as `socks5h://` (remote DNS) |

> **Note:** SOCKS4/SOCKS5 proxies require the `PySocks` package. Without it, SOCKS proxies cannot be tested and will be skipped. Install with `pip install requests[socks] PySocks`.

---

## 🚀 Quick Start

### Prerequisites

- Python 3.10 or higher
- pip

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/YOUR_USERNAME/proxy-scraper.git
cd proxy-scraper

# 2. Install dependencies
pip install -r requirements.txt

# 3. (Optional) Copy and edit environment variables
cp .env.example .env
# Edit .env: set ADMIN_TOKEN, SITE_NAME, SITE_URL

# 4. Start the server
python app.py
```

The server starts at **http://localhost:8000**.

On first run, it will immediately begin fetching and testing proxies from all 37 sources. This takes approximately **5–15 minutes** depending on your network speed. The pool is persisted to `proxy_scraper.db` so subsequent restarts load instantly.

### CLI Options

```bash
python app.py --host 0.0.0.0 --port 8080    # custom host/port
python app.py --reload                        # hot-reload (dev mode)
python app.py --no-auto-refresh               # disable background refresh
```

### Run the proxy manager standalone (no server)

```bash
# Test the proxy manager directly — fetches, tests, and shows top proxies
python proxy_manager.py

# Force refresh even if DB has data
python proxy_manager.py --force-refresh

# GitHub sources only (skip web scraping)
python proxy_manager.py --github-only

# Show top 20 proxies
python proxy_manager.py --top 20
```

---

## ⚙️ Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `ADMIN_TOKEN` | `changeme` | Token for admin endpoints — **change this in production** |
| `DB_PATH` | `./proxy_scraper.db` | Path to SQLite database |
| `PORT` | `8000` | Server port |
| `SITE_NAME` | `ProxyScraper` | Display name in the UI |
| `SITE_URL` | `http://localhost:8000` | Your public URL (for export links and canonical tags) |

### Runtime Configuration (`settings.json`)

The following settings can be changed at runtime without restarting the app:

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| `proxy_web_scraping` | bool | `true` | Enable/disable web scraping (GitHub-only if false) |
| `proxy_refresh_interval` | int | `60` | Minutes between auto-refresh cycles (min: 15) |

Create `settings.json` in the project root:

```json
{
  "proxy_web_scraping": true,
  "proxy_refresh_interval": 60
}
```

### Database Configuration

The proxy pool is stored in a SQLite database (`proxy_scraper.db` by default). For production deployments, set `DB_PATH` to a persistent volume path:

```bash
export DB_PATH=/data/proxy_scraper.db   # Railway / Render volumes
```

---

## 🐍 Python SDK

Use `proxy_manager.py` as a drop-in Python library — **no server needed**.

### Installation

Copy `proxy_manager.py` into your project, then install the dependencies:

```bash
pip install requests requests[socks] PySocks beautifulsoup4 lxml
```

### Basic Usage

```python
from proxy_manager import get_manager

# Get the singleton proxy manager (auto-refreshes every 60 min)
pm = get_manager()

# Get a random working proxy (dict compatible with requests.get(proxies=...))
proxy = pm.get()

import requests
response = requests.get("https://httpbin.org/ip", proxies=proxy, timeout=10)
print(response.json())  # → {"origin": "203.0.113.42"}
```

### Protocol-Specific Proxy

```python
# Prefer SOCKS5
proxy = pm.get(prefer_type="socks5")

# Prefer HTTP only
proxy = pm.get(prefer_type="http")

# Any available protocol (default)
proxy = pm.get(prefer_type="any")
```

### Feedback Loop (Improves Quality Over Time)

```python
proxy = pm.get()

try:
    r = requests.get("https://example.com", proxies=proxy, timeout=10)
    pm.mark_good(proxy["http"])   # ✅ Rewards — increases proxy score
except Exception:
    pm.mark_bad(proxy["http"])    # ❌ Penalizes — decreases score; 3 failures → blacklisted
```

### Retry Loop Pattern

```python
from proxy_manager import get_manager
import requests

pm = get_manager()

def fetch_with_rotation(url, max_tries=5):
    for attempt in range(max_tries):
        proxy = pm.get()
        try:
            r = requests.get(url, proxies=proxy, timeout=10)
            r.raise_for_status()
            pm.mark_good(proxy["http"])
            return r
        except Exception as e:
            print(f"Attempt {attempt+1} failed: {e}")
            pm.mark_bad(proxy["http"])
    return None

result = fetch_with_rotation("https://httpbin.org/get")
```

### Pool Statistics

```python
pm = get_manager()

# In-memory status
status = pm.status()
print(status)
# {
#   "alive": 1234,
#   "dead": 56,
#   "blacklisted": 12,
#   "by_type": {"http": 400, "https": 300, "socks5": 350, "socks4": 184},
#   "last_refresh_min_ago": 12.3,
#   "avg_latency_ms": 487
# }

# Database stats (persisted across restarts)
from proxy_manager import _get_pool_stats_from_db, get_last_refreshed
db_stats = _get_pool_stats_from_db()
last_refresh = get_last_refreshed()   # ISO 8601 timestamp
```

### Manual Refresh

```python
from proxy_manager import get_manager

pm = get_manager()

# Trigger a full refresh (blocking — takes 5–15 min)
count = pm.refresh(verbose=True)
print(f"Refresh complete: {count} working proxies")
```

### Query the Database Directly

```python
from proxy_manager import get_public_proxy_list

# Get 20 SOCKS5 proxies sorted by latency
result = get_public_proxy_list(
    proxy_type="socks5",
    sort="latency",
    per_page=20,
    page=1,
    country="United States",   # optional country filter
)

print(f"Total SOCKS5: {result['total']}")
for proxy in result["proxies"]:
    print(f"{proxy['ip']}:{proxy['port']} — {proxy['latency_ms']}ms — {proxy['country']}")
```

---

## 📡 REST API Reference

All API endpoints return JSON. No authentication is required for public endpoints.

### `GET /api/proxy-list`

Returns a paginated, filtered list of working proxies.

**Query Parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `type` | string | `all` | Protocol filter: `all` \| `http` \| `https` \| `socks4` \| `socks5` |
| `sort` | string | `latency` | Sort order: `latency` \| `score` \| `type` \| `country` |
| `page` | int | `1` | Page number (1-based) |
| `per_page` | int | `50` | Results per page (1–200) |
| `country` | string | `""` | Country name filter (partial match, case-insensitive) |
| `search` | string | `""` | IP prefix or port search |

**Example Request:**

```bash
curl "https://your-deployment.com/api/proxy-list?type=socks5&sort=latency&per_page=10"
```

**Example Response:**

```json
{
  "proxies": [
    {
      "ip": "203.0.113.42",
      "port": "1080",
      "type": "SOCKS5",
      "latency_ms": 312,
      "country": "Germany",
      "url": "socks5h://203.0.113.42:1080",
      "score": 97.5
    }
  ],
  "total": 847,
  "page": 1,
  "per_page": 10,
  "pages": 85,
  "last_refreshed": "2026-05-16T08:31:00Z"
}
```

---

### `GET /api/proxy-list.txt`

Plain-text format — one `protocol://ip:port` per line. Compatible with tools that accept proxy list files.

**Query Parameters:**

| Parameter | Default | Description |
|-----------|---------|-------------|
| `type` | `all` | Protocol filter |
| `sort` | `latency` | Sort order |
| `limit` | `500` | Maximum proxies to return (max 500) |

**Example:**

```bash
curl "https://your-deployment.com/api/proxy-list.txt?type=http&limit=100" -o proxies.txt
```

**Response format:**

```
http://1.2.3.4:8080
http://5.6.7.8:3128
socks5h://9.10.11.12:1080
```

---

### `GET /api/stats`

Returns pool statistics without the full proxy list.

```bash
curl "https://your-deployment.com/api/stats"
```

```json
{
  "alive": 1234,
  "dead": 56,
  "total": 1290,
  "by_type": {
    "http": 412,
    "https": 298,
    "socks5": 341,
    "socks4": 183
  },
  "avg_latency_ms": 487,
  "last_refreshed": "2026-05-16T08:31:00Z",
  "powered_by": "https://xdropedia.com/free-premium-proxy-list"
}
```

---

### `GET /health`

Simple health check — returns HTTP 200 if the service is running.

```bash
curl "https://your-deployment.com/health"
# → {"status": "ok", "proxy_pool": 1234}
```

---

### Admin Endpoints

All admin endpoints require an `Authorization: Bearer <ADMIN_TOKEN>` header.

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/admin/proxy-status` | Detailed pool status + sample proxies |
| `POST` | `/api/admin/proxy-refresh` | Trigger a full refresh (runs in background) |
| `POST` | `/api/admin/proxy-refresh?force=true` | Force-clear DB before refresh |
| `GET` | `/api/admin/sources` | List all 37 scraping sources |

**Trigger refresh:**

```bash
curl -X POST "https://your-deployment.com/api/admin/proxy-refresh" \
     -H "Authorization: Bearer your-admin-token"
```

---

## 🖥️ Admin Dashboard

The admin panel is available at `/admin`. Open it in your browser and enter your `ADMIN_TOKEN`.

**Features:**
- 📊 Real-time pool statistics (alive, dead, total, average latency)
- 📈 Per-protocol breakdown bar chart (HTTP / HTTPS / SOCKS4 / SOCKS5)
- ⚡ One-click refresh button — triggers a full 37-source scrape + test cycle
- ⚠️ Force refresh — clears the database before refreshing (useful for a clean slate)
- 🔍 Top 10 proxies table (sorted by latency)
- 📡 Full source list — shows all 37 GitHub and web sources
- 📋 Activity log with timestamps

---

## 🚢 Deploy to Production

### Railway

```bash
# 1. Install Railway CLI
npm install -g @railway/cli

# 2. Login and initialize
railway login
railway init

# 3. Set environment variables
railway variables set ADMIN_TOKEN=your-secure-token
railway variables set SITE_NAME="My Proxy List"
railway variables set SITE_URL=https://your-app.railway.app
railway variables set DB_PATH=/data/proxy_scraper.db

# 4. Add a persistent volume at /data (in Railway dashboard)

# 5. Deploy
railway up
```

### Render

```yaml
# render.yaml
services:
  - type: web
    name: proxy-scraper
    runtime: python
    buildCommand: pip install -r requirements.txt
    startCommand: python app.py
    envVars:
      - key: ADMIN_TOKEN
        generateValue: true
      - key: DB_PATH
        value: /var/data/proxy_scraper.db
    disk:
      name: proxy-data
      mountPath: /var/data
      sizeGB: 1
```

### Docker

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
ENV DB_PATH=/data/proxy_scraper.db
CMD ["python", "app.py", "--host", "0.0.0.0"]
```

```bash
docker build -t proxy-scraper .
docker run -p 8000:8000 \
  -e ADMIN_TOKEN=your-token \
  -v proxy_data:/data \
  proxy-scraper
```

### VPS / cPanel

```bash
# Install dependencies
pip install -r requirements.txt --break-system-packages

# Run with gunicorn (production WSGI server)
pip install gunicorn
gunicorn app:app -w 2 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000

# Or use a systemd service (create /etc/systemd/system/proxy-scraper.service)
```

---

## 🔧 Fork & Integrate

### Use in an existing Python project

1. Copy `proxy_manager.py` into your project directory.
2. Install dependencies: `pip install requests requests[socks] PySocks beautifulsoup4 lxml`
3. Import and use:

```python
from proxy_manager import get_manager

pm = get_manager()
proxy = pm.get()
# Use proxy with requests, httpx, aiohttp, etc.
```

### Use the REST API from any language

**JavaScript / Node.js:**

```javascript
const response = await fetch("https://your-deployment.com/api/proxy-list?type=socks5&per_page=20");
const data = await response.json();
console.log(`Found ${data.total} SOCKS5 proxies`);
data.proxies.forEach(p => console.log(`${p.ip}:${p.port} — ${p.latency_ms}ms`));
```

**curl / Shell:**

```bash
# Get 10 fastest HTTP proxies
curl -s "https://your-deployment.com/api/proxy-list.txt?type=http&limit=10"

# Use a proxy from the list in a curl command
PROXY=$(curl -s "https://your-deployment.com/api/proxy-list.txt?type=http&limit=1")
curl -x "$PROXY" https://httpbin.org/ip
```

**PHP:**

```php
$response = file_get_contents("https://your-deployment.com/api/proxy-list?type=http&per_page=10");
$data = json_decode($response, true);
foreach ($data["proxies"] as $proxy) {
    echo "{$proxy['ip']}:{$proxy['port']} — {$proxy['latency_ms']}ms\n";
}
```

---

## ⚙️ How It Works

### Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         proxy_manager.py                         │
│                                                                   │
│  ┌─────────────┐   ┌──────────────────┐   ┌─────────────────┐  │
│  │ GitHub      │   │ Web Sources      │   │ IP Validation   │  │
│  │ Sources     │   │ (25 sites)       │   │ + Deduplication │  │
│  │ (12 repos)  │   │ JSON/HTML/CSV    │   │                 │  │
│  └──────┬──────┘   └───────┬──────────┘   └────────┬────────┘  │
│         └─────────────────┬┘                        │           │
│                            ▼                        │           │
│                 ┌─────────────────────┐             │           │
│                 │ Raw Proxy Pool      │◄────────────┘           │
│                 │ (50k+ candidates)   │                         │
│                 └──────────┬──────────┘                         │
│                            │ ThreadPoolExecutor (50 workers)    │
│                            ▼                                    │
│                 ┌─────────────────────┐                         │
│                 │ Concurrent Testing  │                         │
│                 │ HTTP/SOCKS, 3 URLs  │                         │
│                 │ Latency scoring     │                         │
│                 └──────────┬──────────┘                         │
│                            │                                    │
│                            ▼                                    │
│                 ┌─────────────────────┐                         │
│                 │ SQLite DB           │                         │
│                 │ proxy_scraper.db    │                         │
│                 │ (2,000 max entries) │                         │
│                 └─────────────────────┘                         │
└─────────────────────────────────────────────────────────────────┘
                            │
                ┌───────────┼───────────┐
                ▼           ▼           ▼
           FastAPI      REST API    Python SDK
           Web UI       /api/*      get_manager()
```

### Refresh Cycle

1. **Fetch** — All 37 sources are fetched concurrently. GitHub sources return plain text; web sources are parsed via dedicated HTML/JSON parsers.
2. **Validate** — IPs are validated (no private/loopback/link-local ranges). Ports must be 1–65535. Duplicates are discarded.
3. **Country Enrichment** — Proxies without country info are batch-looked up via `ip-api.com/batch` (100 IPs per request).
4. **Concurrent Test** — Every unique proxy is tested across 3 reliable test URLs using `ThreadPoolExecutor(max_workers=50)`. Latency is measured.
5. **Score & Filter** — Proxies exceeding latency thresholds are dropped. Score is calculated: `win_rate × 100 - latency × 0.1`.
6. **Balance** — Up to 500 best proxies per protocol type are selected (prevents HTTP drowning out SOCKS5).
7. **Persist** — Full DB replace: old pool is deleted, new pool is inserted atomically. `last_refreshed` timestamp is recorded.

### Proxy Scoring

```
score = (wins / (wins + fails)) × 100 - latency_ms × 0.1
```

Proxies with `score < 0` or `fails ≥ 3` are excluded from rotation. The weighted random selection gives higher-scoring proxies proportionally more requests.

---

## 🤝 Contributing

Contributions are welcome! Here's how to help:

1. **Add a new proxy source** — Add a parser function in `proxy_manager.py` following the `_ws_*` pattern and register it in `WEB_SOURCES` and `_WS_FN_MAP`.
2. **Improve the UI** — Edit `templates/proxy_list.html` or `templates/admin.html`.
3. **Fix bugs** — Open an issue or submit a PR.
4. **Test coverage** — Unit tests for parser functions are very welcome.

### Development Setup

```bash
git clone https://github.com/YOUR_USERNAME/proxy-scraper.git
cd proxy-scraper
pip install -r requirements.txt
python app.py --reload   # hot-reload enabled
```

---

## 📄 License

MIT License — free to use, modify, and distribute. See [LICENSE](LICENSE).

---

<div align="center">

**Built with ❤️ and open-sourced from [xdropedia.com](https://xdropedia.com)**

🔗 Live proxy list: **[xdropedia.com/free-premium-proxy-list](https://xdropedia.com/free-premium-proxy-list)**

*Updated every 30 minutes · 2,000+ tested proxies · HTTP · HTTPS · SOCKS4 · SOCKS5*

</div>
