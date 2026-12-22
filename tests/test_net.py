import io
import urllib.error
from email.utils import formatdate
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from deskcheck import net


@pytest.fixture
def requests(monkeypatch):
    now = 0.0

    def sleep(seconds):
        nonlocal now
        now += seconds

    calls = []

    def get(req, **kwargs):
        calls.append((req.full_url, now))
        return io.BytesIO(b"ok")

    monkeypatch.setattr(net, "_blocked", {})
    monkeypatch.setattr(net, "_hosts", {host: (lock, None) for host, (lock, _) in net._hosts.items()})
    monkeypatch.setattr(net, "time", SimpleNamespace(
        monotonic=lambda: now, time=lambda: now, sleep=sleep
    ))
    monkeypatch.setattr(net.urllib.request, "urlopen", get)
    for var in ("DESKCHECK_MAILTO", "DESKCHECK_OPENALEX_KEY", "OPENALEX_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    return calls


def test_per_host_spacing(requests):
    for host in ["export.arxiv.org", "dblp.org", "dblp.org", "export.arxiv.org", "example.org", "example.org"]:
        net.http_get(f"https://{host}/")
    assert [t for _, t in requests] == [0, 0, 1, 3, 3, 3]


def fail_requests(monkeypatch, code, headers, count):
    get = net.urllib.request.urlopen

    def fetch(req, **kwargs):
        nonlocal count
        response = get(req, **kwargs)
        if count:
            count -= 1
            raise urllib.error.HTTPError(req.full_url, code, "busy", headers, response)
        return response

    monkeypatch.setattr(net.urllib.request, "urlopen", fetch)


@pytest.mark.parametrize(("code", "value"), [(429, "20"), (503, formatdate(20, usegmt=True))])
def test_retry_after(requests, monkeypatch, code, value):
    fail_requests(monkeypatch, code, {"Retry-After": value}, 1)
    assert net.http_get("https://example.org/") == "ok"
    assert [t for _, t in requests] == [0, 20]


@pytest.mark.parametrize(("headers", "attempts", "wait"), [({"Retry-After": "45"}, 1, 45), ({}, 3, 600)])
def test_host_block(requests, monkeypatch, headers, attempts, wait):
    fail_requests(monkeypatch, 429, headers, attempts)
    for path in ("a", "b"):
        with pytest.raises(net.RateLimited, match=f"example.org.*{wait}"):
            net.http_get("https://example.org/" + path)
    assert len(requests) == attempts
    assert net.http_get("https://other.org/") == "ok"
    net.time.sleep(wait)
    assert net.http_get("https://example.org/") == "ok"


@pytest.mark.parametrize("variable", ["DESKCHECK_OPENALEX_KEY", "OPENALEX_API_KEY"])
def test_api_key(requests, monkeypatch, variable):
    monkeypatch.setenv(variable, "secret&key")
    monkeypatch.setenv("DESKCHECK_MAILTO", "me@example.org")
    for host in ("api.openalex.org", "api.crossref.org", "api.openalex.org.example.org"):
        net.http_get(f"https://{host}/works?q=a")
    queries = [parse_qs(urlsplit(url).query) for url, _ in requests]
    assert queries == [
        {"q": ["a"], "api_key": ["secret&key"], "mailto": ["me@example.org"]},
        {"q": ["a"], "mailto": ["me@example.org"]},
        {"q": ["a"]},
    ]
    fail_requests(monkeypatch, 403, {}, 1)
    with pytest.raises(ConnectionError) as error:
        net.http_get("https://api.openalex.org/works")
    assert "secret" not in str(error.value)
