<div align="center">

<img src="https://img.shields.io/badge/XDROPEDIA-Proxy%20Scraper-4ade80?style=for-the-badge&labelColor=050508&color=4ade80" alt="XDROPEDIA Proxy Scraper">

# XDROPEDIA Proxy Scraper

**Production-grade free proxy scraper — 37 sources, auto-tested, public web UI & REST API.**

Scrapes **50+ providers** (38 GitHub + 25 websites), tests every proxy concurrently across HTTP · HTTPS · SOCKS4 · SOCKS5, and serves a filterable public proxy list. Ready to fork, self-host, or embed in any Python project.

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/License-MIT-4ade80?style=flat-square)](LICENSE)
[![GitHub Repo](https://img.shields.io/badge/GitHub-abaneumaryam%2Fxdropedia--free--premium--proxy--scraper-181717?style=flat-square&logo=github)](https://github.com/abaneumaryam/xdropedia-free-premium-proxy-scraper)
[![Sources](https://img.shields.io/badge/Sources-50%2B%20providers-a78bfa?style=flat-square)](#-proxy-sources)
[![Protocols](https://img.shields.io/badge/Protocols-HTTP%20·%20HTTPS%20·%20SOCKS4%20·%20SOCKS5-22d3ee?style=flat-square)](#-protocol-support)

---

**[⭐ Star on GitHub](https://github.com/abaneumaryam/xdropedia-free-premium-proxy-scraper)** &nbsp;|&nbsp;
**[🌐 Live Demo](https://xdropedia.com/free-premium-proxy-list)** &nbsp;|&nbsp;
**[📡 JSON API](https://xdropedia.com/api/proxy-list)** &nbsp;|&nbsp;
**[🚀 Quick Start](#-quick-start)** &nbsp;|&nbsp;
**[🐍 Python SDK](#-python-sdk)**

---

> 🔗 **Powered by [xdropedia.com/free-premium-proxy-list](https://xdropedia.com/free-premium-proxy-list)** — live proxy list updated every 30 minutes with 2,000+ tested proxies.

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

**XDROPEDIA Proxy Scraper** is the open-source engine behind [xdropedia.com/free-premium-proxy-list](https://xdropedia.com/free-premium-proxy-list), extracted into a standalone forkable repository.

Anyone can use it to:

- 🚀 **Self-host a public proxy list** — deploy and get a live, filterable proxy page instantly
- 🐍 **Drop into any Python project** — one import, rotating proxy pool with auto-refresh
- 🌐 **Consume via REST API** — JSON and plain-text endpoints, no auth required
- 🔌 **Embed in a scraper** — weighted rotation, failure tracking, SOCKS5 support

The scraper fetches from **50+ sources**, validates every IP, tests every proxy concurrently, and stores the working pool in SQLite — surviving restarts with zero cold-start delay.

**GitHub:** [github.com/abaneumaryam/xdropedia-free-premium-proxy-scraper](https://github.com/abaneumaryam/xdropedia-free-premium-proxy-scraper)

---


## 📸 Screenshots

### 🌐 Public Proxy List
![XDROPEDIA Public Proxy List — HTTP HTTPS SOCKS4 SOCKS5](screenshots/proxy-list.jpg)

### 🛡️ Admin Dashboard
![XDROPEDIA Admin Dashboard](screenshots/admin-dashboard.jpg)

---
## ✨ Features

### 🔍 Scraping Engine
- **50+ proxy sources** — 38 GitHub repositories + 25 web-scraped sites
- **Concurrent fetching** — all sources fetched in parallel with `ThreadPoolExecutor`
- **Concurrent testing** — 50 workers test proxies simultaneously
- **Smart deduplication** — proxies seen across multiple sources are tested only once
- **Auto-refresh** — background thread refreshes the pool every 60 minutes (configurable)
- **IP validation** — filters private IPs (RFC-1918), loopback, link-local, and broadcast ranges
- **Protocol auto-detection** — probes unknown-type proxies across SOCKS5 → SOCKS4 → HTTPS → HTTP
- **Batch country lookup** — uses `ip-api.com/batch` (100 IPs per request) for country enrichment

### 🏆 Proxy Scoring & Quality Control
- **Improved scoring v2** — `win_rate × 100 - log10(latency) × 15 + confidence_bonus` (logarithmic penalty, fairer for high-latency reliable proxies)
- **Per-protocol latency thresholds** — HTTP ≤ 2,000ms · HTTPS ≤ 3,000ms · SOCKS4/5 ≤ 5,000ms
- **Failure tracking** — proxies with ≥ 3 consecutive failures are blacklisted
- **Feedback API** — `mark_good()` / `mark_bad()` improve pool quality over time
- **Balanced per-type pool** — up to 600 proxies per protocol type, equally weighted
- **Recency-aware rotation** — proxies used in last 10s get 70% weight reduction, spreading load across the pool
- **Full DB replace on refresh** — dead proxies are never retained across cycles

### 🌐 Web UI
- Dark-themed public proxy list — filterable, sortable, paginated
- Real-time stats bar — alive count, per-protocol breakdown, average latency
- Filter by protocol, country, IP, and sort order
- One-click copy — copies `protocol://ip:port` to clipboard
- Export as `.txt` or `.json`

### ⚡ REST API
- `GET /api/proxy-list` — paginated JSON proxy list
- `GET /api/proxy-list.txt` — plain text, one proxy per line
- `GET /api/stats` — pool statistics
- `GET /health` — health check
- `POST /api/admin/proxy-refresh` — manual refresh (admin token required)

### 🛡️ Admin Dashboard
- Token-protected panel at `/admin` — browser-side auth form, no token in URL
- Live pool stats with per-protocol bar chart
- One-click refresh and force-clear
- All 37 sources listed
- Top 10 fastest proxies table

---

## 📡 Proxy Sources

### 🐙 GitHub Sources (12)

| Source | Protocols |
|--------|-----------|
| `TheSpeedX/PROXY-List` | HTTP, HTTPS, SOCKS4, SOCKS5 |
| `monosans/proxy-list` | HTTP, HTTPS, SOCKS4, SOCKS5 |
| `proxifly/free-proxy-list` | HTTP, SOCKS4, SOCKS5 |
| `roosterkid/openproxylist` | HTTPS, SOCKS4, SOCKS5 |
| `mmpx12/proxy-list` | HTTP, HTTPS, SOCKS4, SOCKS5 |
| `ShiftyTR/Proxy-List` | HTTP, HTTPS, SOCKS4, SOCKS5 |
| `ErcinDedeoglu/proxies` | HTTP, HTTPS, SOCKS4, SOCKS5 |
| `zloi-user/hideip.me` | HTTP, HTTPS, SOCKS4, SOCKS5 |
| `jetkai/proxy-list` | HTTP, HTTPS, SOCKS4, SOCKS5 |
| `sunny9577/proxy-scraper` | HTTP, SOCKS5 |
| `hookzof/socks5_list` | SOCKS5 |
| `clarketm/proxy-list` | HTTP |

### 🌐 Web-Scraped Sources (25)

| Site | Parser |
|------|--------|
| geonode.com | JSON API (multi-page, 500/page) |
| proxyscrape.com | Text API (HTTP, HTTPS, SOCKS4, SOCKS5) |
| free-proxy-list.net | HTML table |
| proxiware.com | JSON API + HTML fallback |
| iproyal.com | HTML table |
| advanced.name | Per-protocol HTML (HTTP, HTTPS, SOCKS4, SOCKS5) |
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
| spys.one | Per-type plain-text export |
| proxy5.net | Plain text API (all types) |
| floppydata.com | JSON + HTML fallback |
| proxynova.com | HTML table + regex fallback |
| freeproxy.world | Paginated HTML (HTTP + HTTPS pages) |
| pubproxy.com | JSON API (rate-limited, free tier) |

> Set `proxy_web_scraping: false` in `settings.json` to use GitHub sources only.

---

## 🔌 Protocol Support

| Protocol | Supported | Notes |
|----------|-----------|-------|
| **HTTP** | ✅ | Works with standard `requests` |
| **HTTPS** | ✅ | HTTP CONNECT tunnel — proxy URL is `http://ip:port`, destination is HTTPS |
| **SOCKS4** | ✅ | Requires `pip install requests[socks]` |
| **SOCKS5** | ✅ | Requires `pip install requests[socks]` — uses `socks5h://` for remote DNS |

> **HTTPS proxies** use HTTP CONNECT tunneling. The proxy server is addressed via `http://` — the "HTTPS" label means it can tunnel HTTPS traffic, not that the proxy itself uses TLS. This is handled automatically.

---

## 🚀 Quick Start

```bash
# Clone
git clone https://github.com/abaneumaryam/xdropedia-free-premium-proxy-scraper.git
cd xdropedia-free-premium-proxy-scraper

# Install
pip install -r requirements.txt

# Configure (optional)
cp .env.example .env

# Run
python app.py
```

Open **http://localhost:8000**. On first run the scraper fetches all 37 sources in the background — takes 5–15 minutes. Subsequent starts are instant (loaded from `proxy_scraper.db`).

### CLI Options

```bash
python app.py --port 8080              # custom port
python app.py --reload                 # dev mode (hot-reload)
python app.py --no-auto-refresh        # disable background refresh
```

### Proxy Manager Standalone

```bash
python proxy_manager.py               # fetch, test, show top proxies
python proxy_manager.py --force-refresh
python proxy_manager.py --github-only
python proxy_manager.py --top 20
```

---

## ⚙️ Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `ADMIN_TOKEN` | `changeme` | Bearer token for admin endpoints — **change in production** |
| `DB_PATH` | `./proxy_scraper.db` | SQLite database path |
| `PORT` | `8000` | Server port |
| `SITE_NAME` | `ProxyScraper` | Display name in the UI |
| `SITE_URL` | `http://localhost:8000` | Your public URL |

### Runtime Config (`settings.json`)

```json
{
  "proxy_web_scraping": true,
  "proxy_refresh_interval": 60
}
```

---

## 🐍 Python SDK

```bash
pip install requests requests[socks] PySocks beautifulsoup4 lxml
```

```python
from proxy_manager import get_manager

pm    = get_manager()   # singleton — auto-refreshes every 60 min
proxy = pm.get()        # {"http": "socks5h://...", "https": "socks5h://..."}

import requests
r = requests.get("https://httpbin.org/ip", proxies=proxy, timeout=10)
print(r.json())
```

### Protocol-Specific

```python
proxy = pm.get(prefer_type="socks5")
proxy = pm.get(prefer_type="https")
proxy = pm.get(prefer_type="http")
```

### Feedback Loop

```python
try:
    r = requests.get(url, proxies=proxy, timeout=10)
    pm.mark_good(proxy["http"])
except Exception:
    pm.mark_bad(proxy["http"])   # 3 failures → blacklisted
```

### Retry Pattern

```python
def fetch(url, max_tries=5):
    for _ in range(max_tries):
        proxy = pm.get()
        try:
            r = requests.get(url, proxies=proxy, timeout=10)
            r.raise_for_status()
            pm.mark_good(proxy["http"])
            return r
        except Exception:
            pm.mark_bad(proxy["http"])
```

### Stats

```python
print(pm.status())
# {"alive": 1234, "by_type": {"http": 412, "https": 298, "socks5": 341, "socks4": 183}, ...}

from proxy_manager import get_last_refreshed
print(get_last_refreshed())   # "2026-05-17T08:31:00Z"
```

### Query DB

```python
from proxy_manager import get_public_proxy_list

result = get_public_proxy_list(proxy_type="socks5", sort="latency", per_page=20)
for p in result["proxies"]:
    print(f"{p['ip']}:{p['port']}  {p['latency_ms']}ms  {p['country']}")
```

---

## 📡 REST API Reference

### `GET /api/proxy-list`

| Param | Default | Values |
|-------|---------|--------|
| `type` | `all` | `all` `http` `https` `socks4` `socks5` |
| `sort` | `latency` | `latency` `score` `type` `country` |
| `page` | `1` | integer |
| `per_page` | `50` | 1–200 |
| `country` | `""` | partial match |
| `search` | `""` | IP prefix or port |

```bash
curl "http://localhost:8000/api/proxy-list?type=socks5&sort=latency&per_page=10"
```

```json
{
  "proxies": [{"ip":"1.2.3.4","port":"1080","type":"SOCKS5","latency_ms":312,"country":"Germany","url":"socks5h://1.2.3.4:1080","score":97.5}],
  "total": 847, "page": 1, "pages": 85,
  "last_refreshed": "2026-05-17T08:31:00Z"
}
```

### `GET /api/proxy-list.txt`

```bash
curl "http://localhost:8000/api/proxy-list.txt?type=socks5&limit=50" -o proxies.txt
PROXY=$(curl -s "http://localhost:8000/api/proxy-list.txt?limit=1")
curl -x "$PROXY" https://httpbin.org/ip
```

### `GET /api/stats`

```json
{"alive":1234,"by_type":{"http":412,"https":298,"socks5":341,"socks4":183},"avg_latency_ms":487}
```

### Admin Endpoints (require `Authorization: Bearer <token>`)

```bash
curl -X POST "http://localhost:8000/api/admin/proxy-refresh" -H "Authorization: Bearer your-token"
curl -X POST "http://localhost:8000/api/admin/proxy-refresh?force=true" -H "Authorization: Bearer your-token"
curl "http://localhost:8000/api/admin/proxy-status" -H "Authorization: Bearer your-token"
curl "http://localhost:8000/api/admin/sources" -H "Authorization: Bearer your-token"
```

---

## 🖥️ Admin Dashboard

Open **http://localhost:8000/admin** → enter your `ADMIN_TOKEN`.

- Live pool stats (alive/dead/total/avg latency)
- Per-protocol bar chart
- Refresh + Force-clear buttons
- Top 10 proxies table
- All 37 sources listed
- Activity log

---

## 🚢 Deploy to Production

### Railway

```bash
npm install -g @railway/cli && railway login && railway init
railway variables set ADMIN_TOKEN=your-token SITE_URL=https://your-app.railway.app DB_PATH=/data/proxy_scraper.db
# Add persistent volume at /data in dashboard
railway up
```

### Render (`render.yaml`)

```yaml
services:
  - type: web
    name: xdropedia-proxy-scraper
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

```bash
docker build -t xdropedia-proxy-scraper .
docker run -p 8000:8000 -e ADMIN_TOKEN=your-token -v proxy_data:/data xdropedia-proxy-scraper
```

### VPS / cPanel

```bash
pip install -r requirements.txt --break-system-packages
pip install gunicorn
gunicorn app:app -w 2 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

---

## 🔧 Fork & Integrate

### Python

```python
# Copy proxy_manager.py → pip install deps → import
from proxy_manager import get_manager
pm    = get_manager()
proxy = pm.get()
```

### JavaScript

```javascript
const res  = await fetch("http://localhost:8000/api/proxy-list?type=socks5&per_page=20");
const data = await res.json();
data.proxies.forEach(p => console.log(`${p.ip}:${p.port} — ${p.latency_ms}ms`));
```

### PHP

```php
$data = json_decode(file_get_contents("http://localhost:8000/api/proxy-list?type=http"), true);
foreach ($data["proxies"] as $p) echo "{$p['ip']}:{$p['port']}\n";
```

---

## ⚙️ How It Works

```
┌──────────────────────────────────────────────────────────────────┐
│                    XDROPEDIA Proxy Scraper                        │
│                      proxy_manager.py                             │
│  ┌──────────────┐  ┌───────────────────┐  ┌──────────────────┐  │
│  │ GitHub (12)  │  │  Web Sites (25)   │  │  IP Validation   │  │
│  │ plain text   │  │  JSON/HTML/Text   │  │  + Dedup         │  │
│  └──────┬───────┘  └────────┬──────────┘  └───────┬──────────┘  │
│         └──────────────────┬┘                      │             │
│                    ┌───────▼───────────────────────┘             │
│                    │  Raw Pool (50k+ candidates)                  │
│                    └──────────┬──────────────────────             │
│                               │  50 concurrent workers            │
│                    ┌──────────▼──────────┐                        │
│                    │  Test + Score       │                        │
│                    │  HTTP/HTTPS/SOCKS   │                        │
│                    └──────────┬──────────┘                        │
│                    ┌──────────▼──────────┐                        │
│                    │  SQLite DB          │                        │
│                    │  2,000 max entries  │                        │
│                    └─────────────────────┘                        │
└──────────────────────────────────────────────────────────────────┘
          │                   │                   │
     Web UI              REST API           Python SDK
  /proxy-list            /api/*           get_manager()
```

**Refresh cycle:** Fetch → Validate → Country Lookup → Test → Score → Balance (500/type) → Atomic DB Replace

**Score:** `(wins / (wins + fails)) × 100 − latency_ms × 0.1`

---

## 🤝 Contributing

PRs welcome at [github.com/abaneumaryam/xdropedia-free-premium-proxy-scraper](https://github.com/abaneumaryam/xdropedia-free-premium-proxy-scraper)

- **Add a source** — write `_ws_yoursite()` in `proxy_manager.py`, register in `WEB_SOURCES` + `_WS_FN_MAP`
- **Improve UI** — edit `templates/proxy_list.html` or `templates/admin.html`

```bash
git clone https://github.com/abaneumaryam/xdropedia-free-premium-proxy-scraper.git
cd xdropedia-free-premium-proxy-scraper
pip install -r requirements.txt
python app.py --reload
```

---

## 📄 License

MIT — free to use, modify, and distribute. See [LICENSE](LICENSE).

---

<div align="center">

**XDROPEDIA Proxy Scraper** · open-sourced from [xdropedia.com](https://xdropedia.com)

🔗 **[xdropedia.com/free-premium-proxy-list](https://xdropedia.com/free-premium-proxy-list)**

Updated every 30 minutes · 2,000+ tested proxies · HTTP · HTTPS · SOCKS4 · SOCKS5

[![Star](https://img.shields.io/github/stars/abaneumaryam/xdropedia-free-premium-proxy-scraper?style=social)](https://github.com/abaneumaryam/xdropedia-free-premium-proxy-scraper)

</div>
