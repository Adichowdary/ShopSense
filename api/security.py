"""
Security utilities for FastAPI authentication:
1. Trusted-proxy-aware client IP extraction (prevents X-Forwarded-For spoofing).
2. Django HttpRequest bridge for django-axes compatibility.
3. Shared Redis-backed sliding-window rate limiter with thread-safe in-process fallback.
"""

from __future__ import annotations

import ipaddress
import logging
import threading
import time
from collections import defaultdict, deque
from typing import Tuple

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest
from fastapi import Request

logger = logging.getLogger("accounts")

RATE_LIMIT_MAX_FAILURES = 5
RATE_LIMIT_WINDOW_SECONDS = 60

_FALLBACK_LOCK = threading.Lock()
_FALLBACK_FAILURES: dict[str, deque[float]] = defaultdict(deque)


def _is_valid_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def _is_trusted_proxy_peer(peer_ip: str) -> bool:
    """Return True if the direct TCP peer is a local/private reverse proxy or testclient."""
    if not peer_ip or peer_ip == "testclient":
        return True
    try:
        addr = ipaddress.ip_address(peer_ip)
        return addr.is_private or addr.is_loopback or addr.is_link_local
    except ValueError:
        return False


def extract_client_ip(request: Request) -> str:
    """
    Extract the verified client IP without trusting client-spoofed left-most X-Forwarded-For entries.

    When behind N trusted reverse proxies (AXES_IPWARE_PROXY_COUNT, default 1 on Render),
    the proxy appends the real connecting IP to the right of X-Forwarded-For. We peel
    `proxy_count` hops from the right rather than taking index 0.
    """
    peer_host = request.client.host if request.client and request.client.host else ""
    xff = request.headers.get("x-forwarded-for", "")
    proxy_count = max(1, int(getattr(settings, "AXES_IPWARE_PROXY_COUNT", 1) or 1))

    if xff and _is_trusted_proxy_peer(peer_host):
        candidates = [part.strip() for part in xff.split(",") if part.strip()]
        valid_candidates = [c for c in candidates if _is_valid_ip(c)]
        if valid_candidates:
            idx = max(0, len(valid_candidates) - proxy_count)
            return valid_candidates[idx]

    if _is_valid_ip(peer_host):
        return peer_host
    return "0.0.0.0"


def build_django_auth_request(request: Request, client_ip: str) -> HttpRequest:
    """Build a minimal Django HttpRequest so AxesStandaloneBackend receives request metadata."""
    django_req = HttpRequest()
    django_req.method = "POST"
    django_req.path = request.url.path
    django_req.META["REMOTE_ADDR"] = client_ip
    django_req.META["HTTP_USER_AGENT"] = request.headers.get("user-agent", "")[:256]
    django_req.META["HTTP_ACCEPT"] = request.headers.get("accept", "")[:256]
    django_req.META["SERVER_NAME"] = request.url.hostname or "localhost"
    django_req.META["SERVER_PORT"] = str(request.url.port or 443)
    return django_req


def _cache_key(client_ip: str) -> str:
    return f"shopsense:api_auth_fail:{client_ip}"


def _fallback_prune(client_ip: str, now: float) -> deque[float]:
    dq = _FALLBACK_FAILURES[client_ip]
    cutoff = now - RATE_LIMIT_WINDOW_SECONDS
    while dq and dq[0] <= cutoff:
        dq.popleft()
    return dq


def check_rate_limit(client_ip: str) -> Tuple[bool, int]:
    """
    Check if `client_ip` is currently rate-limited.

    Returns `(is_limited, retry_after_seconds)`.
    """
    key = _cache_key(client_ip)
    try:
        count = cache.get(key)
        if count is not None and int(count) >= RATE_LIMIT_MAX_FAILURES:
            ttl_fn = getattr(cache, "ttl", None)
            retry_after = int(ttl_fn(key)) if callable(ttl_fn) else RATE_LIMIT_WINDOW_SECONDS
            return True, max(1, retry_after or RATE_LIMIT_WINDOW_SECONDS)
    except Exception:
        pass

    now = time.monotonic()
    with _FALLBACK_LOCK:
        dq = _fallback_prune(client_ip, now)
        if len(dq) >= RATE_LIMIT_MAX_FAILURES:
            retry_after = max(1, int(RATE_LIMIT_WINDOW_SECONDS - (now - dq[0])))
            return True, retry_after
    return False, 0


def record_auth_failure(client_ip: str) -> None:
    """Record a failed token authentication attempt in shared cache with in-process fallback."""
    key = _cache_key(client_ip)
    cache_recorded = False
    try:
        # cache.add preserves the initial window TTL across subsequent incr() calls
        added = cache.add(key, 0, timeout=RATE_LIMIT_WINDOW_SECONDS)
        if added or cache.get(key) is not None:
            cache.incr(key)
            cache_recorded = True
    except Exception:
        cache_recorded = False

    if not cache_recorded:
        now = time.monotonic()
        with _FALLBACK_LOCK:
            dq = _fallback_prune(client_ip, now)
            dq.append(now)


def clear_auth_failures(client_ip: str) -> None:
    """Clear failed attempt counters after a successful authentication."""
    key = _cache_key(client_ip)
    try:
        cache.delete(key)
    except Exception:
        pass
    with _FALLBACK_LOCK:
        _FALLBACK_FAILURES.pop(client_ip, None)


def reset_fallback_rate_limiter() -> None:
    """Reset in-process fallback state (for isolated unit tests)."""
    with _FALLBACK_LOCK:
        _FALLBACK_FAILURES.clear()
