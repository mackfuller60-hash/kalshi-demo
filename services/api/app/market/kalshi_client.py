from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

import httpx

from app.config import Settings
from app.market.kalshi_auth import auth_headers, load_private_key


class KalshiClient:
    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self.settings = settings
        self._client = client or httpx.Client(timeout=30.0)
        self._private_key = None
        if settings.live_enabled:
            assert settings.kalshi_private_key_path is not None
            assert settings.kalshi_api_key_id is not None
            self._private_key = load_private_key(str(settings.kalshi_private_key_path))

    def close(self) -> None:
        self._client.close()

    def _url(self, path: str, params: dict[str, Any] | None = None) -> str:
        base = self.settings.kalshi_host.rstrip("/")
        if not path.startswith("/"):
            path = f"/{path}"
        url = f"{base}{path}"
        if params:
            return f"{url}?{urlencode(params)}"
        return url

    def get_public(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = self._url(path, params)
        response = self._client.get(url)
        response.raise_for_status()
        return response.json()

    def get_signed(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.settings.live_enabled or self._private_key is None:
            raise RuntimeError("signed requests require Kalshi credentials")
        url = self._url(path, params)
        headers = auth_headers(self.settings.kalshi_api_key_id, self._private_key, "GET", url)
        response = self._client.get(url, headers=headers)
        response.raise_for_status()
        return response.json()

    def get_exchange_status(self) -> dict[str, Any]:
        return self.get_public("/exchange/status")

    def get_markets(self, *, status: str = "open", limit: int = 200, cursor: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {"status": status, "limit": limit}
        if cursor:
            params["cursor"] = cursor
        return self.get_public("/markets", params)

    def get_market(self, ticker: str) -> dict[str, Any]:
        return self.get_public(f"/markets/{ticker}")

    def get_orderbook(self, ticker: str) -> dict[str, Any]:
        return self.get_public(f"/markets/{ticker}/orderbook")

    def get_event(self, event_ticker: str) -> dict[str, Any]:
        return self.get_public(f"/events/{event_ticker}")
