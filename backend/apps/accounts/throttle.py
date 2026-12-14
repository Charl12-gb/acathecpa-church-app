"""
Small cache-based counters against brute force and spam.

Uses Django's cache (local memory by default: counters are per process; set a
shared cache such as Redis in production to count across workers).
"""
from __future__ import annotations

import math
import time

from django.core.cache import cache

LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_MAX_PER_ACCOUNT_AND_IP = 5
# Higher: a school or a cybercafé often shares one public address.
LOGIN_MAX_PER_IP = 30

CONTACT_WINDOW_SECONDS = 60 * 60
CONTACT_MAX_PER_IP = 5

# At most one confirmation email per user and per minute.
RESEND_VERIFICATION_SECONDS = 60


def client_ip(request) -> str:
    return request.META.get("REMOTE_ADDR", "") or "unknown"


def _count(key: str) -> int:
    return cache.get(key, 0)


def _hit(key: str, window: int) -> None:
    if cache.add(key, 1, window):
        # Remember when the window started, to tell how long the block lasts.
        cache.set(f"{key}:start", time.time(), window)
        return
    try:
        cache.incr(key)
    except ValueError:  # expired between add() and incr()
        cache.set(key, 1, window)
        cache.set(f"{key}:start", time.time(), window)


def _seconds_left(key: str, window: int) -> int:
    started = cache.get(f"{key}:start")
    if started is None:
        return window
    return max(1, int(math.ceil(started + window - time.time())))


def _login_keys(request, identifier: str):
    ip = client_ip(request)
    return f"login-fail:{ip}:{identifier.strip().lower()}", f"login-fail-ip:{ip}"


def login_blocked(request, identifier: str) -> bool:
    return login_retry_after(request, identifier) > 0


def login_retry_after(request, identifier: str) -> int:
    """Seconds before a new login attempt is allowed (0: allowed now)."""
    pair, ip = _login_keys(request, identifier)
    waits = []
    if _count(pair) >= LOGIN_MAX_PER_ACCOUNT_AND_IP:
        waits.append(_seconds_left(pair, LOGIN_WINDOW_SECONDS))
    if _count(ip) >= LOGIN_MAX_PER_IP:
        waits.append(_seconds_left(ip, LOGIN_WINDOW_SECONDS))
    return max(waits) if waits else 0


def login_failed(request, identifier: str) -> None:
    for key in _login_keys(request, identifier):
        _hit(key, LOGIN_WINDOW_SECONDS)


def login_succeeded(request, identifier: str) -> None:
    pair = _login_keys(request, identifier)[0]
    cache.delete_many([pair, f"{pair}:start"])


def contact_allowed(request) -> bool:
    key = f"contact:{client_ip(request)}"
    if _count(key) >= CONTACT_MAX_PER_IP:
        return False
    _hit(key, CONTACT_WINDOW_SECONDS)
    return True


def resend_verification_retry_after(user) -> int:
    """0 and starts the delay if a new confirmation email may be sent, else the seconds to wait."""
    key = f"resend-verify:{user.pk}"
    if cache.add(key, time.time(), RESEND_VERIFICATION_SECONDS):
        return 0
    started = cache.get(key) or time.time()
    return max(1, int(math.ceil(started + RESEND_VERIFICATION_SECONDS - time.time())))
