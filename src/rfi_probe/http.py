"""Безпечні HTTP-запити: лише https, лише дозволені хости, ручні редіректи.

Токен додається тільки до запитів на дозволені хости і ніколи не потрапляє в логи.
"""

from __future__ import annotations

import time
from urllib.parse import urljoin, urlparse

import requests

from .config import ALLOWED_HOSTS, HTTP_TIMEOUT, REQUEST_PAUSE_S


class UnsafeURL(RuntimeError):
    pass


def check_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        # У повідомленні тільки хост, без query (там можуть бути параметри).
        raise UnsafeURL(f"Заборонений URL: схема={parsed.scheme!r} хост={parsed.hostname!r}")


def new_session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = "rfi-probe/0.1 (research)"
    return s


def safe_get(
    session: requests.Session,
    url: str,
    *,
    token: str | None = None,
    params: dict | None = None,
    stream: bool = False,
    max_redirects: int = 5,
) -> requests.Response:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    for _ in range(max_redirects + 1):
        check_url(url)
        resp = session.get(
            url,
            headers=headers,
            params=params,
            stream=stream,
            timeout=HTTP_TIMEOUT,
            allow_redirects=False,
        )
        if resp.is_redirect:
            location = resp.headers.get("Location", "")
            resp.close()
            url = urljoin(url, location)
            params = None
            continue
        resp.raise_for_status()
        time.sleep(REQUEST_PAUSE_S)
        return resp
    raise UnsafeURL("Забагато редіректів")
