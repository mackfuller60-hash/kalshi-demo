from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx

from app.config import Settings
from app.constants import ALLOWED_CATEGORIES
from app.market.kalshi_client import KalshiClient
from app.rules.categories import is_allowed_category
from app.rules.combo import is_combo_market

logger = logging.getLogger(__name__)

FIXTURES_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
POLL_INTERVAL_SECONDS = 3


@dataclass
class TradableMarket:
    ticker: str
    title: str
    event_ticker: str
    category: str
    yes_bid: Decimal | None
    yes_ask: Decimal | None
    mid: Decimal | None
    fee_multiplier: Decimal = Decimal("1")
    raw: dict[str, Any] | None = None


def _decimal_or_none(value: str | None) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(value)


def mid_from_market(market: dict[str, Any]) -> Decimal | None:
    bid = _decimal_or_none(market.get("yes_bid_dollars"))
    ask = _decimal_or_none(market.get("yes_ask_dollars"))
    if bid is not None and ask is not None and bid > 0 and ask > 0:
        return (bid + ask) / 2
    last = _decimal_or_none(market.get("last_price_dollars"))
    return last


def mid_from_orderbook(orderbook: dict[str, Any]) -> Decimal | None:
    ob = orderbook.get("orderbook_fp") or {}
    yes = ob.get("yes_dollars") or []
    no = ob.get("no_dollars") or []
    if not yes or not no:
        return None
    best_yes_bid = Decimal(yes[-1][0])
    best_no_bid = Decimal(no[-1][0])
    best_yes_ask = Decimal("1") - best_no_bid
    if best_yes_bid <= 0 or best_yes_ask <= 0:
        return None
    return (best_yes_bid + best_yes_ask) / 2


def _series_ticker_from_event(event_ticker: str) -> str:
    return event_ticker.split("-", 1)[0]


