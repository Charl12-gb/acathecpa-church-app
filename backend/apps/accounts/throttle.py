"""
Small cache-based counters against brute force and spam.

Uses Django's cache: files on disk (settings.CACHES, folder CACHE_DIR), shared by
every process of the API, so the counters hold across workers. The file cache has
no atomic increment: a burst of simultaneous requests may pass the limit by one
or two tries, which is acceptable here.

Login: three counters over 15 minutes.
- per account and address (5): the usual typing mistakes;
- per account, every address together (15): an attacker with several addresses;
- per address, every account together (30): one address trying many accounts.
IPv6 addresses count per /64 block (one subscriber usually owns a whole /64).
A successful password reset lifts the three blocks for that account.
"""
from __future__ import annotations

import ipaddress
import math
import time

from django.core.cache import cache

LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_MAX_PER_ACCOUNT_AND_IP = 5
# Every address together: several addresses must not multiply the tries.
LOGIN_MAX_PER_ACCOUNT = 15
# Higher: a school or a cybercafé often shares one public address.
LOGIN_MAX_PER_IP = 30

CONTACT_WINDOW_SECONDS = 60 * 60
CONTACT_MAX_PER_IP = 5

# At most one confirmation email per user and per minute.
RESEND_VERIFICATION_SECONDS = 60

# Current password typed when changing it (profile): a stolen session must not
# be enough to guess it.
PASSWORD_CHANGE_WINDOW_SECONDS = 15 * 60
PASSWORD_CHANGE_MAX_FAILURES = 5


def client_ip(request) -> str:
    """Address used by the counters; an IPv6 address stands for its /64 block."""
    raw = (request.META.get("REMOTE_ADDR", "") or "").strip()
    try:
        ip = ipaddress.ip_address(raw)
    except ValueError:
        return raw or "unknown"
    if ip.version == 6:
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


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


def _account_generation(identifier: str) -> str:
    """Changes when the account's block is lifted (successful password reset)."""
    return str(cache.get(f"login-gen:{identifier}", 0))


def _login_keys(request, identifier: str):
    """(account + address, account, address) counters."""
    ip = client_ip(request)
    identifier = identifier.strip().lower()
    generation = _account_generation(identifier)
    return (
        f"login-fail:{ip}:{identifier}:{generation}",
        f"login-fail-account:{identifier}:{generation}",
        f"login-fail-ip:{ip}",
    )


def _ip_block_lifted(identifier: str) -> bool:
    """The account's password was reset in the last 15 minutes: the block of its address is lifted."""
    return cache.get(f"login-ipfree:{identifier.strip().lower()}") is not None


def login_blocked(request, identifier: str) -> bool:
    return login_retry_after(request, identifier) > 0


def login_retry_after(request, identifier: str) -> int:
    """Seconds before a new login attempt is allowed (0: allowed now)."""
    pair, account, ip = _login_keys(request, identifier)
    waits = []
    if _count(pair) >= LOGIN_MAX_PER_ACCOUNT_AND_IP:
        waits.append(_seconds_left(pair, LOGIN_WINDOW_SECONDS))
    if _count(account) >= LOGIN_MAX_PER_ACCOUNT:
        waits.append(_seconds_left(account, LOGIN_WINDOW_SECONDS))
    if _count(ip) >= LOGIN_MAX_PER_IP and not _ip_block_lifted(identifier):
        waits.append(_seconds_left(ip, LOGIN_WINDOW_SECONDS))
    return max(waits) if waits else 0


def login_failed(request, identifier: str) -> None:
    for key in _login_keys(request, identifier):
        _hit(key, LOGIN_WINDOW_SECONDS)


def login_succeeded(request, identifier: str) -> None:
    pair, account, _ip = _login_keys(request, identifier)
    cache.delete_many([pair, f"{pair}:start", account, f"{account}:start"])


def login_unblock_account(*identifiers: str) -> None:
    """
    Lifts the block of an account (after a successful password reset: whoever
    chose the new password owns the mailbox), from every address. The per-address
    counter (LOGIN_MAX_PER_IP) keeps protecting the other accounts, but no longer
    applies to this one for 15 minutes.
    """
    for identifier in identifiers:
        if identifier:
            identifier = identifier.strip().lower()
            # New generation = new, empty counters; the old ones expire on their own.
            # No expiry: the old counters must never be read again.
            cache.set(f"login-gen:{identifier}", time.time_ns(), None)
            cache.set(f"login-ipfree:{identifier}", time.time(), LOGIN_WINDOW_SECONDS)


def password_change_retry_after(user) -> int:
    """Seconds before the current password may be tried again (0: allowed now)."""
    key = f"pwd-change-fail:{user.pk}"
    if _count(key) >= PASSWORD_CHANGE_MAX_FAILURES:
        return _seconds_left(key, PASSWORD_CHANGE_WINDOW_SECONDS)
    return 0


def password_change_failed(user) -> None:
    _hit(f"pwd-change-fail:{user.pk}", PASSWORD_CHANGE_WINDOW_SECONDS)


def password_change_succeeded(user) -> None:
    key = f"pwd-change-fail:{user.pk}"
    cache.delete_many([key, f"{key}:start"])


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


def quota_retry_after(key: str, limit: int, window: int) -> int:
    """Seconds before ``key`` may be used again (0: allowed now), without counting."""
    if _count(key) >= limit:
        return _seconds_left(key, window)
    return 0


def quota_hit(key: str, window: int) -> None:
    """Counts one use of ``key`` over ``window`` seconds (see quota_retry_after)."""
    _hit(key, window)
