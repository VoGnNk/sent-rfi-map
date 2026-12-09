"""Токен Copernicus Data Space (password grant, client_id=cdse-public).

Токен живе ~10 хв, оновлюється refresh-токеном (до ~60 хв). Нічого не пишеться на диск.
"""

from __future__ import annotations

import time

import requests

from .config import HTTP_TIMEOUT, TOKEN_URL
from .http import check_url


class TokenProvider:
    def __init__(self, username: str, password: str, session: requests.Session) -> None:
        self._username = username
        self._password = password
        self._session = session
        self._access: str | None = None
        self._refresh: str | None = None
        self._expires_at = 0.0

    def __repr__(self) -> str:  # щоб секрети не потрапили в логи/трейсбеки
        return "TokenProvider(<redacted>)"

    def _request(self, data: dict[str, str]) -> None:
        check_url(TOKEN_URL)
        resp = self._session.post(TOKEN_URL, data=data, timeout=HTTP_TIMEOUT, allow_redirects=False)
        if resp.status_code != 200:
            # Друкуємо лише коротке службове пояснення сервера (error/error_description),
            # решту тіла відповіді не показуємо.
            detail = ""
            try:
                body = resp.json()
                err = str(body.get("error", ""))[:60]
                desc = str(body.get("error_description", ""))[:160]
                detail = f" [{err}: {desc}]"
            except ValueError:
                pass
            raise RuntimeError(f"Не вдалося отримати токен (HTTP {resp.status_code}){detail}.")
        payload = resp.json()
        self._access = payload["access_token"]
        self._refresh = payload.get("refresh_token")
        self._expires_at = time.monotonic() + int(payload.get("expires_in", 600))

    def token(self) -> str:
        if self._access and time.monotonic() < self._expires_at - 60:
            return self._access
        if self._refresh:
            try:
                self._request(
                    {"grant_type": "refresh_token", "refresh_token": self._refresh, "client_id": "cdse-public"}
                )
                return self._access  # type: ignore[return-value]
            except RuntimeError:
                pass
        self._request(
            {
                "grant_type": "password",
                "username": self._username,
                "password": self._password,
                "client_id": "cdse-public",
            }
        )
        return self._access  # type: ignore[return-value]
