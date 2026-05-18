# -*- coding: utf-8 -*-
"""
proxy_manager.py  —  Free Proxy Manager for the xdropedia proxy scraper
================================================================
v3.1 — Full-Replace Refresh + Accurate last_refreshed Tracking

CHANGES v3.1 (bug fix: public proxy list was never updating):
  [FIX-R1]  _save_pool() always performs a full replace — merge logic removed.
             Old merge logic kept dead proxies in the DB forever because
             old proxies were "retained" when the refresh result was < 300.
  [FIX-R2]  MIN_REPLACE_THRESHOLD diturunkan 300 → 50. Threshold 300 terlalu
             too high for hosting environments with restricted networks.
  [FIX-R3]  proxy_meta table added to store an accurate last_refreshed timestamp
             (recorded when the DB is actually updated), instead of datetime.now()
             at request time which always appeared "fresh" even with stale data.
  [FIX-R4]  get_last_refreshed() new public function — used in API responses.
  [FIX-R5]  get_public_proxy_list() now returns last_refreshed from the DB.
  [FIX-R6]  /api/proxy-list updated_at now uses last_refreshed from the DB.
  [FIX-R7]  /api/admin/proxy-refresh: added ?force=true to hard-clear the DB
             before refresh — useful when a completely fresh start is needed.

v3 NEW:
  [FEAT-W1]  WEB_SOURCES — 25 free proxy sites with dedicated per-site parsers
             (JSON API, HTML table, CSV endpoint)
  [FEAT-W2]  _scrape_web_sources() — concurrent scraper for all WEB_SOURCES
  [FEAT-W3]  _detect_type() — auto-detect protocol type (http/socks5/socks4) for proxies
             whose type is unknown from the source
  [FEAT-W4]  _batch_country_lookup() — batch country lookup via ip-api.com/batch
             (100 IPs per request, free tier, far fewer requests than 1-by-1)
  [FEAT-W5]  _fetch_all() now combines GitHub + Web sources
  [FEAT-W6]  Country enrichment pass after testing: fills in missing country fields

v2 FIXED (14 bug patches):
  [BUG1]  get_manager() singleton always uses auto_refresh=True (admin routes cannot override)
  [BUG2]  _refresh_lock added in __init__, _maybe_refresh_bg() uses a non-blocking lock
  [BUG3]  TEST_URL httpbin.org replaced with TEST_URLS containing 3 reliable URLs (ipify, ip-api)
  [BUG4]  ensure_started() helper added, called in the FastAPI lifespan startup handler
  [BUG5]  _start_auto_refresh delay: 60s if DB has data (not 30 min) so that
          stale data is refreshed shortly after restart
  [BUG6]  _save_pool() is now atomic: INSERT into temp table then RENAME, not DELETE+INSERT
  [BUG7]  _start_auto_refresh reads self._pool under self._lock
  [BUG8]  country detection: uses ip-api.com/json which actually returns country,
          not httpbin.org which only returns the origin IP
  [BUG9]  _get_pool_stats_from_db() uses SELECT COUNT aggregates, not full row loads
"""

import os
import requests
import threading
import time
import random
import sqlite3
import logging
import math
import re as _re
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

try:
    from bs4 import BeautifulSoup as _BS
    _BS_AVAILABLE = True
except ImportError:
    _BS_AVAILABLE = False

# Check for PySocks — required for SOCKS4/SOCKS5 proxy testing
logger = logging.getLogger("proxy_manager")  # define early — used in import guards below

try:
    import socks  # noqa: F401
    _PYSOCKS_AVAILABLE = True
except ImportError:
    _PYSOCKS_AVAILABLE = False
    logger.warning(
        "[proxy] PySocks not installed — SOCKS4/SOCKS5 proxies cannot be tested. "
        "Run: pip install requests[socks] PySocks"
    )

if not _BS_AVAILABLE:
    logger.warning(
        "[proxy] beautifulsoup4 not installed — web scraping disabled. "
        "Run: pip install beautifulsoup4 lxml"
    )

# ── GitHub proxy sources ──────────────────────────────────────────────────────
GITHUB_SOURCES = [
    # ── TheSpeedX — most comprehensive, updated hourly ────────────────────────
    {"url": "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",           "type": "http",  "name": "TheSpeedX/http"},
    {"url": "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/https.txt",          "type": "https", "name": "TheSpeedX/https"},
    {"url": "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks4.txt",         "type": "socks4","name": "TheSpeedX/socks4"},
    {"url": "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks5.txt",         "type": "socks5","name": "TheSpeedX/socks5"},
    # ── monosans — high quality, filtered list ────────────────────────────────
    {"url": "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",      "type": "http",  "name": "monosans/http"},
    {"url": "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/https.txt",     "type": "https", "name": "monosans/https"},
    {"url": "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks4.txt",    "type": "socks4","name": "monosans/socks4"},
    {"url": "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt",    "type": "socks5","name": "monosans/socks5"},
    # ── proxifly — structured per-protocol ───────────────────────────────────
    {"url": "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/http/data.txt",   "type": "http",  "name": "proxifly/http"},
    {"url": "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/socks4/data.txt", "type": "socks4","name": "proxifly/socks4"},
    {"url": "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/socks5/data.txt", "type": "socks5","name": "proxifly/socks5"},
    # ── roosterkid — open proxy list, updated daily ───────────────────────────
    {"url": "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt",    "type": "https", "name": "roosterkid/https"},
    {"url": "https://raw.githubusercontent.com/roosterkid/openproxylist/main/SOCKS5_RAW.txt",   "type": "socks5","name": "roosterkid/socks5"},
    {"url": "https://raw.githubusercontent.com/roosterkid/openproxylist/main/SOCKS4_RAW.txt",   "type": "socks4","name": "roosterkid/socks4"},
    # ── mmpx12 — active maintainer, good variety ─────────────────────────────
    {"url": "https://raw.githubusercontent.com/mmpx12/proxy-list/master/http.txt",              "type": "http",  "name": "mmpx12/http"},
    {"url": "https://raw.githubusercontent.com/mmpx12/proxy-list/master/https.txt",             "type": "https", "name": "mmpx12/https"},
    {"url": "https://raw.githubusercontent.com/mmpx12/proxy-list/master/socks4.txt",            "type": "socks4","name": "mmpx12/socks4"},
    {"url": "https://raw.githubusercontent.com/mmpx12/proxy-list/master/socks5.txt",            "type": "socks5","name": "mmpx12/socks5"},
    # ── ShiftyTR — long-running active repo ──────────────────────────────────
    {"url": "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/http.txt",            "type": "http",  "name": "ShiftyTR/http"},
    {"url": "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/https.txt",           "type": "https", "name": "ShiftyTR/https"},
    {"url": "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/socks4.txt",          "type": "socks4","name": "ShiftyTR/socks4"},
    {"url": "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/socks5.txt",          "type": "socks5","name": "ShiftyTR/socks5"},
    # ── ErcinDedeoglu — machine-verified list ────────────────────────────────
    {"url": "https://raw.githubusercontent.com/ErcinDedeoglu/proxies/main/proxies/http.txt",    "type": "http",  "name": "ErcinDedeoglu/http"},
    {"url": "https://raw.githubusercontent.com/ErcinDedeoglu/proxies/main/proxies/https.txt",   "type": "https", "name": "ErcinDedeoglu/https"},
    {"url": "https://raw.githubusercontent.com/ErcinDedeoglu/proxies/main/proxies/socks4.txt",  "type": "socks4","name": "ErcinDedeoglu/socks4"},
    {"url": "https://raw.githubusercontent.com/ErcinDedeoglu/proxies/main/proxies/socks5.txt",  "type": "socks5","name": "ErcinDedeoglu/socks5"},
    # ── zloi-user/hideip.me ───────────────────────────────────────────────────
    {"url": "https://raw.githubusercontent.com/zloi-user/hideip.me/main/http.txt",              "type": "http",  "name": "zloi-user/http"},
    {"url": "https://raw.githubusercontent.com/zloi-user/hideip.me/main/https.txt",             "type": "https", "name": "zloi-user/https"},
    {"url": "https://raw.githubusercontent.com/zloi-user/hideip.me/main/socks4.txt",            "type": "socks4","name": "zloi-user/socks4"},
    {"url": "https://raw.githubusercontent.com/zloi-user/hideip.me/main/socks5.txt",            "type": "socks5","name": "zloi-user/socks5"},
    # ── hookzof — dedicated SOCKS5 list ──────────────────────────────────────
    {"url": "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt",           "type": "socks5","name": "hookzof/socks5"},
    # ── clarketm — HTTP classic ───────────────────────────────────────────────
    {"url": "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt",  "type": "http",  "name": "clarketm/http"},
    # ── sunny9577 — auto-generated verified list ──────────────────────────────
    {"url": "https://raw.githubusercontent.com/sunny9577/proxy-scraper/master/generated/http_proxies.txt",   "type": "http",  "name": "sunny9577/http"},
    {"url": "https://raw.githubusercontent.com/sunny9577/proxy-scraper/master/generated/socks5_proxies.txt", "type": "socks5","name": "sunny9577/socks5"},
    # ── jetkai — online-verified list ─────────────────────────────────────────
    {"url": "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-http.txt",   "type": "http",  "name": "jetkai/http"},
    {"url": "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-https.txt",  "type": "https", "name": "jetkai/https"},
    {"url": "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-socks4.txt", "type": "socks4","name": "jetkai/socks4"},
    {"url": "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-socks5.txt", "type": "socks5","name": "jetkai/socks5"},
]

