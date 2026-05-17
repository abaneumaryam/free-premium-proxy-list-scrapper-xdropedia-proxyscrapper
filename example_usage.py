#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
example_usage.py — Proxy Manager SDK Usage Examples
=====================================================
Demonstrates how to use proxy_manager.py directly in your Python project
without running the full FastAPI server.

Run:
    python example_usage.py
"""

import requests
import time


# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE 1 — Basic proxy rotation
# ─────────────────────────────────────────────────────────────────────────────

def example_basic_rotation():
    """Get a random working proxy and make a request through it."""
    print("\n" + "="*60)
    print("EXAMPLE 1 — Basic Proxy Rotation")
    print("="*60)

    from proxy_manager import get_manager

    pm = get_manager()   # Singleton: auto-refreshes every 60 min in background

    # Wait until pool is ready (first run fetches + tests all sources)
    print("Waiting for proxy pool to be ready...")
    while not pm.ready:
        print(f"  Pool size: {pm.pool_size} / waiting...")
        time.sleep(5)

    print(f"Pool ready! {pm.pool_size} proxies available.")

    # Get a random working proxy (weighted by score)
    proxy = pm.get()
    if proxy is None:
        print("No proxies available — pool may still be loading.")
        return

    print(f"Using proxy: {proxy}")

    try:
        r = requests.get(
            "https://httpbin.org/ip",
            proxies=proxy,
            timeout=10,
        )
        print(f"Response IP: {r.json()}")
        pm.mark_good(proxy["http"])   # reward — improves proxy score
    except Exception as e:
        print(f"Request failed: {e}")
        pm.mark_bad(proxy["http"])    # penalize — reduces proxy score


# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE 2 — Protocol-specific proxy
# ─────────────────────────────────────────────────────────────────────────────

def example_protocol_specific():
    """Request a specific protocol (SOCKS5 only)."""
    print("\n" + "="*60)
    print("EXAMPLE 2 — Protocol-Specific Proxy (SOCKS5)")
    print("="*60)

    from proxy_manager import get_manager

    pm = get_manager()

    proxy = pm.get(prefer_type="socks5")
    if proxy:
        print(f"SOCKS5 proxy: {proxy}")
        try:
            r = requests.get("http://api.ipify.org", proxies=proxy, timeout=12)
            print(f"Outbound IP via SOCKS5: {r.text.strip()}")
        except Exception as e:
            print(f"SOCKS5 request failed: {e}")
    else:
        print("No SOCKS5 proxies available. Try 'http' or 'socks4' instead.")


# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE 3 — Retry loop with proxy rotation
# ─────────────────────────────────────────────────────────────────────────────

def example_retry_loop(url: str = "https://httpbin.org/get", max_tries: int = 5):
    """Rotate proxies automatically on failure until success or max_tries."""
    print("\n" + "="*60)
    print("EXAMPLE 3 — Retry Loop with Proxy Rotation")
    print("="*60)

    from proxy_manager import get_manager

    pm = get_manager()

    for attempt in range(1, max_tries + 1):
        proxy = pm.get()
        if proxy is None:
            print("Pool empty — trying direct connection.")
            proxy = {}  # no proxy

        print(f"Attempt {attempt}: proxy={proxy.get('http', 'direct')}")
        try:
            r = requests.get(url, proxies=proxy or None, timeout=10)
            if r.status_code == 200:
                print(f"  ✅ Success! Status {r.status_code}")
                if proxy.get("http"):
                    pm.mark_good(proxy["http"])
                return r
        except Exception as e:
            print(f"  ❌ Failed: {e}")
            if proxy.get("http"):
                pm.mark_bad(proxy["http"])

    print("All attempts failed.")
    return None


# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE 4 — Pool statistics
# ─────────────────────────────────────────────────────────────────────────────

def example_pool_stats():
    """Print pool status and breakdown."""
    print("\n" + "="*60)
    print("EXAMPLE 4 — Pool Statistics")
    print("="*60)

    from proxy_manager import get_manager, _get_pool_stats_from_db, get_last_refreshed

    pm    = get_manager()
    stats = pm.status()
    db    = _get_pool_stats_from_db()

    print(f"In-memory pool: {stats['alive']} alive / {stats['dead']} dead")
    print(f"DB pool:        {db['alive']} alive / {db['dead']} dead / {db['total']} total")
    print(f"Avg latency:    {stats.get('avg_latency_ms', '—')} ms")
    print(f"Last refreshed: {get_last_refreshed() or 'never'}")
    print(f"By type:        {stats.get('by_type', {})}")


# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE 5 — Standalone proxy list scrape (no server, no DB)
# ─────────────────────────────────────────────────────────────────────────────

def example_standalone_scrape():
    """
    Directly scrape GitHub proxy sources and print the first 10 results.
    Useful for quick testing or embedding in a script.
    """
    print("\n" + "="*60)
    print("EXAMPLE 5 — Quick Standalone Scrape (GitHub sources only)")
    print("="*60)

    from proxy_manager import GITHUB_SOURCES
    import concurrent.futures

    def fetch(src):
        try:
            r = requests.get(src["url"], timeout=20)
            lines = [l.strip() for l in r.text.strip().splitlines() if ":" in l]
            return src["name"], src["type"], lines[:5]
        except Exception as e:
            return src["name"], src["type"], []

    print(f"Fetching from {len(GITHUB_SOURCES)} GitHub sources...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        results = list(ex.map(fetch, GITHUB_SOURCES))

    for name, ptype, proxies in results:
        print(f"  [{ptype:7s}] {name:30s}: {len(proxies)} sample proxies")
        for p in proxies[:2]:
            print(f"           → {p}")


# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE 6 — REST API usage (if server is running)
# ─────────────────────────────────────────────────────────────────────────────

def example_rest_api(base_url: str = "http://localhost:8000"):
    """Use the REST API to get proxies — no Python import needed."""
    print("\n" + "="*60)
    print(f"EXAMPLE 6 — REST API (server at {base_url})")
    print("="*60)

    try:
        # Get 5 SOCKS5 proxies sorted by latency
        r = requests.get(f"{base_url}/api/proxy-list", params={
            "type": "socks5", "sort": "latency", "per_page": 5
        }, timeout=5)
        data = r.json()
        print(f"Total SOCKS5 proxies: {data['total']}")
        for p in data["proxies"]:
            lat = f"{p['latency_ms']}ms" if p.get("latency_ms") else "—"
            print(f"  {p['ip']:20s}:{p['port']:<6} {p['type']:7s} {lat:8s} {p.get('country','')}")

        # Get plain-text list
        r2 = requests.get(f"{base_url}/api/proxy-list.txt", params={"type": "http", "limit": 3})
        print(f"\nPlain-text HTTP proxies:\n{r2.text}")

    except Exception as e:
        print(f"Could not reach server at {base_url}: {e}")
        print("Start the server first: python app.py")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys

    examples = {
        "1": example_basic_rotation,
        "2": example_protocol_specific,
        "3": example_retry_loop,
        "4": example_pool_stats,
        "5": example_standalone_scrape,
        "6": example_rest_api,
    }

    if len(sys.argv) > 1:
        key = sys.argv[1]
        if key in examples:
            examples[key]()
        else:
            print(f"Unknown example: {key}. Choose 1–6.")
    else:
        print("Available examples:")
        print("  python example_usage.py 1  — Basic proxy rotation")
        print("  python example_usage.py 2  — SOCKS5 specific")
        print("  python example_usage.py 3  — Retry loop")
        print("  python example_usage.py 4  — Pool statistics")
        print("  python example_usage.py 5  — Quick scrape (no server needed)")
        print("  python example_usage.py 6  — REST API usage")
        print()
        print("Running example 5 (no server needed)...")
        example_standalone_scrape()
