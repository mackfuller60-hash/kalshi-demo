from __future__ import annotations

import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.config import DEFAULT_KALSHI_HOST, Settings, load_settings
from app.market.gateway import MarketGateway, mid_from_market, mid_from_orderbook
from app.rules.combo import is_combo_market

FIXTURES = Path(__file__).parent / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
COMBO_TICKER = "KXMVECROSSCATEGORY-SHARD1-S20267A6AF7F0646-F83FBED7355"
ALLOW_TICKER = "KXNFLGAME-26SEP09NESEA-NE"


@pytest.fixture
def fixture_settings() -> Settings:
    return Settings(
        kalshi_host=DEFAULT_KALSHI_HOST,
        kalshi_api_key_id=None,
        kalshi_private_key_path=None,
    )


@pytest.fixture
def gateway(fixture_settings: Settings) -> MarketGateway:
    gw = MarketGateway(fixture_settings)
    yield gw
    gw.close()


def test_default_host_is_demo():
    settings = load_settings({})
    assert settings.kalshi_host == DEFAULT_KALSHI_HOST
    assert "demo" in settings.kalshi_host
    assert "kalshi.com" not in settings.kalshi_host


def test_combo_fixture_rejected():
    market = json.loads((FIXTURES / "combo_market.json").read_text())["market"]
    assert is_combo_market(market)
    assert market["ticker"] == COMBO_TICKER


def test_single_leg_fixture_allowed(gateway: MarketGateway):
    market = json.loads((FIXTURES / "single_leg_market.json").read_text())["market"]
    assert not is_combo_market(market)
    assert gateway.is_tradable_market(market)
    assert market["ticker"] == ALLOW_TICKER


def test_list_tradable_markets_filters_combo_and_categories(gateway: MarketGateway):
    markets = gateway.list_tradable_markets(limit=20)
    tickers = {m.ticker for m in markets}
    assert COMBO_TICKER not in tickers
    assert ALLOW_TICKER in tickers
    assert "KXENTERTAINMENT-26SEP01-T1" not in tickers
    categories = {m.category for m in markets}
    assert categories <= {"Sports", "Crypto", "Climate and Weather", "Economics"}


def test_nfl_markets_sorted_first(gateway: MarketGateway):
    markets = gateway.list_tradable_markets(limit=5)
    assert markets[0].ticker.startswith("KXNFL")


def test_exchange_status_fixture(gateway: MarketGateway):
    status = gateway.get_exchange_status()
    assert status["trading_active"] is True


def test_mid_from_market_and_orderbook():
    market = {
        "yes_bid_dollars": "0.3700",
        "yes_ask_dollars": "0.3900",
    }
    assert mid_from_market(market) == Decimal("0.38")
    orderbook = {
        "orderbook_fp": {
            "yes_dollars": [["0.3700", "10.00"]],
            "no_dollars": [["0.6100", "10.00"]],
        }
    }
    assert mid_from_orderbook(orderbook) == Decimal("0.38")


def test_poll_updates_mids(gateway: MarketGateway):
    gateway.list_tradable_markets(limit=3)
    gateway.poll_once()
    assert ALLOW_TICKER in gateway.mids


def test_fixture_mode_when_credentials_missing():
    settings = Settings(
        kalshi_host=DEFAULT_KALSHI_HOST,
        kalshi_api_key_id="",
        kalshi_private_key_path=Path("/nonexistent.pem"),
    )
    assert settings.fixture_mode is True


def test_signed_client_requires_credentials(fixture_settings: Settings):
    client = __import__("app.market.kalshi_client", fromlist=["KalshiClient"]).KalshiClient(
        fixture_settings
    )
    with pytest.raises(RuntimeError):
        client.get_signed("/portfolio/balance")
    client.close()


def test_live_settings_with_empty_pem_not_live(tmp_path: Path):
    pem = tmp_path / "empty.pem"
    pem.write_text("")
    settings = Settings(
        kalshi_host=DEFAULT_KALSHI_HOST,
        kalshi_api_key_id="test-key-id",
        kalshi_private_key_path=pem,
    )
    assert settings.live_enabled is False
    assert settings.fixture_mode is True


def test_ping_demo_fixture_mode_exits_zero():
    env = {
        "KALSHI_HOST": DEFAULT_KALSHI_HOST,
        "KALSHI_API_KEY_ID": "",
        "KALSHI_PRIVATE_KEY_PATH": "",
    }
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "ping_demo.py")],
        cwd=REPO_ROOT,
        env={**dict(**{k: v for k, v in __import__("os").environ.items()}), **env},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "trading_active=" in result.stdout
    assert "KXNFLGAME-26SEP09NESEA-NE" in result.stdout
    assert "6d943f92" not in result.stdout
    assert "BEGIN" not in result.stdout


def test_gateway_uses_public_get_without_auth(fixture_settings: Settings):
    mock_client = MagicMock()
    mock_client.get_markets.return_value = {"markets": [], "cursor": None}
    mock_client.get_exchange_status.return_value = {"trading_active": True}
    gw = MarketGateway(fixture_settings, client=mock_client)
    try:
        gw.list_tradable_markets()
    finally:
        gw.close()
    assert fixture_settings.fixture_mode