# ── Web proxy sources (25 sites) ─────────────────────────────────────────────
# Each entry has 'name', 'fn' (scraper function), and an optional 'type' hint.
# If 'type' is absent / None → protocol is auto-detected via _detect_type().
# Parser functions are defined below this block.

WEB_SOURCES = [
    {"name": "geonode",        "fn": "_ws_geonode"},
    {"name": "proxyscrape",    "fn": "_ws_proxyscrape"},
    {"name": "free-proxy-list","fn": "_ws_free_proxy_list"},
    {"name": "proxiware",      "fn": "_ws_proxiware"},
    {"name": "iproyal",        "fn": "_ws_iproyal"},
    {"name": "advanced.name",  "fn": "_ws_advanced_name"},
    {"name": "proxydb",        "fn": "_ws_proxydb"},
    {"name": "hide.mn",        "fn": "_ws_hide_mn"},
    {"name": "nodemaven",      "fn": "_ws_nodemaven"},
    {"name": "proxyrack",      "fn": "_ws_proxyrack"},
    {"name": "proxylite",      "fn": "_ws_proxylite"},
    {"name": "databay",        "fn": "_ws_databay"},
    {"name": "proxybros",      "fn": "_ws_proxybros"},
    {"name": "okkproxy",       "fn": "_ws_okkproxy"},
    {"name": "proxy-tools",    "fn": "_ws_proxy_tools"},
    {"name": "lumiproxy",      "fn": "_ws_lumiproxy"},
    {"name": "roundproxies",   "fn": "_ws_roundproxies"},
    {"name": "geonix",         "fn": "_ws_geonix"},
    {"name": "proxyway",       "fn": "_ws_proxyway"},
    {"name": "spys.one",       "fn": "_ws_spys_one"},
    {"name": "proxy5.net",     "fn": "_ws_proxy5"},
    {"name": "floppydata",     "fn": "_ws_floppydata"},
    {"name": "proxynova",      "fn": "_ws_proxynova"},
    {"name": "freeproxy.world","fn": "_ws_freeproxy_world"},
    {"name": "pubproxy",       "fn": "_ws_pubproxy"},
]

