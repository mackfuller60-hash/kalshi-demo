#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
API_ROOT = REPO_ROOT / "services" / "api"
sys.path.insert(0, str(API_ROOT))

from app.config import load_env_file, load_settings  # noqa: E402
from app.market.gateway import MarketGateway  # noqa: E402


def main() -> int:
    load_env_file(REPO_ROOT / ".env")
    settings = load_settings()
    gateway = MarketGateway(settings)
    try:
        status = gateway.get_exchange_status()
        trading_active = status.get("trading_active")
        print(f"trading_active={trading_active}")
        if settings.fixture_mode:
            print("mode=fixture")

        markets = gateway.list_tradable_markets(limit=5)
        for market in markets[:5]:
            mid = market.mid
            mid_str = str(mid) if mid is not None else "n/a"
            print(f"{market.ticker}\t{market.category}\tmid={mid_str}\t{market.title[:60]}")
        return 0
    finally:
        gateway.close()


if __name__ == "__main__":
    raise SystemExit(main())
