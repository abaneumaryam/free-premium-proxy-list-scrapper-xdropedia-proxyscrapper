#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
app.py — Standalone Proxy Scraper & Public Proxy List API
==========================================================
A self-contained FastAPI application that:
  - Scrapes 37 sources (12 GitHub + 25 web sites) for free proxies
  - Tests every proxy concurrently (HTTP / HTTPS / SOCKS4 / SOCKS5)
  - Serves a beautiful public proxy list page at /
  - Provides a JSON REST API at /api/proxy-list
  - Provides an admin dashboard at /admin for manual refresh control

Usage:
  python app.py                        # start server on port 8000
  python app.py --port 9000            # custom port
  python app.py --host 0.0.0.0        # bind to all interfaces
  python app.py --no-auto-refresh      # disable background refresh

Environment Variables:
  ADMIN_TOKEN   — token required for admin endpoints (default: "changeme")
  DB_PATH       — path to SQLite database (default: ./proxy_scraper.db)
  PORT          — server port (default: 8000)
  SITE_NAME     — site display name (default: "ProxyScraper")
  SITE_URL      — your public URL for backlinks (default: "http://localhost:8000")

Backlink:
  Powered by xdropedia.com — https://xdropedia.com/free-premium-proxy-list
"""

import os
import sys
import logging
import argparse
import threading
import time
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("proxy_scraper_app")

# ── Config from environment ───────────────────────────────────────────────────
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "changeme")
SITE_NAME   = os.environ.get("SITE_NAME", "XDROPEDIA Proxy Scraper")
SITE_URL    = os.environ.get("SITE_URL", "http://localhost:8000")
BACKLINK_URL = "https://xdropedia.com/free-premium-proxy-list"

# ── Auth helper ───────────────────────────────────────────────────────────────

def _require_auth(authorization: str):
    """Validate Authorization: Bearer <token> header against ADMIN_TOKEN."""
    header = authorization.strip()
    # Strip the 'Bearer ' prefix only at the start (case-sensitive, as per RFC 6750)
    if header.lower().startswith("bearer "):
        token = header[7:].strip()
    else:
        token = header
    if not token or token != ADMIN_TOKEN:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized — invalid or missing ADMIN_TOKEN",
            headers={"WWW-Authenticate": "Bearer"},
        )


# ── Lifespan (startup / shutdown) ─────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start proxy pool on startup."""
    logger.info("[app] Starting up — initializing proxy pool...")
    try:
        from proxy_manager import ensure_started
        ensure_started()
        logger.info("[app] Proxy pool initialized.")
    except Exception as e:
        logger.warning(f"[app] Proxy pool init warning: {e}")
    yield
    logger.info("[app] Shutting down.")


# ── FastAPI app ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="XDROPEDIA Proxy Scraper API",
    description="XDROPEDIA Proxy Scraper — 37 sources, auto-tested. Powered by xdropedia.com",
    version="1.0.0",
    lifespan=lifespan,
)

# Mount static files if directory exists
_static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(_static_dir):
    app.mount("/static", StaticFiles(directory=_static_dir), name="static")


# ── Template loader ───────────────────────────────────────────────────────────

def _render_template(name: str, **ctx) -> str:
    """Load HTML template from /templates directory and inject context variables."""
    _tpl_dir = os.path.join(os.path.dirname(__file__), "templates")
    _path = os.path.join(_tpl_dir, name)
    try:
        with open(_path, encoding="utf-8") as f:
            html = f.read()
        # Simple variable substitution: {{ key }}
        for k, v in ctx.items():
            html = html.replace("{{ " + k + " }}", str(v))
            html = html.replace("{{" + k + "}}", str(v))
        return html
    except FileNotFoundError:
        return f"<h1>Template not found: {name}</h1>"


# ═══════════════════════════════════════════════════════════════════════════════
# PUBLIC ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

import json as _json

@app.get("/", response_class=HTMLResponse, tags=["Public"])
async def proxy_list_page(
    proxy_type: str = "all",
    page: int = 1,
    per_page: int = 50,
    sort: str = "latency",
    country: str = "",
    search: str = "",
):
    """
    Public proxy list page — beautiful HTML table with filters and export.
    """
    from proxy_manager import get_public_proxy_list, _get_pool_stats_from_db
    data  = get_public_proxy_list(
        proxy_type=proxy_type, page=page, per_page=per_page,
        sort=sort, country=country, search=search,
    )
    stats = _get_pool_stats_from_db()
    html = _render_template(
        "proxy_list.html",
        site_name=SITE_NAME,
        site_url=SITE_URL,
        backlink_url=BACKLINK_URL,
        proxies_json=_json.dumps(data.get("proxies", [])),
        total=data.get("total", 0),
        pages=data.get("pages", 1),
        page=page,
        per_page=per_page,
        proxy_type=proxy_type,
        sort=sort,
        country=country,
        search=search,
        last_refreshed=data.get("last_refreshed", ""),
        alive=stats.get("alive", 0),
        by_type=_json.dumps(stats.get("by_type", {})),
    )
    return HTMLResponse(content=html)