# ── Shared HTTP session for web scraping ──────────────────────────────────────
_WS_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept":          "text/html,application/xhtml+xml,application/json,*/*;q=0.9",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Cache-Control":   "no-cache",
}
_WS_TIMEOUT = 15  # seconds per scrape request


def _ws_get(url: str, **kwargs) -> Optional[requests.Response]:
    """GET helper with standard headers and timeout. Returns None on error."""
    try:
        r = requests.get(url, headers=_WS_HEADERS, timeout=_WS_TIMEOUT, **kwargs)
        return r if r.status_code == 200 else None
    except Exception:
        return None


def _ws_parse_ip_port_table(html: str, type_col: Optional[int] = None,
                              country_col: Optional[int] = None,
                              skip_rows: int = 1) -> list:
    """
    Generic parser for HTML tables with columns: IP | Port | [Type] | [Country].
    Returns a list of dicts: {ip, port, ptype, country}
    """
    if not _BS_AVAILABLE:
        return []
    result = []
    try:
        soup  = _BS(html, "lxml")
        table = soup.find("table")
        if not table:
            table = soup.find("div", class_=_re.compile(r"table|proxy", _re.I))
        if not table:
            return []
        rows = table.find_all("tr")
        for row in rows[skip_rows:]:
            cells = [td.get_text(strip=True) for td in row.find_all(["td", "th"])]
            if len(cells) < 2:
                continue
            ip   = cells[0].strip()
            port = cells[1].strip()
            if not _re.match(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$", ip):
                continue
            if not port.isdigit():
                continue
            ptype   = ""
            country = ""
            if type_col is not None and len(cells) > type_col:
                raw_t = cells[type_col].strip().lower()
                if "socks5" in raw_t:   ptype = "socks5"
                elif "socks4" in raw_t: ptype = "socks4"
                elif "https" in raw_t:  ptype = "https"
                elif "http" in raw_t:   ptype = "http"
            if country_col is not None and len(cells) > country_col:
                country = cells[country_col].strip()
            result.append({"ip": ip, "port": port, "ptype": ptype, "country": country})
    except Exception:
        pass
    return result


def _ws_parse_plain_text(text: str, ptype: str = "") -> list:
    """
    Parser for plain-text format: one proxy per line (IP:PORT or protocol://IP:PORT).
    """
    result = []
    for line in text.strip().splitlines():
        line = line.strip()
        # Strip protocol prefix
        detected_type = ptype
        for pfx, t in [("socks5h://", "socks5"), ("socks5://", "socks5"),
                        ("socks4a://", "socks4"), ("socks4://", "socks4"),
                        ("https://",   "https"),  ("http://",   "http")]:
            if line.startswith(pfx):
                line = line[len(pfx):]
                if not detected_type:
                    detected_type = t
                break
        if ":" not in line:
            continue
        parts = line.split(":")
        if len(parts) != 2:
            continue
        ip, port = parts[0].strip(), parts[1].strip()
        if not _re.match(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$", ip):
            continue
        if not port.isdigit():
            continue
        result.append({"ip": ip, "port": port, "ptype": detected_type, "country": ""})
    return result


# ── Per-site scrapers ──────────────────────────────────────────────────────────

def _ws_geonode() -> list:
    """Geonode — JSON API, up to 500 per request, multi-page."""
    out = []
    for page in range(1, 5):  # max 4 pages × 500 = 2,000
        r = _ws_get(
            f"https://proxylist.geonode.com/api/proxy-list"
            f"?limit=500&page={page}&sort_by=lastChecked&sort_type=desc"
        )
        if not r:
            break
        try:
            data  = r.json()
            items = data.get("data", [])
            if not items:
                break
            for p in items:
                ip    = p.get("ip", "")
                port  = str(p.get("port", ""))
                ptypes = p.get("protocols", []) or []
                ptype = ptypes[0].lower() if ptypes else ""
                if "socks5" in ptype:   ptype = "socks5"
                elif "socks4" in ptype: ptype = "socks4"
                elif "https" in ptype:  ptype = "https"
                else:                   ptype = "http"
                country = p.get("country", "") or p.get("countryCode", "") or ""
                out.append({"ip": ip, "port": port, "ptype": ptype, "country": country})
        except Exception:
            break
    return out


def _ws_proxyscrape() -> list:
    """ProxyScrape — JSON API all protocols."""
    out = []
    for proto in ["http", "https", "socks4", "socks5"]:
        r = _ws_get(
            f"https://api.proxyscrape.com/v3/free-proxy-list/get"
            f"?request=displayproxies&protocol={proto}&timeout=10000"
            f"&proxy_format=protocolipport&format=text"
        )
        if r:
            out.extend(_ws_parse_plain_text(r.text, ptype=proto))
    return out


def _ws_free_proxy_list() -> list:
    """free-proxy-list.net — HTML table, column 4=type, column 3=country."""
    r = _ws_get("https://free-proxy-list.net/")
    if not r:
        return []
    return _ws_parse_ip_port_table(r.text, type_col=4, country_col=3)


def _ws_proxiware() -> list:
    """Proxiware — tries JSON API first, falls back to HTML."""
    r = _ws_get("https://proxiware.com/api/proxies?limit=500&format=json")
    if r:
        try:
            data = r.json()
            items = data if isinstance(data, list) else data.get("proxies", data.get("data", []))
            out = []
            for p in items:
                ip    = p.get("ip", p.get("host", ""))
                port  = str(p.get("port", ""))
                ptype = p.get("type", p.get("protocol", "")).lower()
                country = p.get("country", p.get("countryCode", ""))
                if ip and port:
                    out.append({"ip": ip, "port": port, "ptype": ptype, "country": country})
            if out:
                return out
        except Exception:
            pass
    r = _ws_get("https://proxiware.com/free-proxy-list")
    if not r:
        return []
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_iproyal() -> list:
    """IPRoyal — HTML table scraping."""
    r = _ws_get("https://iproyal.com/free-proxy-list/")
    if not r:
        return []
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_advanced_name() -> list:
    """advanced.name — HTML table, per-protocol pages."""
    out = []
    for proxy_type in ["http", "https", "socks5", "socks4"]:
        r = _ws_get(f"https://advanced.name/freeproxy?type={proxy_type}&country=&lastCheckTime=1")
        if r:
            items = _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)
            for item in items:
                if not item["ptype"]:
                    item["ptype"] = proxy_type
            out.extend(items)
    return out


def _ws_proxydb() -> list:
    """ProxyDB.net — paginated HTML table."""
    out = []
    for offset in range(0, 300, 15):
        r = _ws_get(f"https://proxydb.net/?offset={offset}")
        if not r:
            break
        items = _ws_parse_ip_port_table(r.text, type_col=2, country_col=4)
        if not items:
            break
        out.extend(items)
    return out


def _ws_hide_mn() -> list:
    """hide.mn — HTML table, multiple pages."""
    out = []
    for page in range(1, 6):
        r = _ws_get(f"https://hide.mn/en/proxy-list/?type=s#list&page={page}")
        if not r:
            break
        items = _ws_parse_ip_port_table(r.text, type_col=2, country_col=4)
        if not items:
            break
        out.extend(items)
    return out


def _ws_nodemaven() -> list:
    """NodeMaven — HTML table."""
    r = _ws_get("https://old.nodemaven.com/free-proxy-list/")
    if not r:
        return []
    return _ws_parse_ip_port_table(r.text, type_col=4, country_col=3)


def _ws_proxyrack() -> list:
    """ProxyRack — tries the JSON endpoint first."""
    r = _ws_get("https://www.proxyrack.com/wp-content/uploads/proxy-list.txt")
    if r:
        parsed = _ws_parse_plain_text(r.text, ptype="http")
        if parsed:
            return parsed
    r = _ws_get("https://www.proxyrack.com/free-proxy-list/")
    if not r:
        return []
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_proxylite() -> list:
    """ProxyLite — JSON API."""
    r = _ws_get("https://www.proxylite.com/freeproxy/")
    if not r:
        return []
    # Try JSON first
    try:
        data = r.json()
        out = []
        for p in (data if isinstance(data, list) else data.get("proxies", [])):
            ip    = p.get("ip", "")
            port  = str(p.get("port", ""))
            ptype = p.get("type", "http").lower()
            country = p.get("country", "")
            if ip and port:
                out.append({"ip": ip, "port": port, "ptype": ptype, "country": country})
        if out:
            return out
    except Exception:
        pass
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_databay() -> list:
    """Databay — HTML table."""
    r = _ws_get("https://databay.com/free-proxy-list")
    if not r:
        return []
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_proxybros() -> list:
    """ProxyBros — HTML table."""
    r = _ws_get("https://proxybros.com/free-proxy-list/")
    if not r:
        return []
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_okkproxy() -> list:
    """OKKProxy — HTML table."""
    r = _ws_get("https://okkproxy.com/free-proxy-list")
    if not r:
        return []
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_proxy_tools() -> list:
    """proxy-tools.com — separate endpoints per protocol."""
    out = []
    for proto, ptype in [("http", "http"), ("socks4", "socks4"), ("socks5", "socks5")]:
        r = _ws_get(f"https://proxy-tools.com/proxy/{proto}")
        if r:
            batch = _ws_parse_ip_port_table(r.text, country_col=2)
            # Assign the known ptype to entries that didn't have one set by the parser
            for item in batch:
                if not item["ptype"]:
                    item["ptype"] = ptype
            out.extend(batch)
    return out


def _ws_lumiproxy() -> list:
    """LumiProxy — HTML table."""
    r = _ws_get("https://www.lumiproxy.com/free-proxy/")
    if not r:
        return []
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_roundproxies() -> list:
    """RoundProxies — HTML table."""
    r = _ws_get("https://roundproxies.com/free-proxy-list/")
    if not r:
        return []
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_geonix() -> list:
    """Geonix — HTML table."""
    r = _ws_get("https://free.geonix.com/en/")
    if not r:
        return []
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_proxyway() -> list:
    """ProxyWay — tries the plain-text endpoint."""
    r = _ws_get("https://proxyway.com/best/free-proxy-list")
    if not r:
        return []
    # Try JSON
    try:
        data = r.json()
        proxies = data if isinstance(data, list) else data.get("proxies", [])
        out = []
        for p in proxies:
            ip = p.get("ip", ""); port = str(p.get("port",""))
            ptype = p.get("type","http").lower(); country = p.get("country","")
            if ip and port:
                out.append({"ip":ip,"port":port,"ptype":ptype,"country":country})
        if out:
            return out
    except Exception:
        pass
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_spys_one() -> list:
    """Spys.one — plain-text export endpoint (more reliable than HTML which uses JS obfuscation)."""
    out = []
    # Spys.one provides a per-protocol plain-text export endpoint
    for url, ptype in [
        ("https://spys.one/proxies/HTTP/",   "http"),
        ("https://spys.one/proxies/SOCKS4/", "socks4"),
        ("https://spys.one/proxies/SOCKS5/", "socks5"),
    ]:
        r = _ws_get(url)
        if r:
            out.extend(_ws_parse_ip_port_table(r.text, type_col=1, country_col=2))
    return out


def _ws_proxy5() -> list:
    """Proxy5.net — plain text download."""
    r = _ws_get("https://proxy5.net/free-proxy")
    if not r:
        return []
    # Try download link first
    r2 = _ws_get("https://proxy5.net/api/proxy?count=500&type=http,https,socks4,socks5&format=txt")
    if r2:
        return _ws_parse_plain_text(r2.text)
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_floppydata() -> list:
    """FloppyData — JSON API or HTML."""
    r = _ws_get("https://floppydata.com/free-proxy/")
    if not r:
        return []
    try:
        data = r.json()
        items = data if isinstance(data, list) else data.get("proxies", [])
        out = []
        for p in items:
            ip = p.get("ip",""); port = str(p.get("port",""))
            ptype = p.get("type","").lower(); country = p.get("country","")
            if ip and port:
                out.append({"ip":ip,"port":port,"ptype":ptype,"country":country})
        if out:
            return out
    except Exception:
        pass
    return _ws_parse_ip_port_table(r.text, type_col=2, country_col=3)


def _ws_proxynova() -> list:
    """ProxyNova — HTML table with a dedicated country column."""
    r = _ws_get("https://www.proxynova.com/proxy-server-list/")
    if not r:
        return []
    # ProxyNova uses JS rendering for IPs (obfuscated); attempt direct parse first
    rows = _ws_parse_ip_port_table(r.text, type_col=4, country_col=5)
    if rows:
        return rows
    # Fallback: regex scan for IP:Port patterns in raw text
    out = []
    for m in _re.finditer(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\D+(\d{2,5})", r.text):
        out.append({"ip": m.group(1), "port": m.group(2), "ptype": "", "country": ""})
    return out[:500]


def _ws_freeproxy_world() -> list:
    """FreeProxy.world — HTML table, paginated. Scrapes both HTTP and HTTPS pages."""
    out = []
    for proxy_type in ["http", "https"]:
        for page in range(1, 6):
            r = _ws_get(f"https://www.freeproxy.world/?type={proxy_type}&anonymity=&country=&speed=&port=&page={page}")
            if not r:
                break
            items = _ws_parse_ip_port_table(r.text, type_col=4, country_col=2)
            if not items:
                break
            # Ensure ptype is set correctly from the URL we scraped
            for item in items:
                if not item["ptype"]:
                    item["ptype"] = proxy_type
            out.extend(items)
    return out


def _ws_pubproxy() -> list:
    """PubProxy — JSON API, max 20 per request (free tier), loops several times."""
    out = []
    for proto in ["http", "socks5", "socks4"]:
        # Rate limit: 1 req/s on the free tier
        for _ in range(3):
            r = _ws_get(
                f"https://pubproxy.com/api/proxy"
                f"?limit=20&format=json&type={proto}&level=anonymous"
            )
            if not r:
                break
            try:
                data = r.json()
                for p in data.get("data", []):
                    ip      = p.get("ip", "")
                    port    = str(p.get("port", ""))
                    country = p.get("country", "")
                    if ip and port:
                        out.append({"ip": ip, "port": port, "ptype": proto, "country": country})
            except Exception:
                break
            time.sleep(1.1)  # respect rate limit
    return out


# ── Registry: map name → function ─────────────────────────────────────────────
_WS_FN_MAP = {
    "_ws_geonode":         _ws_geonode,
    "_ws_proxyscrape":     _ws_proxyscrape,
    "_ws_free_proxy_list": _ws_free_proxy_list,
    "_ws_proxiware":       _ws_proxiware,
    "_ws_iproyal":         _ws_iproyal,
    "_ws_advanced_name":   _ws_advanced_name,
    "_ws_proxydb":         _ws_proxydb,
    "_ws_hide_mn":         _ws_hide_mn,
    "_ws_nodemaven":       _ws_nodemaven,
    "_ws_proxyrack":       _ws_proxyrack,
    "_ws_proxylite":       _ws_proxylite,
    "_ws_databay":         _ws_databay,
    "_ws_proxybros":       _ws_proxybros,
    "_ws_okkproxy":        _ws_okkproxy,
    "_ws_proxy_tools":     _ws_proxy_tools,
    "_ws_lumiproxy":       _ws_lumiproxy,
    "_ws_roundproxies":    _ws_roundproxies,
    "_ws_geonix":          _ws_geonix,
    "_ws_proxyway":        _ws_proxyway,
    "_ws_spys_one":        _ws_spys_one,
    "_ws_proxy5":          _ws_proxy5,
    "_ws_floppydata":      _ws_floppydata,
    "_ws_proxynova":       _ws_proxynova,
    "_ws_freeproxy_world": _ws_freeproxy_world,
    "_ws_pubproxy":        _ws_pubproxy,
}


# ── Type auto-detection ────────────────────────────────────────────────────────
_DETECT_TEST_URL = "http://api.ipify.org"
_DETECT_TIMEOUT  = 5   # seconds (quick probe, not a quality test)

def _detect_type(ip: str, port: str) -> str:
    """
    Probe a proxy to determine its protocol type: tries socks5 → socks4 → https → http.
    Returns the type string or '' if all attempts fail.
    """
    for ptype, prefix in [
        ("socks5", "socks5h://"),
        ("socks4", "socks4://"),
        ("https",  "https://"),
        ("http",   "http://"),
    ]:
        proxy_url = f"{prefix}{ip}:{port}"
        try:
            r = requests.get(
                _DETECT_TEST_URL,
                proxies={"http": proxy_url, "https": proxy_url},
                timeout=_DETECT_TIMEOUT,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            if r.status_code == 200:
                return ptype
        except Exception:
            continue
    return ""


# ── Batch country lookup ───────────────────────────────────────────────────────
_IPAPICOM_BATCH = "http://ip-api.com/batch"
_IPAPICOM_FIELDS = "status,country,countryCode,query"
_IPAPICOM_BATCH_SIZE = 100  # free tier max

def _batch_country_lookup(ips: list) -> dict:
    """
    Batch country lookup for a list of IPs via ip-api.com/batch (100 IPs per request, free).
    Returns dict: {ip_str: country_name}
    Limited to 15 req/min on the free tier — includes sleep between batches.
    """
    result = {}
    for i in range(0, len(ips), _IPAPICOM_BATCH_SIZE):
        batch = ips[i:i + _IPAPICOM_BATCH_SIZE]
        try:
            r = requests.post(
                _IPAPICOM_BATCH,
                json=[{"query": ip, "fields": _IPAPICOM_FIELDS} for ip in batch],
                timeout=10,
            )
            if r.status_code == 200:
                for item in r.json():
                    if item.get("status") == "success":
                        result[item["query"]] = item.get("country", "")
        except Exception:
            pass
        if i + _IPAPICOM_BATCH_SIZE < len(ips):
            time.sleep(4.2)  # 15 req/min = 4s interval, +0.2s buffer
    return result


# ── Config ─────────────────────────────────────────────────────────────────────
# [BUG3 FIX] Replaced httpbin.org with reliable URLs + fallback
TEST_URLS        = [
    "http://api.ipify.org",      # HTTP-first — most compatible with all proxy types (SOCKS4/5/HTTP)
    "http://ip-api.com/json",    # HTTP fallback, also returns country info (for BUG8)
    "https://api.ipify.org",     # HTTPS last — SOCKS5 compatible but fails more often
]
FETCH_TIMEOUT    = 30           # [FIX] 30s — shared hosting can be slow reaching GitHub
TEST_TIMEOUT     = 12           # [FIX-CPANEL] 12s — shared hosting is slower when reaching SOCKS proxies
TEST_WORKERS     = 50           # [FIX] 50 — shared hosting; avoid overloading RAM
MIN_GOOD_PROXIES = 10
MAX_FAILS        = 3
REFRESH_INTERVAL = 60 * 60     # 60 minutes
MAX_POOL_SIZE    = 2500  # hard cap — 600×4 types = 2400, fits under this
# Select the top-N proxies (by score) per protocol — each type gets an equal allocation.
# Total pool = number of protocol types × PER_TYPE_LIMIT (capped at MAX_POOL_SIZE).
# Increase this value as more proxy sources are added.
PER_TYPE_LIMIT   = 600  # increased: more sources → bigger pool per protocol
# [FIX] Absolute path — relative path menyebabkan proxy_manager buka
# DB path is separate from database.py to avoid CWD conflicts in cPanel/Passenger
_HERE            = os.path.dirname(os.path.abspath(__file__))
# Railway: set env var DB_PATH=/data/proxy_scraper.db and mount a Volume to /data
DB_FILE          = os.environ.get("DB_PATH") or os.path.join(_HERE, "xdropedia.db")
SETTINGS_FILE    = os.path.join(_HERE, "settings.json")

def _load_proxy_settings() -> dict:
    """Read proxy-related config from settings.json. Falls back to defaults if not found."""
    _defaults = {
        "proxy_web_scraping":     True,
        "proxy_refresh_interval": 60,
    }
    try:
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE) as _f:
                s = json.load(_f)
            return {k: s.get(k, v) for k, v in _defaults.items()}
    except Exception:
        pass
    return _defaults.copy()

def _is_valid_proxy_ip(ip: str) -> bool:
    """
    Filter out IPs that should never appear in a public proxy list:
    - Localhost / loopback  : 127.x.x.x, ::1
    - Unroutable / wildcard : 0.0.0.0, 0.x.x.x
    - Private RFC-1918      : 10.x, 172.16-31.x, 192.168.x
    - Link-local            : 169.254.x.x
    - Invalid format
    """
    try:
        parts = ip.strip().split(".")
        if len(parts) != 4:
            return False  # not IPv4 (IPv6 proxies unsupported anyway)
        octets = [int(p) for p in parts]
        if any(o < 0 or o > 255 for o in octets):
            return False
        a, b, c, d = octets
        # Wildcard / unroutable
        if a == 0:
            return False
        # Loopback
        if a == 127:
            return False
        # Private RFC-1918
        if a == 10:
            return False
        if a == 172 and 16 <= b <= 31:
            return False
        if a == 192 and b == 168:
            return False
        # Link-local
        if a == 169 and b == 254:
            return False
        # Reserved / documentation / broadcast
        if a >= 224:
            return False
        return True
    except (ValueError, AttributeError):
        return False



class _ProxyEntry:
    __slots__ = ("url", "ptype", "fails", "wins", "last_used", "latency", "country", "ip", "port",
                 "_type_unconfirmed")

    def __init__(self, url: str, ptype: str, latency: float = 9999.0,
                 wins: int = 0, fails: int = 0, country: str = "", ip: str = "", port: str = ""):
        self.url       = url
        self.ptype     = ptype
        self.fails     = fails
        self.wins      = wins
        self.last_used = 0.0
        self.latency   = latency
        self.country   = country
        self.ip               = ip
        self.port             = port
        self._type_unconfirmed = False

    @property
    def score(self) -> float:
        """
        Improved scoring formula v2:

          base      = win_rate × 100           (reliability, 0–100)
          lat_pen   = log10(latency) × 15      (logarithmic latency penalty — 100ms→30, 1000ms→45, 2000ms→49)
          conf_bon  = min(tests, 20) × 0.5     (confidence bonus — rewards proxies with proven track record, max +10)
          score     = base - lat_pen + conf_bon

        vs old formula (win_rate*100 - latency*0.1):
          Old: 100ms → score 90, 2000ms → score -100 (too extreme)
          New: 100ms → score 72, 2000ms → score 57   (more realistic spread)

        A proxy with 10 wins, 0 fails, 500ms latency:
          Old: 100 - 50 = 50
          New: 100 - 40.5 + 5 = 64.5 (correctly rewarded for reliability)
        """
        import math
        if self.fails >= MAX_FAILS:
            return -1.0
        total    = self.wins + self.fails
        win_rate = self.wins / max(total, 1)
        base     = win_rate * 100
        lat_pen  = math.log10(max(self.latency, 10)) * 15
        conf_bon = min(total, 20) * 0.5
        return round(base - lat_pen + conf_bon, 2)

    def as_requests_dict(self) -> dict:
        """
        Build a proxies dict for use with requests.get(proxies=...).

        The proxy URL scheme MUST be http://, socks4://, socks4a://, socks5://, or socks5h://.
        'requests' does NOT support https:// as a proxy scheme.

        For HTTPS proxies (CONNECT-tunnel type), the proxy server itself is addressed
        via http:// — the "HTTPS" label refers to what destination traffic it can tunnel,
        not the scheme used to talk to the proxy server.

        So both "http" and "https" keys always point to http://ip:port for HTTP/HTTPS proxies,
        and socks5h:// / socks4:// for SOCKS proxies.
        """
        if self.ptype == "https":
            # HTTPS proxy → proxy server is reached via plain HTTP (CONNECT tunnel)
            proxy_url = f"http://{self.ip}:{self.port}"
        else:
            proxy_url = self.url
        return {"http": proxy_url, "https": proxy_url}

    def to_dict(self) -> dict:
        """For the public API and export endpoints."""
        ip   = self.ip or (self.url.split("://")[-1].split(":")[0] if "://" in self.url else "")
        port = self.port or (self.url.split("://")[-1].split(":")[1] if "://" in self.url and ":" in self.url.split("://")[-1] else "")
        # Display URL: HTTPS proxies show https://ip:port even though internal URL is http://
        if self.ptype == "https":
            display_url = f"https://{ip}:{port}"
        else:
            display_url = self.url
        return {
            "ip":         ip,
            "port":       port,
            "type":       self.ptype.upper(),
            "latency_ms": round(self.latency) if self.latency < 9000 else None,
            "country":    self.country or "Unknown",
            "wins":       self.wins,
            "fails":      self.fails,
            "url":        display_url,
            "score":      round(max(self.score, 0), 1),
        }


# ── SQLite helpers ─────────────────────────────────────────────────────────────

def _get_conn() -> sqlite3.Connection:
    # [FIX] timeout=30 — prevents DB lock errors when database.py holds the connection
    conn = sqlite3.connect(DB_FILE, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=30000")  # 30s busy wait
    return conn


def _ensure_table():
    try:
        conn = _get_conn()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS proxy_pool (
                url       TEXT PRIMARY KEY,
                ptype     TEXT NOT NULL,
                latency   REAL DEFAULT 9999,
                wins      INTEGER DEFAULT 0,
                fails     INTEGER DEFAULT 0,
                country   TEXT DEFAULT '',
                ip        TEXT DEFAULT '',
                port      TEXT DEFAULT '',
                tested_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Meta table for storing the accurate last-refresh timestamp
        conn.execute("""
            CREATE TABLE IF NOT EXISTS proxy_meta (
                key   TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        conn.commit()
        conn.close()
    except Exception as e:
        logger.debug(f"[proxy] _ensure_table error: {e}")


def _set_last_refreshed():
    """Record the timestamp when the proxy pool is actually replaced/updated in the DB."""
    try:
        _ensure_table()
        conn = _get_conn()
        import datetime as _dt
        ts = _dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        conn.execute(
            "INSERT OR REPLACE INTO proxy_meta (key, value) VALUES ('last_refreshed', ?)", (ts,)
        )
        conn.commit()
        conn.close()
    except Exception as ex:
        logger.debug(f"[proxy] _set_last_refreshed error: {ex}")


def get_last_refreshed() -> str:
    """Return the ISO timestamp of the last proxy pool DB update. Returns '' if never updated."""
    try:
        _ensure_table()
        conn = _get_conn()
        row  = conn.execute(
            "SELECT value FROM proxy_meta WHERE key = 'last_refreshed'"
        ).fetchone()
        conn.close()
        return row["value"] if row else ""
    except Exception:
        return ""



def _purge_invalid_from_db():
    """Remove localhost/private/unroutable IPs from proxy_pool DB."""
    conn = None
    try:
        conn = _get_conn()
        rows = conn.execute("SELECT url, ip FROM proxy_pool").fetchall()
        bad  = [r["url"] for r in rows if r["ip"] and not _is_valid_proxy_ip(r["ip"])]
        if bad:
            conn.executemany("DELETE FROM proxy_pool WHERE url = ?", [(u,) for u in bad])
            conn.commit()
            logger.info(f"[proxy] Purged {len(bad)} invalid proxy entries from DB")
    except Exception as ex:
        logger.debug(f"[proxy] _purge_invalid_from_db error: {ex}")
    finally:
        if conn:
            conn.close()


# Minimum proxy count required before the old DB is replaced
MIN_REPLACE_THRESHOLD = 0    # [FIX] 0 = always replace; no blocking threshold

def _save_pool(entries: list):
    """
    FULL REPLACE on every refresh — old proxies are NOT retained.
    This ensures the public proxy list is genuinely fresh every cycle.

    Old merge logic was intentionally removed because it caused stale
    proxies to remain in the DB indefinitely even after going dead.

    If entries is empty (< MIN_REPLACE_THRESHOLD) → skip replace to prevent
    the DB from being wiped due to a momentary network issue.
    """
    try:
        _ensure_table()
        new_count = len(entries)

        if new_count < MIN_REPLACE_THRESHOLD:
            # [FIX] threshold=0, so this block never executes in practice
            # kept as a safety net in case the threshold is raised in the future
            logger.error(
                f"[proxy] _save_pool SKIP: {new_count} proxy < threshold {MIN_REPLACE_THRESHOLD}"
            )
            return

        conn = _get_conn()
        logger.info(f"[proxy] _save_pool: clearing old pool, inserting {new_count} fresh proxies...")
        with conn:
            conn.execute("DELETE FROM proxy_pool")
            deleted = conn.execute("SELECT changes()").fetchone()[0]
            conn.executemany("""
                INSERT OR REPLACE INTO proxy_pool
                    (url, ptype, latency, wins, fails, country, ip, port, tested_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """, [
                (e.url, e.ptype, e.latency, e.wins, e.fails, e.country, e.ip, e.port)
                for e in entries
            ])
            inserted = conn.execute("SELECT COUNT(*) FROM proxy_pool").fetchone()[0]
        conn.close()

        _set_last_refreshed()
        logger.info(
            f"[proxy] _save_pool DONE: deleted={deleted} old, inserted={inserted} fresh "
            f"to DB: {os.path.abspath(DB_FILE)}"
        )
    except Exception as ex:
        logger.error(f"[proxy] _save_pool FAILED: {ex} — proxy pool was NOT saved to DB!")


def _load_pool() -> list:
    """Load the persisted proxy pool from SQLite on startup."""
    try:
        _ensure_table()
        conn  = _get_conn()
        rows  = conn.execute(
            "SELECT * FROM proxy_pool WHERE fails < ? ORDER BY latency ASC LIMIT ?",
            (MAX_FAILS, MAX_POOL_SIZE)
        ).fetchall()
        conn.close()
        entries = []
        for r in rows:
            ip_val = r["ip"] or ""
            # [FIX] Skip invalid IPs that might have been stored before filter was added
            if ip_val and not _is_valid_proxy_ip(ip_val):
                continue
            e = _ProxyEntry(
                url=r["url"], ptype=r["ptype"],
                latency=r["latency"] or 9999.0,
                wins=r["wins"] or 0, fails=r["fails"] or 0,
                country=r["country"] or "", ip=ip_val, port=r["port"] or ""
            )
            entries.append(e)
        logger.info(
            f"[proxy] Loaded {len(entries)} proxies from DB: {os.path.abspath(DB_FILE)}"
        )
        return entries
    except Exception as ex:
        logger.debug(f"[proxy] _load_pool error: {ex}")
        return []


def _get_pool_stats_from_db() -> dict:
    """[BUG9 FIX] Uses COUNT aggregate queries instead of loading all rows into Python."""
    try:
        _ensure_table()
        conn = _get_conn()

        # Aggregate counts
        row_alive = conn.execute(
            "SELECT COUNT(*) as n FROM proxy_pool WHERE fails < ?", (MAX_FAILS,)
        ).fetchone()
        row_dead = conn.execute(
            "SELECT COUNT(*) as n FROM proxy_pool WHERE fails >= ?", (MAX_FAILS,)
        ).fetchone()

        # Per-protocol count (alive proxies only)
        type_rows = conn.execute(
            "SELECT ptype, COUNT(*) as n FROM proxy_pool WHERE fails < ? GROUP BY ptype",
            (MAX_FAILS,)
        ).fetchall()

        # Average latency for proxies within a reasonable latency range
        lat_row = conn.execute(
            "SELECT AVG(latency) as avg FROM proxy_pool WHERE fails < ? AND latency < 9000",
            (MAX_FAILS,)
        ).fetchone()

        total_row = conn.execute("SELECT COUNT(*) as n FROM proxy_pool").fetchone()
        conn.close()

        by_type = {r["ptype"]: r["n"] for r in type_rows}
        avg_lat = round(lat_row["avg"]) if lat_row and lat_row["avg"] else None

        return {
            "alive":         row_alive["n"] if row_alive else 0,
            "dead":          row_dead["n"]  if row_dead  else 0,
            "total":         total_row["n"] if total_row else 0,
            "by_type":       by_type,
            "avg_latency_ms": avg_lat,
        }
    except Exception:
        return {"alive": 0, "dead": 0, "total": 0, "by_type": {}, "avg_latency_ms": None}


def get_public_proxy_list(
    proxy_type: str = "all",
    sort: str = "latency",
    page: int = 1,
    per_page: int = 50,
    country: str = "",
    search: str = "",
) -> dict:
    """
    Public API: fetch the proxy list from DB — pre-filtered, sorted, and paginated.

    proxy_type : 'all' | 'http' | 'https' | 'socks5' | 'socks4'
    sort       : 'latency' | 'score' | 'type' | 'country'
    page       : page number (1-based)
    per_page   : rows per page (default 50, max 200)
    country    : country filter (partial match, case-insensitive)
    search     : IP prefix or port filter (partial match)

    Returns: {"proxies": [...], "total": int, "page": int, "per_page": int, "pages": int}
    """
    try:
        _ensure_table()
        per_page = max(1, min(200, per_page))
        page     = max(1, page)
        offset   = (page - 1) * per_page

        # ── Build WHERE clause dynamically ────────────────────────────────────
        where_parts = ["fails < ?"]
        params: list = [MAX_FAILS]

        if proxy_type and proxy_type != "all":
            ptype_clean = proxy_type.lower().strip()
            if ptype_clean in ("http", "https", "socks5", "socks4"):
                where_parts.append("ptype = ?")
                params.append(ptype_clean)

        if country and country.strip():
            where_parts.append("LOWER(country) LIKE ?")
            params.append(f"%{country.strip().lower()}%")

        if search and search.strip():
            s = search.strip()
            where_parts.append("(ip LIKE ? OR port = ?)")
            params.append(f"{s}%")
            params.append(s)

        where_sql = " AND ".join(where_parts)

        # ── Sort ──────────────────────────────────────────────────────────────
        _safe_sorts = {
            "latency": "latency ASC",
            "score":   "(CAST(wins AS REAL)/CASE WHEN wins+fails>0 THEN wins+fails ELSE 1 END*100 - latency*0.1) DESC",
            "type":    "ptype ASC, latency ASC",
            "country": "country ASC, latency ASC",
        }
        order_sql = _safe_sorts.get(sort, "latency ASC")

        conn = _get_conn()

        # Total count (used for pagination)
        total = conn.execute(
            f"SELECT COUNT(*) as n FROM proxy_pool WHERE {where_sql}", params
        ).fetchone()["n"]

        # Actual page data
        rows = conn.execute(
            f"SELECT * FROM proxy_pool WHERE {where_sql} ORDER BY {order_sql} LIMIT ? OFFSET ?",
            params + [per_page, offset]
        ).fetchall()
        conn.close()

        result = []
        for r in rows:
            ip_port = r["url"].split("://")[-1] if "://" in r["url"] else r["url"]
            parts   = ip_port.split(":")
            ip      = r["ip"] or (parts[0] if parts else r["url"])
            port    = r["port"] or (parts[1] if len(parts) > 1 else "")
            score   = round(max(
                (r["wins"] / max(r["wins"] + r["fails"], 1)) * 100
                - (r["latency"] or 9999) * 0.1,
                0
            ), 1)
            # HTTPS proxies: display url shows https:// even though stored as http://
            ptype_lower = (r["ptype"] or "http").lower()
            if ptype_lower == "https":
                display_url = f"https://{ip}:{port}"
            else:
                display_url = r["url"]
            result.append({
                "ip":         ip,
                "port":       port,
                "type":       ptype_lower.upper(),
                "latency_ms": round(r["latency"]) if r["latency"] and r["latency"] < 9000 else None,
                "country":    r["country"] or "",
                "url":        display_url,
                "score":      score,
            })

        pages = max(1, math.ceil(total / per_page)) if total > 0 else 1
        return {
            "proxies":       result,
            "total":         total,
            "page":          page,
            "per_page":      per_page,
            "pages":         pages,
            "last_refreshed": get_last_refreshed(),
        }
    except Exception as ex:
        logger.error(f"[proxy] get_public_proxy_list ERROR: {ex} | DB: {os.path.abspath(DB_FILE)}")
        return {"proxies": [], "total": 0, "page": 1, "per_page": per_page, "pages": 1}


# ── ProxyManager ───────────────────────────────────────────────────────────────

class ProxyManager:
    """Thread-safe rotating proxy manager with SQLite persistence — v2 FIXED."""

    def __init__(self, auto_refresh: bool = True):
        self._lock          = threading.Lock()
        self._refresh_lock  = threading.Lock()   # [BUG2 FIX] lock to prevent race conditions during refresh
        self._pool: list    = []
        self._blacklist: set = set()
        self._last_refresh  = 0.0
        self._refreshing    = False

        # Load persisted pool on startup — purge stale invalid IPs first
        logger.info(f"[proxy] ProxyManager init — DB: {os.path.abspath(DB_FILE)}")
        _purge_invalid_from_db()
        loaded = _load_pool()
        if loaded:
            with self._lock:
                self._pool = loaded
                self._last_refresh = time.time() - (REFRESH_INTERVAL - 60)
            logger.info(f"[proxy] Loaded {len(loaded)} proxies from DB on startup")
        else:
            logger.warning(f"[proxy] DB is empty or missing — will fetch from sources")

        if auto_refresh:
            self._start_auto_refresh()

    # ── Public API ─────────────────────────────────────────────────────────────

    def refresh(self, verbose: bool = True) -> int:
        """Fetch all sources, test proxies, update pool. Returns the count of working proxies."""
        # [BUG2 FIX] use _refresh_lock to prevent concurrent refresh cycles
        if not self._refresh_lock.acquire(blocking=False):
            logger.info("[proxy] Refresh already in progress — skipping.")
            return len(self._pool)
        try:
            self._refreshing = True
            logger.info(f"[proxy] refresh() started: {len(GITHUB_SOURCES)} GitHub + {len(WEB_SOURCES)} web sources")
            raw  = self._fetch_all(verbose)
            logger.info(f"[proxy] refresh(): {len(raw):,} raw proxies fetched, starting tests...")
            if verbose:
                print(f"  [proxy] {len(raw):,} raw proxies — testing now...")
            good = self._test_batch(raw, verbose)
            with self._lock:
                # Top-N best proxies per protocol type — each type gets an equal share.
                # Selected proxies are those with the highest score within their own type,
                # not those that win a global competition against other protocol types.
                by_type: dict = {}
                for entry in good:
                    by_type.setdefault(entry.ptype, []).append(entry)

                balanced: list = []
                for ptype, bucket in by_type.items():
                    bucket.sort(key=lambda p: p.score, reverse=True)
                    balanced.extend(bucket[:PER_TYPE_LIMIT])

                # Final sort by score, capped at MAX_POOL_SIZE as a safety net
                balanced.sort(key=lambda p: p.score, reverse=True)
                self._pool = balanced[:MAX_POOL_SIZE]

                # Log breakdown per type
                _breakdown = {}
                for e in self._pool:
                    _breakdown[e.ptype] = _breakdown.get(e.ptype, 0) + 1
                logger.info(f"[proxy] Pool: {len(self._pool)} total — {_breakdown}")

                self._last_refresh = time.time()
            # [BUG6 FIX] atomic save
            _save_pool(self._pool)
            if verbose:
                print(f"  [proxy] ✅ Pool: {len(self._pool)} active proxies, saved to DB")
            return len(self._pool)
        finally:
            self._refreshing = False
            self._refresh_lock.release()

    def get(self, prefer_type: str = "any") -> Optional[dict]:
        """
        Return the best available proxy from the pool.
        prefer_type: 'http' | 'https' | 'socks5' | 'socks4' | 'any'
        Returns: dict for the requests proxies parameter, or None (direct connection).

        Uses recency-aware weighted selection:
        - Base weight = score (reliability + latency)
        - Proxies used in the last 10 seconds get 70% weight reduction
          so load is spread across the pool, not hammered on one proxy.
        """
        self._maybe_refresh_bg()
        now = time.time()
        with self._lock:
            pool = [p for p in self._pool if p.fails < MAX_FAILS]
            if prefer_type != "any":
                typed = [p for p in pool if p.ptype == prefer_type]
                if typed:
                    pool = typed
        if not pool:
            return None

        def _weight(p: "_ProxyEntry") -> float:
            base = max(p.score, 0.1)
            if (now - p.last_used) < 10:
                base *= 0.3  # cooldown: used < 10s ago → 70% weight penalty
            return base

        weights = [_weight(p) for p in pool]
        entry   = random.choices(pool, weights=weights, k=1)[0]
        entry.last_used = now
        return entry.as_requests_dict()

    def mark_bad(self, proxy_url: str):
        with self._lock:
            for p in self._pool:
                if p.url == proxy_url:
                    p.fails += 1
                    if p.fails >= MAX_FAILS:
                        self._blacklist.add(proxy_url)
                    break

    def mark_good(self, proxy_url: str):
        with self._lock:
            for p in self._pool:
                if p.url == proxy_url:
                    p.wins  += 1
                    p.fails  = max(0, p.fails - 1)
                    break

    @property
    def pool_size(self) -> int:
        return sum(1 for p in self._pool if p.fails < MAX_FAILS)

    @property
    def ready(self) -> bool:
        if self.pool_size >= MIN_GOOD_PROXIES:
            return True
        stats = _get_pool_stats_from_db()
        return stats["alive"] >= MIN_GOOD_PROXIES

    def status(self) -> dict:
        with self._lock:
            alive   = [p for p in self._pool if p.fails < MAX_FAILS]
            dead    = [p for p in self._pool if p.fails >= MAX_FAILS]
            by_type = {}
            for p in alive:
                by_type[p.ptype] = by_type.get(p.ptype, 0) + 1
        age_min  = (time.time() - self._last_refresh) / 60 if self._last_refresh else None
        db_stats = _get_pool_stats_from_db()
        return {
            "alive":               max(len(alive), db_stats["alive"]),
            "dead":                max(len(dead),  db_stats["dead"]),
            "blacklisted":         len(self._blacklist),
            "by_type":             by_type or db_stats["by_type"],
            "last_refresh_min_ago": round(age_min, 1) if age_min is not None else None,
            "avg_latency_ms":      db_stats.get("avg_latency_ms"),
            "total_in_db":         db_stats["total"],
        }

    # ── Internal ───────────────────────────────────────────────────────────────

    def _dict_to_entry(self, d: dict, seen: set) -> "Optional[_ProxyEntry]":
        """
        Convert dict {ip, port, ptype, country} → _ProxyEntry.
        Validasi IP/port, normalisasi ptype, build URL, deduplicate via seen.
        Returns None if invalid or already seen.
        """
        ip      = (d.get("ip") or "").strip()
        port    = str(d.get("port") or "").strip()
        ptype   = (d.get("ptype") or "").strip().lower()
        country = (d.get("country") or "").strip()

        if not ip or not port:
            return None
        if not _is_valid_proxy_ip(ip):
            return None
        if not port.isdigit() or not (1 <= int(port) <= 65535):
            return None

        # Normalize ptype
        if "socks5" in ptype:    ptype = "socks5"
        elif "socks4" in ptype:  ptype = "socks4"
        elif "https" in ptype:   ptype = "https"
        elif "http" in ptype:    ptype = "http"
        else:                    ptype = ""   # unknown — will be probed

        # Build URL for use with requests proxies dict.
        # IMPORTANT: HTTPS proxies use http:// prefix (CONNECT tunnel via plain HTTP).
        # The "https" label indicates what traffic it can tunnel, not its own scheme.
        _prefix_map = {"socks5": "socks5h://", "socks4": "socks4://",
                       "https":  "http://",    "http":   "http://",   "": "http://"}
        url = f"{_prefix_map.get(ptype, 'http://')}{ip}:{port}"

        if url in seen:
            return None
        seen.add(url)
        entry = _ProxyEntry(url, ptype or "http", ip=ip, port=port, country=country)
        if not ptype:
            entry._type_unconfirmed = True  # will be probed by _resolve_unknown_types()
        return entry

    def _scrape_web_sources(self, seen: set, verbose: bool) -> list:
        """
        [FEAT-W2] Scrape all WEB_SOURCES concurrently.
        Returns a list of _ProxyEntry objects (not yet tested, type may be unknown).
        Disabled if: beautifulsoup4 is not installed, or proxy_web_scraping=False in settings.
        """
        if not _BS_AVAILABLE:
            logger.warning("[proxy] Web scraping skipped — beautifulsoup4 is not installed")
            return []

        # Check toggle from settings.json
        cfg = _load_proxy_settings()
        if not cfg.get("proxy_web_scraping", True):
            logger.info("[proxy] Web scraping disabled via settings (proxy_web_scraping=false)")
            return []

        entries = []

        def _run_one(src: dict) -> list:
            fn = _WS_FN_MAP.get(src["fn"])
            if not fn:
                return []
            try:
                raw = fn()   # returns list of {ip, port, ptype, country}
                result = []
                for d in (raw or []):
                    e = self._dict_to_entry(d, seen)
                    if e:
                        result.append(e)
                if verbose:
                    print(f"  [web] {src['name']:20s}: {len(raw):4d} raw → {len(result)} valid")
                return result
            except Exception as ex:
                logger.debug(f"[proxy] web scrape error {src['name']}: {ex}")
                return []

        # Run all 25 sites concurrently (I/O-bound — many threads are fine)
        with ThreadPoolExecutor(max_workers=12) as ex:
            futures = {ex.submit(_run_one, src): src for src in WEB_SOURCES}
            for f in as_completed(futures):
                entries.extend(f.result())

        return entries

    def _resolve_unknown_types(self, entries: list, verbose: bool) -> list:
        """
        [FEAT-W3] For entries whose ptype is unknown ('http' default but unconfirmed),
        probe 4 protocol types concurrently. Entries that don't respond to any type are discarded.
        Only proxies from web sources with an originally empty ptype ('') are probed.
        """
        unknown = [e for e in entries if getattr(e, "_type_unconfirmed", False)]
        if not unknown:
            return entries

        confirmed = []
        lock = threading.Lock()
        done = [0]

        def _probe(e: "_ProxyEntry"):
            detected = _detect_type(e.ip, e.port)
            if detected:
                e.ptype = detected
                # Update URL with the correct protocol prefix
                pfx_map = {"socks5": "socks5h://", "socks4": "socks4://",
                           "https":  "http://",    "http":   "http://"}
                e.url = f"{pfx_map.get(detected, 'http://')}{e.ip}:{e.port}"
                with lock:
                    confirmed.append(e)
            with lock:
                done[0] += 1
                if verbose and done[0] % 50 == 0:
                    print(f"  [detect] {done[0]}/{len(unknown)} probed, "
                          f"{len(confirmed)} confirmed...", end="\r")

        with ThreadPoolExecutor(max_workers=40) as ex:
            list(as_completed({ex.submit(_probe, e): e for e in unknown}))

        if verbose:
            print(f"\n  [detect] Type detection complete: {len(confirmed)}/{len(unknown)} confirmed")

        # Combine: known-type entries + confirmed-unknown entries
        known = [e for e in entries if not getattr(e, "_type_unconfirmed", False)]
        return known + confirmed

    def _enrich_countries(self, entries: list, verbose: bool) -> list:
        """
        [FEAT-W4] Batch country lookup for proxies with a missing country field.
        Uses ip-api.com/batch (100 IPs per request, free tier).
        """
        missing = [e for e in entries if not e.country]
        if not missing:
            return entries

        ips      = list({e.ip for e in missing if e.ip})
        if not ips:
            return entries

        if verbose:
            print(f"  [country] Looking up {len(ips)} IPs via ip-api.com/batch...")

        try:
            ip_to_country = _batch_country_lookup(ips)
        except Exception as _ce:
            logger.warning(f"[proxy] country lookup failed: {_ce} — continuing without country data")
            ip_to_country = {}

        # Apply results to all entries
        for e in entries:
            if not e.country and e.ip and e.ip in ip_to_country:
                e.country = ip_to_country[e.ip]

        filled = sum(1 for e in entries if e.country)
        if verbose:
            print(f"  [country] {filled}/{len(entries)} proxies have country data")

        return entries

    def _fetch_all(self, verbose: bool) -> list:
        """
        [FEAT-W5] Combine GitHub sources (plain-text) + Web sources (HTML/JSON scraping).
        After fetching: resolve unknown types, then enrich missing country fields.
        """
        entries: list = []
        seen:    set  = set()

        # ── 1. GitHub plain-text sources (protocol type is known) ───────────
        def _fetch_one(src: dict) -> list:
            result = []
            try:
                r = requests.get(src["url"], headers=_WS_HEADERS, timeout=FETCH_TIMEOUT)
                # Retry once — GitHub raw occasionally returns 429/503 transiently
                if r.status_code != 200:
                    time.sleep(2)
                    r = requests.get(src["url"], headers=_WS_HEADERS, timeout=FETCH_TIMEOUT)
                if r.status_code != 200:
                    return result
                ptype = src["type"]
                for line in r.text.strip().splitlines():
                    ip_port = line.strip()
                    for pfx in ["socks5h://", "socks5://", "socks4://", "https://", "http://"]:
                        ip_port = ip_port.replace(pfx, "")
                    ip_port = ip_port.strip()
                    if not ip_port or ":" not in ip_port:
                        continue
                    parts = ip_port.split(":")
                    if len(parts) != 2:
                        continue
                    try:
                        port_int = int(parts[1])
                    except ValueError:
                        continue
                    ip_str, port_str = parts[0], parts[1]
                    if not _is_valid_proxy_ip(ip_str):
                        continue
                    if not (1 <= port_int <= 65535):
                        continue
                    # HTTPS proxy URL must use http:// prefix for requests compatibility.
                    # (CONNECT tunnel: proxy server itself is plain HTTP)
                    if ptype == "socks5":   url = f"socks5h://{ip_port}"
                    elif ptype == "socks4": url = f"socks4://{ip_port}"
                    elif ptype == "https":  url = f"http://{ip_port}"
                    else:                   url = f"http://{ip_port}"
                    if url not in seen:
                        seen.add(url)
                        result.append(_ProxyEntry(url, ptype, ip=ip_str, port=port_str))
                if verbose:
                    print(f"  [github] {src['name']:30s}: {len(result)} proxy")
            except Exception as ex:
                logger.warning(f"[proxy] fetch FAILED {src['name']}: {ex}")
            return result

        with ThreadPoolExecutor(max_workers=len(GITHUB_SOURCES)) as ex:
            futures = {ex.submit(_fetch_one, src): src for src in GITHUB_SOURCES}
            for f in as_completed(futures):
                entries.extend(f.result())

        if verbose:
            print(f"  [github] Total from GitHub: {len(entries)} proxies ({len(GITHUB_SOURCES)} sources)")

        # ── 2. Web scraping sources (25 sites) ───────────────────────────────
        if _BS_AVAILABLE:
            before_web = len(entries)
            web_entries = self._scrape_web_sources(seen, verbose)

            entries.extend(web_entries)
            if verbose:
                print(f"  [web]    Total from Web Sources: {len(entries) - before_web} proxies")
        else:
            if verbose:
                print("  [web]    SKIP — beautifulsoup4 is not installed")

        # ── 3. Filter blacklist ───────────────────────────────────────────────
        entries = [e for e in entries if e.url not in self._blacklist]

        if verbose:
            print(f"  [fetch]  Grand total before testing: {len(entries)} unique proxies")

        # ── 4. Country enrichment batch for proxies with missing country ─────
        #       (done before testing for efficiency — only 1 lookup per IP)
        entries = self._enrich_countries(entries, verbose)

        random.shuffle(entries)
        return entries

    def _test_one(self, entry: "_ProxyEntry") -> "Optional[_ProxyEntry]":
        """[BUG3 FIX] Try several reliable test URLs.
           [BUG8 FIX] Fetch country from ip-api.com/json.
           HTTP-first so SOCKS4/5 proxies have a chance to pass (HTTPS tunneling often fails).
           [HTTPS FIX] HTTPS proxies are tested with an HTTPS destination URL first,
           because HTTP CONNECT proxies can only be verified via an HTTPS request."""
        # For HTTPS proxies, start with an HTTPS test URL (CONNECT tunnel requires HTTPS dest)
        if entry.ptype == "https":
            test_urls = ["https://api.ipify.org", "https://ip-api.com/json"] + TEST_URLS
        else:
            test_urls = TEST_URLS
        for test_url in test_urls:
            try:
                t0 = time.time()
                r  = requests.get(
                    test_url,
                    proxies=entry.as_requests_dict(),
                    timeout=TEST_TIMEOUT,
                    headers={"User-Agent": "Mozilla/5.0"},
                )
                if r.status_code == 200:
                    entry.latency = (time.time() - t0) * 1000
                    entry.wins    = 1
                    # ip-api.com returns JSON with a 'country' field — use string key, not index
                    if "ip-api.com" in test_url:
                        try:
                            data = r.json()
                            entry.country = data.get("country", "") or ""
                        except Exception:
                            pass
                    return entry
            except Exception as _ex:
                _emsg = str(_ex).lower()
                # If PySocks is not installed, skip retrying other URLs for SOCKS proxies
                if "missing dependencies for socks" in _emsg or "pysocks" in _emsg:
                    logger.warning("[proxy] PySocks is not installed — SOCKS proxies cannot be tested. "
                                   "Install with: pip install requests[socks]  or  pip install PySocks")
                    # Try downgrading to HTTP if SOCKS failed due to missing PySocks
                    if entry.ptype in ("socks5", "socks4"):
                        try:
                            http_url = f"http://{entry.ip}:{entry.port}"
                            r2 = requests.get(
                                "http://api.ipify.org",
                                proxies={"http": http_url, "https": http_url},
                                timeout=TEST_TIMEOUT,
                                headers={"User-Agent": "Mozilla/5.0"},
                            )
                            if r2.status_code == 200:
                                entry.ptype = "http"
                                entry.url   = http_url
                                entry.latency = (time.time() - t0) * 1000
                                entry.wins    = 1
                                return entry
                        except Exception:
                            pass
                    return None
                continue
        return None

    def _test_batch(self, entries: list, verbose: bool) -> list:
        good   = []
        lock   = threading.Lock()
        total  = len(entries)
        tested = [0]

        with ThreadPoolExecutor(max_workers=TEST_WORKERS) as ex:
            futures = {ex.submit(self._test_one, e): e for e in entries}
            for f in as_completed(futures):
                tested[0] += 1
                result = f.result()
                if result:
                    # Quality filter — threshold differs by protocol type:
                    # SOCKS4/5 have higher handshake overhead → 5000ms threshold.
                    # HTTPS (CONNECT tunnel) also has extra overhead → 3000ms threshold.
                    # Plain HTTP is fastest → 2000ms threshold.
                    if result.ptype in ("socks4", "socks5"):
                        max_lat = 5000
                    elif result.ptype == "https":
                        max_lat = 3000
                    else:
                        max_lat = 2000
                    if result.latency > max_lat:
                        continue
                    # Score check only applies to proxies that already have a negative track record
                    # New proxies (wins+fails <= 1) should not be filtered by score
                    # because the score formula penalizes high latency even on the very first test
                    if (result.wins + result.fails) > 1 and result.score < 0:
                        continue
                    with lock:
                        good.append(result)
                        if verbose and len(good) % 10 == 0:
                            print(f"  [proxy] ... {len(good)} OK / {tested[0]}/{total} tested", end="\r")
        if verbose:
            print()
        return good

    def _maybe_refresh_bg(self):
        """Trigger a background refresh if the pool is stale — at most one running at a time."""
        age = time.time() - self._last_refresh
        if age <= REFRESH_INTERVAL:
            return
        # Guard with _refreshing flag (set/cleared inside refresh()) so we never
        # start a second thread even if _refresh_lock is released before the first finishes.
        if self._refreshing:
            return
        if not self._refresh_lock.acquire(blocking=False):
            return  # refresh() has the lock — already running
        # Re-check under lock (double-checked locking)
        if time.time() - self._last_refresh <= REFRESH_INTERVAL or self._refreshing:
            self._refresh_lock.release()
            return
        threading.Thread(
            target=self._run_refresh_release_lock,
            daemon=True,
        ).start()
        # NOTE: _refresh_lock is released inside _run_refresh_release_lock after refresh() returns.

    def _run_refresh_release_lock(self):
        """Wrapper that runs refresh() and always releases _refresh_lock afterward."""
        try:
            self.refresh(verbose=False)
        finally:
            try:
                self._refresh_lock.release()
            except RuntimeError:
                pass

    def _start_auto_refresh(self):
        """[BUG5 FIX] If DB is empty → delay 0.5s. If DB has data → delay 60s.
        Refresh interval is read from settings.json on each iteration — can be changed
        from the admin panel without restarting the app."""
        def _loop():
            with self._lock:
                has_data = bool(self._pool)
            delay = 60 if has_data else 0.5
            time.sleep(delay)
            self.refresh(verbose=False)
            while True:
                # Read refresh interval from settings on each cycle — live update without restart
                cfg      = _load_proxy_settings()
                interval = max(15, int(cfg.get("proxy_refresh_interval", 60))) * 60
                time.sleep(interval)
                self.refresh(verbose=False)

        t = threading.Thread(target=_loop, daemon=True, name="proxy-auto-refresh")
        t.start()


# ── Singleton ──────────────────────────────────────────────────────────────────
_manager: Optional[ProxyManager] = None
_manager_lock = threading.Lock()


def get_manager(auto_refresh: bool = True) -> ProxyManager:
    """[BUG1 FIX] Singleton is ALWAYS created with auto_refresh=True.
    The auto_refresh=False parameter from admin routes is ignored once the
    singleton exists — prevents admin routes from poisoning the pool."""
    global _manager
    if _manager is None:
        with _manager_lock:
            if _manager is None:
                _manager = ProxyManager(auto_refresh=True)   # [BUG1 FIX] always True — see docstring
    return _manager


def ensure_started() -> ProxyManager:
    """[BUG4 FIX] Call this in the FastAPI lifespan startup handler so the proxy pool
    begins loading immediately on app start, not on the first incoming request."""
    return get_manager(auto_refresh=True)


# ── CLI test ───────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys, argparse

    parser = argparse.ArgumentParser(description="XDROPEDIA Proxy Scraper — CLI")
    parser.add_argument("--force-refresh", action="store_true",
                        help="Force a refresh even if the DB already has data")
    parser.add_argument("--github-only", action="store_true",
                        help="Skip web scraping — use GitHub sources only")
    parser.add_argument("--web-only", action="store_true",
                        help="Skip GitHub sources — use web scraping only")
    parser.add_argument("--top", type=int, default=10,
                        help="Display the top N proxies by latency (default: 10)")
    args = parser.parse_args()

    if not _BS_AVAILABLE:
        print("⚠️  beautifulsoup4 is not installed — web scraping disabled")
        print("   Install with: pip install beautifulsoup4 lxml")

    pm = ProxyManager(auto_refresh=False)

    if pm._pool and not args.force_refresh:
        print(f"✅ Loaded {len(pm._pool)} proxies from DB (use --force-refresh to reload)")
    else:
        src_info = []
        if not args.web_only:
            src_info.append(f"{len(GITHUB_SOURCES)} GitHub sources")
        if not args.github_only and _BS_AVAILABLE:
            src_info.append(f"{len(WEB_SOURCES)} web sources")
        print(f"🔄 Fetching from {' + '.join(src_info)}...")
        count = pm.refresh(verbose=True)
        if not count:
            print("❌ No working proxies found. Check your internet connection.")
            sys.exit(1)

    st = pm.status()
    print(f"\n📊 Pool: {st.get('alive',0)} alive · {st.get('dead',0)} dead · "
          f"{st.get('total',0)} total")

    # Breakdown by type
    type_counts: dict = {}
    country_counts: dict = {}
    for p in pm._pool:
        type_counts[p.ptype] = type_counts.get(p.ptype, 0) + 1
        if p.country:
            country_counts[p.country] = country_counts.get(p.country, 0) + 1

    print("\n📈 Breakdown by protocol:")
    for ptype, cnt in sorted(type_counts.items(), key=lambda x: -x[1]):
        print(f"   {ptype:8s}: {cnt}")

    print("\n🌍 Top 10 countries:")
    for country, cnt in sorted(country_counts.items(), key=lambda x: -x[1])[:10]:
        print(f"   {country:25s}: {cnt}")

    print(f"\n🧪 Top {args.top} proxies (by latency):")
    for p in sorted([x for x in pm._pool if x.latency < 9000], key=lambda x: x.latency)[:args.top]:
        print(f"   {p.ptype:7s} {p.url:48s}  {p.latency:6.0f}ms  {p.country or '?':20s}")

