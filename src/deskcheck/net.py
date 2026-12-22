from __future__ import annotations

import json
import math
import os
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Optional

from . import __version__


def _ssl_context() -> ssl.SSLContext:
    """Prefer certifi's CA bundle: python.org builds on macOS ship without system certificates."""
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


_SSL = _ssl_context()

UA = f"deskcheck/{__version__} (https://pypi.org/project/deskcheck/)"


_INTERVALS = {
    "export.arxiv.org": 3.0,
    "dblp.org": 1.0,
    "api.openalex.org": 0.1,
    "api.crossref.org": 0.05,
    "api.datacite.org": 0.1,
}
_hosts = {host: (threading.Lock(), None) for host in _INTERVALS}
_blocked = {}
_block_lock = threading.Lock()


class RateLimited(ConnectionError):
    """The host has asked us to stop requesting results."""


def _check_block(host):
    with _block_lock:
        if host in _blocked:
            until, remaining = _blocked[host]
            wait = until - time.monotonic()
            if wait > 0:
                raise RateLimited(f"{host}: retry in {math.ceil(wait)}s{remaining}")
            del _blocked[host]


def _block(host, wait, headers):
    remaining = headers.get("X-RateLimit-Remaining")
    suffix = f", X-RateLimit-Remaining: {remaining}" if remaining is not None else ""
    with _block_lock:
        until = time.monotonic() + wait
        if host not in _blocked or until > _blocked[host][0]:
            _blocked[host] = until, suffix
    raise RateLimited(f"{host}: retry in {math.ceil(wait)}s{suffix}") from None


def _throttle(host):
    _check_block(host)
    if host not in _hosts:
        return
    lock, _ = _hosts[host]
    with lock:
        _, last = _hosts[host]
        if last is not None:
            wait = last + _INTERVALS[host] - time.monotonic()
            if wait > 0:
                time.sleep(wait)
        _check_block(host)
        _hosts[host] = lock, time.monotonic()


def _retry_after(value):
    if not value:
        return None
    if value.strip().isdigit():
        return int(value)
    try:
        return max(0, parsedate_to_datetime(value).timestamp() - time.time())
    except (TypeError, ValueError, OverflowError):
        return None


def http_get(url: str, timeout: float = 15.0, retries: int = 2) -> Optional[str]:
    """GET a URL and return the body, or None on 404. Raises on persistent network errors."""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname
    params = {}
    mailto = os.environ.get("DESKCHECK_MAILTO")
    if mailto and host in ("api.crossref.org", "api.openalex.org"):
        params["mailto"] = mailto
    if host == "api.openalex.org":
        key = os.environ.get("DESKCHECK_OPENALEX_KEY") or os.environ.get("OPENALEX_API_KEY")
        if key:
            params["api_key"] = key
    if params:
        query = "&".join(filter(None, (parts.query, urllib.parse.urlencode(params))))
        url = parts._replace(query=query).geturl()
    last: Optional[Exception] = None
    for attempt in range(retries + 1):
        _throttle(host)
        delay = 1.5 * (attempt + 1)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as r:
                return r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                break
            if e.code in (429, 503):
                headers = e.headers or {}
                wait = _retry_after(headers.get("Retry-After"))
                if wait is not None:
                    if wait > 20 or attempt == retries:
                        _block(host, wait, headers)
                    delay = wait
                elif e.code == 429 and attempt == retries:
                    _block(host, 600, headers)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
        if attempt < retries:
            time.sleep(delay)
    # Avoid including credential-bearing URLs in diagnostics.
    if "api_key" in params:
        raise ConnectionError(f"{host}: {type(last).__name__}") from None
    raise ConnectionError(f"{host}: {last}")


class Cache:
    def __init__(self, path: Optional[Path] = None):
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
        self.path = path or base / "deskcheck" / "refs.json"
        try:
            self.data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.data = {}

    def get(self, key: str):
        return self.data.get(key)

    def set(self, key: str, value) -> None:
        self.data[key] = value

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=0))
        except OSError:
            pass