@app.get("/api/proxy-list", tags=["Public API"])
async def api_proxy_list(
    proxy_type: str = "all",
    page: int = 1,
    per_page: int = 50,
    sort: str = "latency",
    country: str = "",
    search: str = "",
):
    """
    JSON API — returns paginated, tested proxy list.

    **Parameters:**
    - `type` — Filter by protocol: `all` | `http` | `https` | `socks4` | `socks5`
    - `page` — Page number (1-based)
    - `per_page` — Results per page (1–200, default 50)
    - `sort` — Sort order: `latency` | `score` | `type` | `country`
    - `country` — Filter by country name (partial match)
    - `search` — Search by IP prefix or port

    **Example:**
    ```
    GET /api/proxy-list?type=socks5&sort=latency&per_page=20
    ```
    """
    from proxy_manager import get_public_proxy_list
    data = get_public_proxy_list(
        proxy_type=proxy_type, page=page, per_page=per_page,
        sort=sort, country=country, search=search,
    )
    return JSONResponse(content=data)


@app.get("/api/proxy-list.txt", tags=["Public API"])
async def api_proxy_list_txt(
    proxy_type: str = "all",
    sort: str = "latency",
    limit: int = 500,
):
    """
    Plain-text proxy list — one `protocol://ip:port` per line.
    Ready to drop into tools that accept proxy list files.

    **Example:**
    ```
    GET /api/proxy-list.txt?type=socks5&limit=100
    ```
    """
    from proxy_manager import get_public_proxy_list
    data    = get_public_proxy_list(proxy_type=proxy_type, per_page=min(limit, 500), sort=sort)
    proxies = data.get("proxies", [])
    lines   = [p["url"] for p in proxies if p.get("url")]
    return PlainTextResponse("\n".join(lines))


@app.get("/api/stats", tags=["Public API"])
async def api_stats():
    """Return pool statistics: total alive, by type, average latency, last refresh time."""
    from proxy_manager import _get_pool_stats_from_db, get_last_refreshed
    stats = _get_pool_stats_from_db()
    stats["last_refreshed"] = get_last_refreshed()
    stats["powered_by"]     = BACKLINK_URL
    return JSONResponse(content=stats)


@app.get("/health", tags=["Public API"])
async def health():
    """Health check endpoint."""
    from proxy_manager import _get_pool_stats_from_db
    stats = _get_pool_stats_from_db()
    return {"status": "ok", "proxy_pool": stats.get("alive", 0)}


# ═══════════════════════════════════════════════════════════════════════════════
# ADMIN ROUTES  (require Authorization: Bearer <ADMIN_TOKEN>)
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/admin", response_class=HTMLResponse, tags=["Admin"])
async def admin_page():
    """
    Admin dashboard — served as a plain HTML page.
    Authentication is handled client-side: the page shows a token input form,
    and all data is fetched via /api/admin/* endpoints that require the Bearer token.
    """
    html = _render_template("admin.html", site_name=SITE_NAME, site_url=SITE_URL)
    return HTMLResponse(content=html)


@app.get("/api/admin/proxy-status", tags=["Admin"])
async def admin_proxy_status(authorization: str = Header(""), limit: int = 200):
    """
    Detailed proxy pool status — alive count, by type, sample proxies.
    Requires `Authorization: Bearer <ADMIN_TOKEN>` header.
    """
    _require_auth(authorization)
    from proxy_manager import get_manager, get_public_proxy_list, _get_pool_stats_from_db, _PYSOCKS_AVAILABLE
    mgr    = get_manager()
    stats  = _get_pool_stats_from_db()
    result = get_public_proxy_list(proxy_type="all", per_page=limit, sort="latency")
    return JSONResponse(content={
        "status":         mgr.status(),
        "db_stats":       stats,
        "pysocks_ok":     _PYSOCKS_AVAILABLE,
        "sample_proxies": result.get("proxies", [])[:20],
    })