class MarketGateway:
    def __init__(self, settings: Settings, client: KalshiClient | None = None):
        self.settings = settings
        self._owns_client = client is None
        self.client = client or KalshiClient(settings)
        self._event_category_cache: dict[str, str] = {}
        self._series_fee_cache: dict[str, Decimal] = {}
        self.mids: dict[str, Decimal] = {}
        self._tradable_tickers: list[str] = []
        self._poll_thread: threading.Thread | None = None
        self._poll_stop = threading.Event()

    def close(self) -> None:
        self.stop_polling()
        if self._owns_client:
            self.client.close()

    def _load_fixture(self, name: str) -> dict[str, Any]:
        return json.loads((FIXTURES_DIR / name).read_text())

    def _fixture_markets(self) -> list[dict[str, Any]]:
        payload = self._load_fixture("open_markets.json")
        return payload.get("markets", [])

    def _resolve_category(self, market: dict[str, Any]) -> str | None:
        explicit = market.get("category")
        if explicit:
            return explicit if is_allowed_category(explicit) else None
        event_ticker = market.get("event_ticker")
        if not event_ticker:
            return None
        if event_ticker in self._event_category_cache:
            cached = self._event_category_cache[event_ticker]
            return cached if is_allowed_category(cached) else None
        if self.settings.fixture_mode:
            if event_ticker.startswith("KXNFL") or event_ticker.startswith("KXMLB"):
                category = "Sports"
            elif event_ticker.startswith("KXBTC") or event_ticker.startswith("KXETH"):
                category = "Crypto"
            elif event_ticker.startswith("KXHIGH"):
                category = "Climate and Weather"
            elif event_ticker.startswith("KXCPI") or event_ticker.startswith("KXFED"):
                category = "Economics"
            else:
                return None
        else:
            event = self.client.get_event(event_ticker).get("event", {})
            category = event.get("category")
        if category and is_allowed_category(category):
            self._event_category_cache[event_ticker] = category
            return category
        return None

    def _fee_multiplier_for_market(self, market: dict[str, Any]) -> Decimal:
        cached = market.get("fee_multiplier")
        if cached is not None:
            return Decimal(str(cached))
        series_ticker = market.get("series_ticker") or _series_ticker_from_event(
            market.get("event_ticker", "")
        )
        if series_ticker in self._series_fee_cache:
            return self._series_fee_cache[series_ticker]
        return Decimal("1")

    def is_tradable_market(self, market: dict[str, Any]) -> bool:
        if is_combo_market(market):
            return False
        category = self._resolve_category(market)
        return category is not None and category in ALLOWED_CATEGORIES

    def _to_tradable(self, market: dict[str, Any]) -> TradableMarket | None:
        if not self.is_tradable_market(market):
            return None
        category = self._resolve_category(market)
        assert category is not None
        ticker = market["ticker"]
        mid = self.mids.get(ticker) or mid_from_market(market)
        if mid is not None:
            self.mids[ticker] = mid
        return TradableMarket(
            ticker=ticker,
            title=market.get("title", ticker),
            event_ticker=market.get("event_ticker", ""),
            category=category,
            yes_bid=_decimal_or_none(market.get("yes_bid_dollars")),
            yes_ask=_decimal_or_none(market.get("yes_ask_dollars")),
            mid=mid,
            fee_multiplier=self._fee_multiplier_for_market(market),
            raw=market,
        )

    def list_tradable_markets(self, *, limit: int = 100) -> list[TradableMarket]:
        markets: list[dict[str, Any]] = []
        if self.settings.fixture_mode:
            markets = self._fixture_markets()
        else:
            cursor: str | None = None
            while len(markets) < limit:
                page = self.client.get_markets(status="open", limit=min(200, limit - len(markets)), cursor=cursor)
                markets.extend(page.get("markets", []))
                cursor = page.get("cursor")
                if not cursor or not page.get("markets"):
                    break

        tradable: list[TradableMarket] = []
        for market in markets:
            item = self._to_tradable(market)
            if item is not None:
                tradable.append(item)
            if len(tradable) >= limit:
                break
        tradable.sort(key=lambda m: (0 if m.category == "Sports" and "NFL" in m.ticker else 1, m.ticker))
        self._tradable_tickers = [m.ticker for m in tradable]
        return tradable

    def get_exchange_status(self) -> dict[str, Any]:
        if self.settings.fixture_mode:
            return self._load_fixture("exchange_status.json")
        return self.client.get_exchange_status()

    def get_market(self, ticker: str) -> dict[str, Any]:
        if self.settings.fixture_mode:
            for market in self._fixture_markets():
                if market["ticker"] == ticker:
                    return {"market": market}
            single = self._load_fixture("single_leg_market.json")
            if single["market"]["ticker"] == ticker:
                return single
            raise KeyError(ticker)
        return self.client.get_market(ticker)

    def get_orderbook(self, ticker: str) -> dict[str, Any]:
        if self.settings.fixture_mode:
            market = self.get_market(ticker)["market"]
            bid = market.get("yes_bid_dollars", "0.0000")
            ask = market.get("yes_ask_dollars", "1.0000")
            no_bid = str(Decimal("1") - Decimal(ask))
            return {
                "orderbook_fp": {
                    "yes_dollars": [[bid, "100.00"]],
                    "no_dollars": [[no_bid, "100.00"]],
                }
            }
        return self.client.get_orderbook(ticker)

    def refresh_mid(self, ticker: str) -> Decimal | None:
        if self.settings.fixture_mode:
            market = self.get_market(ticker)["market"]
            mid = mid_from_market(market)
        else:
            try:
                orderbook = self.client.get_orderbook(ticker)
                mid = mid_from_orderbook(orderbook)
                if mid is None:
                    market = self.client.get_market(ticker).get("market", {})
                    mid = mid_from_market(market)
            except httpx.HTTPError:
                logger.warning("failed to refresh mid", extra={"ticker": ticker})
                return self.mids.get(ticker)
        if mid is not None:
            self.mids[ticker] = mid
        return mid

    def poll_once(self) -> None:
        tickers = self._tradable_tickers or [m.ticker for m in self.list_tradable_markets(limit=50)]
        for ticker in tickers:
            self.refresh_mid(ticker)

    def start_polling(self) -> None:
        if self._poll_thread and self._poll_thread.is_alive():
            return
        self._poll_stop.clear()
        self._poll_thread = threading.Thread(target=self._poll_loop, name="mid-poller", daemon=True)
        self._poll_thread.start()

    def stop_polling(self) -> None:
        self._poll_stop.set()
        if self._poll_thread and self._poll_thread.is_alive():
            self._poll_thread.join(timeout=POLL_INTERVAL_SECONDS + 1)
        self._poll_thread = None

    def _poll_loop(self) -> None:
        while not self._poll_stop.is_set():
            try:
                self.poll_once()
            except Exception:
                logger.exception("mid poll cycle failed")
            self._poll_stop.wait(POLL_INTERVAL_SECONDS)
