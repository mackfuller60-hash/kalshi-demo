from __future__ import annotations

from decimal import Decimal, ROUND_CEILING


def taker_fee_dollars(
    contracts: int,
    price: Decimal,
    multiplier: Decimal = Decimal("1"),
) -> Decimal:
    raw = multiplier * Decimal("0.07") * Decimal(contracts) * price * (Decimal("1") - price)
    return (raw * 100).to_integral_value(rounding=ROUND_CEILING) / 100