@app.post("/api/admin/proxy-refresh", tags=["Admin"])
async def admin_proxy_refresh(authorization: str = Header(""), force: bool = False):
    """
    Trigger a full proxy refresh — fetch all 37 sources and test every proxy.
    This runs in a background thread and returns immediately.

    Query param `?force=true` will clear the database before refreshing.

    Requires `Authorization: Bearer <ADMIN_TOKEN>` header.
    """
    _require_auth(authorization)

    def _do_refresh(force: bool):
        from proxy_manager import get_manager, _ensure_table, DB_FILE
        mgr = get_manager()
        if force:
            import sqlite3
            conn = None
            try:
                _ensure_table()
                conn = sqlite3.connect(DB_FILE, timeout=30)
                conn.execute("DELETE FROM proxy_pool")
                conn.commit()
                logger.info("[admin] Force-cleared proxy_pool table before refresh.")
            except Exception as e:
                logger.warning(f"[admin] Force-clear error: {e}")
            finally:
                if conn:
                    conn.close()
            # Also clear the in-memory pool so get() returns None during refresh
            with mgr._lock:
                mgr._pool.clear()
                mgr._last_refresh = 0.0
        mgr.refresh(verbose=True)

    threading.Thread(target=_do_refresh, args=(force,), daemon=True).start()
    return JSONResponse(content={"ok": True, "message": "Refresh started in background."})


@app.get("/api/admin/sources", tags=["Admin"])
async def admin_sources(authorization: str = Header("")):
    """List all proxy sources (GitHub + web) that the scraper uses."""
    _require_auth(authorization)
    from proxy_manager import GITHUB_SOURCES, WEB_SOURCES
    return JSONResponse(content={
        "github_sources": [{"name": s["name"], "type": s["type"], "url": s["url"]} for s in GITHUB_SOURCES],
        "web_sources":    [{"name": s["name"]} for s in WEB_SOURCES],
        "total":          len(GITHUB_SOURCES) + len(WEB_SOURCES),
    })


# ═══════════════════════════════════════════════════════════════════════════════
# PYTHON SDK USAGE EXAMPLE (embedded docs)
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/usage", tags=["Public API"])
async def api_usage():
    """Returns usage examples for integrating this scraper in Python projects."""
    examples = {
        "install": "pip install requests requests[socks] PySocks beautifulsoup4 lxml",
        "python_sdk": {
            "description": "Use proxy_manager.py directly in your Python project",
            "code": (
                "from proxy_manager import get_manager\n\n"
                "pm = get_manager()   # singleton — auto-refreshes in background\n\n"
                "# Get a random working proxy\n"
                "proxy = pm.get()     # returns dict for requests.get(proxies=...)\n\n"
                "# Use it with requests\n"
                "import requests\n"
                "r = requests.get('https://httpbin.org/ip', proxies=proxy, timeout=10)\n"
                "print(r.json())\n\n"
                "# Get SOCKS5 only\n"
                "proxy = pm.get(prefer_type='socks5')\n\n"
                "# Mark proxy as bad (will be deprioritized)\n"
                "pm.mark_bad(proxy['http'])\n\n"
                "# Check pool status\n"
                "print(pm.status())\n"
            ),
        },
        "rest_api": {
            "proxy_list": f"{SITE_URL}/api/proxy-list?type=socks5&sort=latency&per_page=20",
            "txt_export": f"{SITE_URL}/api/proxy-list.txt?type=http",
            "stats":      f"{SITE_URL}/api/stats",
        },
        "powered_by": BACKLINK_URL,
    }
    return JSONResponse(content=examples)


# ═══════════════════════════════════════════════════════════════════════════════
# CLI ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

def _find_free_port(preferred: int) -> int:
    """Return preferred port if free, otherwise find the next available one."""
    import socket
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue
    return preferred  # fallback — let uvicorn report the error


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description="Proxy Scraper — FastAPI Server")
    parser.add_argument("--host",             default="0.0.0.0",  help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port",  type=int,  default=int(os.environ.get("PORT", 8000)), help="Port (default: 8000)")
    parser.add_argument("--reload",           action="store_true", help="Enable hot-reload (dev mode)")
    parser.add_argument("--no-auto-refresh",  action="store_true", help="Disable background proxy refresh")
    args = parser.parse_args()

    if args.no_auto_refresh:
        os.environ["PROXY_NO_AUTO_REFRESH"] = "1"

    # Auto-detect a free port if the requested one is occupied
    actual_port = _find_free_port(args.port)
    if actual_port != args.port:
        logger.warning(
            f"Port {args.port} is already in use — using port {actual_port} instead. "
            f"To specify a different port: python app.py --port <PORT>"
        )

    print(f"""
╔══════════════════════════════════════════════════════════╗
║      🌐  XDROPEDIA Proxy Scraper — xdropedia.com         ║
╠══════════════════════════════════════════════════════════╣
║  Public list : http://localhost:{actual_port}/
║  JSON API    : http://localhost:{actual_port}/api/proxy-list
║  Admin       : http://localhost:{actual_port}/admin
║  Powered by  : {BACKLINK_URL}
╚══════════════════════════════════════════════════════════╝
    """)

    uvicorn.run(
        "app:app",
        host=args.host,
        port=actual_port,
        reload=args.reload,
        log_level="info",
    )
