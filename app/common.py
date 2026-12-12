"""Shared runtime: HTTP, caching, source status, auth, text normalisation."""
from __future__ import annotations

import hmac
import logging
import os
import re
import threading
import time
import unicodedata
from typing import Any, Callable

import httpx
from fastapi import Header, HTTPException

# httpx logs full request URLs at INFO; several public APIs carry keys in the URL.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

VENDOR = "ClearLabel Labs / InventorINTP"
DISCLAIMER = (
    "This API provides automated screening / reference lookup only and does NOT constitute legal, "
    "regulatory, medical, or compliance advice. Absence of a match ('not found' / 'pass') does not "
    "guarantee legal compliance or absence of restrictions. Users are solely responsible for independent "
    "verification against official sources and qualified legal counsel."
)
USER_AGENT = "ClearLabelLabs-screening/1.0"


class SourceError(Exception):
    """A public source could not be read. The message never contains URLs or keys."""


def make_client(transport: httpx.BaseTransport | None = None, timeout: float = 30.0) -> httpx.Client:
    return httpx.Client(transport=transport, timeout=timeout, follow_redirects=True,
                        headers={"User-Agent": USER_AGENT})


def fetch(client: httpx.Client, method: str, url: str, *, ok404: bool = False, **kw) -> httpx.Response | None:
    for attempt in range(3):
        try:
            r = client.request(method, url, **kw)
        except httpx.HTTPError as exc:
            if attempt == 2:
                raise SourceError(f"network error: {type(exc).__name__}") from None
        else:
            if ok404 and r.status_code == 404:
                return None
            if r.status_code < 400:
                return r
            if r.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise SourceError(f"HTTP {r.status_code}")
        time.sleep(float(os.getenv("RETRY_SLEEP", "1")) * (attempt + 1))
    raise SourceError("request failed")


def json_of(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        raise SourceError("response was not JSON") from None


class TTLCache:
    def __init__(self, ttl: float = 86400.0):
        self.ttl, self._data, self._lock = ttl, {}, threading.Lock()

    def get(self, key: str, build: Callable[[], Any]) -> Any:
        with self._lock:
            hit = self._data.get(key)
            if hit and time.monotonic() - hit[0] < self.ttl:
                return hit[1]
        value = build()  # failures propagate and are never cached
        with self._lock:
            self._data[key] = (time.monotonic(), value)
        return value


def source(name: str, jurisdiction: str, status: str, detail: str = "", url: str = "") -> dict:
    """status: checked | not_configured | error"""
    return {"source": name, "jurisdiction": jurisdiction, "status": status, "detail": detail, "reference": url}


def verdict(findings: list[dict], sources: list[dict]) -> str:
    """flagged > review > incomplete > no_match. Never returns a 'compliant' state."""
    severities = {f.get("severity") for f in findings}
    if severities & {"prohibited", "high"}:
        return "flagged"
    if findings:
        return "review"
    if not sources or any(s["status"] != "checked" for s in sources):
        return "incomplete"
    return "no_match"


def envelope(findings: list[dict], sources: list[dict], **extra) -> dict:
    return {"verdict": verdict(findings, sources), "findings": findings, "sources": sources,
            **extra, "disclaimer": DISCLAIMER, "provider": VENDOR}


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold()
    text = re.sub(r"[^\w]+", " ", text, flags=re.UNICODE).replace("_", " ")
    return " ".join(text.split())


def require_auth(x_api_key: str | None = Header(default=None),
                 x_rapidapi_proxy_secret: str | None = Header(default=None)) -> None:
    """Open when neither API_KEY nor RAPIDAPI_PROXY_SECRET is set (local development)."""
    accepted = [(os.getenv("API_KEY"), x_api_key),
                (os.getenv("RAPIDAPI_PROXY_SECRET"), x_rapidapi_proxy_secret)]
    if not any(expected for expected, _ in accepted):
        return
    for expected, given in accepted:
        if expected and given and hmac.compare_digest(expected.encode(), given.encode()):
            return
    raise HTTPException(status_code=401, detail="missing or invalid API key")
