from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import load_settings
from app.market.gateway import MarketGateway

gateway: MarketGateway | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global gateway
    settings = load_settings()
    gateway = MarketGateway(settings)
    gateway.start_polling()
    yield
    if gateway is not None:
        gateway.close()
        gateway = None


app = FastAPI(title="Funded Events API", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/exchange/status")
def exchange_status() -> dict:
    assert gateway is not None
    return gateway.get_exchange_status()


@app.get("/markets/tradable")
def tradable_markets(limit: int = 50) -> list[dict]:
    assert gateway is not None
    markets = gateway.list_tradable_markets(limit=limit)
    return [
        {
            "ticker": m.ticker,
            "title": m.title,
            "category": m.category,
            "mid": str(m.mid) if m.mid is not None else None,
            "yes_bid": str(m.yes_bid) if m.yes_bid is not None else None,
            "yes_ask": str(m.yes_ask) if m.yes_ask is not None else None,
        }
        for m in markets
    ]


@app.get("/markets/{ticker}/mid")
def market_mid(ticker: str) -> dict[str, str | None]:
    assert gateway is not None
    mid = gateway.mids.get(ticker) or gateway.refresh_mid(ticker)
    return {"ticker": ticker, "mid": str(mid) if mid is not None else None}
