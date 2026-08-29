from __future__ import annotations

from decimal import Decimal

from app.constants import ONE_CENT
from app.models.entities import BookQuote, OrderAction, OutcomeSide


def crosses_book(
    side: OutcomeSide,
    action: OrderAction,
    limit_price: Decimal,
    book: BookQuote,
) -> bool:
    if action == "buy":
        ask = book.yes_ask if side == "yes" else book.no_ask
        return limit_price >= ask
    bid = book.yes_bid if side == "yes" else book.no_bid
    return limit_price <= bid


def fill_price(
    side: OutcomeSide,
    action: OrderAction,
    limit_price: Decimal,
    book: BookQuote,
) -> Decimal:
    if action == "buy":
        if side == "yes":
            raw = max(book.mid, book.yes_ask - ONE_CENT)
            return min(limit_price, raw)
        raw = max(book.no_mid, book.no_ask - ONE_CENT)
        return min(limit_price, raw)
    if side == "yes":
        raw = min(book.mid, book.yes_bid + ONE_CENT)
        return max(limit_price, raw)
    raw = min(book.no_mid, book.no_bid + ONE_CENT)
    return max(limit_price, raw)
