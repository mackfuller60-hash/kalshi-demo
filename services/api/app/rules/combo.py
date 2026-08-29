from __future__ import annotations


def is_combo_market(market: dict) -> bool:
    if market.get("mve_collection_ticker"):
        return True
    legs = market.get("mve_selected_legs") or []
    if len(legs) >= 2:
        return True
    ticker = market.get("ticker", "")
    event_ticker = market.get("event_ticker", "")
    if ticker.startswith("KXMVE") or event_ticker.startswith("KXMVE"):
        return True
    custom = market.get("custom_strike") or {}
    if custom.get("Multivariate Event Ticker") or custom.get("Associated Markets"):
        return True
    return False
