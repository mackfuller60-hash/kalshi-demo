from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app.ledger.engine import (
    OrderRejected,
    PayoutRejected,
    approve_payout,
    equity,
    request_payout,
    run_eod,
    submit_order,
)
from app.models.entities import Account, AccountStatus, BookQuote, MarketMeta, Order
from app.rules.fees import taker_fee_dollars
from app.rules.halt import is_thursday_halt

FIXTURES = Path(__file__).parent / "fixtures"
ET = ZoneInfo("America/New_York")


def _load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())["market"]


def _order(**kwargs) -> Order:
    defaults = {
        "id": str(uuid4()),
        "account_id": "acct",
        "ticker": "TEST-TICKER",
        "side": "yes",
        "action": "buy",
        "limit_price": Decimal("0.40"),
        "count": 100,
    }
    defaults.update(kwargs)
    return Order(**defaults)


def test_buy_100_yes_at_040_debits_40():
    account = Account.new_eval("user-1")
    book = BookQuote(yes_bid=Decimal("0.39"), yes_ask=Decimal("0.41"))
    market = MarketMeta(ticker="TEST-TICKER", category="Sports")
    order = _order(limit_price=Decimal("0.41"), count=100)
    submit_order(
        account,
        order,
        market,
        {"ticker": "TEST-TICKER"},
        book,
        datetime(2026, 9, 1, 12, 0, tzinfo=ET),
    )
    fill = account.fills[0]
    assert fill.price * fill.count == Decimal("40")
    assert account.cash == Decimal("10000") - Decimal("40") - fill.fee
    assert account.positions["TEST-TICKER:yes"].contracts == 100


def test_mark_to_mid_updates_equity():
    account = Account.new_eval("user-1")
    account.cash = Decimal("9960")
    account.positions["TEST-TICKER:yes"] = __import__(
        "app.models.entities", fromlist=["Position"]
    ).Position(ticker="TEST-TICKER", side="yes", contracts=100, cost_basis=Decimal("40"))
    mids = {"TEST-TICKER": Decimal("0.50")}
    assert equity(account, mids) == Decimal("10010.00")


def test_eod_equity_at_or_below_9600_breaches():
    account = Account.new_eval("user-1")
    account.cash = Decimal("9600")
    run_eod(account, {}, datetime(2026, 9, 1, 23, 59, tzinfo=ET))
    assert account.status == AccountStatus.BREACHED


def test_day_pnl_minus_200_pauses():
    account = Account.new_eval("user-1")
    account.cash = Decimal("9800")
    account.day_open_equity[datetime(2026, 9, 1, tzinfo=ET).date()] = Decimal("10000")
    run_eod(account, {}, datetime(2026, 9, 1, 23, 59, tzinfo=ET))
    assert account.status == AccountStatus.EVAL_PAUSED
    assert account.paused_until is not None


def test_eval_profit_600_two_days_consistency_passes():
    account = Account.new_eval("user-1")
    day1 = datetime(2026, 9, 1, 23, 59, tzinfo=ET)
    day2 = datetime(2026, 9, 2, 23, 59, tzinfo=ET)
    account.trading_days = {day1.date(), day2.date()}

    account.day_open_equity[day1.date()] = Decimal("10000")
    account.cash = Decimal("10300")
    run_eod(account, {}, day1)

    account.day_open_equity[day2.date()] = Decimal("10300")
    account.cash = Decimal("10600")
    run_eod(account, {}, day2)

    assert account.status == AccountStatus.SIM_ACTIVE


def test_one_day_is_60_percent_of_profit_delays_pass():
    account = Account.new_eval("user-1")
    day1 = datetime(2026, 9, 1, 23, 59, tzinfo=ET)
    day2 = datetime(2026, 9, 2, 23, 59, tzinfo=ET)

    account.day_open_equity[day1.date()] = Decimal("10000")
    account.cash = Decimal("10360")
    account.trading_days.add(day1.date())
    run_eod(account, {}, day1)

    account.day_open_equity[day2.date()] = Decimal("10360")
    account.cash = Decimal("10600")
    account.trading_days.add(day2.date())
    run_eod(account, {}, day2)

    assert account.status == AccountStatus.EVAL_ACTIVE


def test_combo_ticker_rejected():
    account = Account.new_eval("user-1")
    payload = _load_fixture("combo_market.json")
    market = MarketMeta(ticker=payload["ticker"], category="Sports")
    book = BookQuote(yes_bid=Decimal("0.40"), yes_ask=Decimal("0.45"))
    with pytest.raises(OrderRejected, match="combo"):
        submit_order(
            account,
            _order(ticker=payload["ticker"]),
            market,
            payload,
            book,
            datetime(2026, 9, 1, 12, 0, tzinfo=ET),
        )


def test_sim_payout_below_buffer_rejected():
    account = Account.new_eval("user-1")
    account.status = AccountStatus.SIM_ACTIVE
    account.cash = Decimal("10050")
    with pytest.raises(PayoutRejected, match="buffer"):
        request_payout(
            account,
            Decimal("100"),
            user_kyc=True,
            now=datetime(2026, 9, 5, 12, 0, tzinfo=ET),
            mids={},
        )


def test_third_payout_freezes():
    account = Account.new_eval("user-1")
    account.status = AccountStatus.SIM_ACTIVE
    account.cash = Decimal("12000")
    now = datetime(2026, 9, 5, 12, 0, tzinfo=ET)
    for _ in range(3):
        req = request_payout(account, Decimal("100"), True, now, {})
        approve_payout(account, req.id, now)
    assert account.status == AccountStatus.FROZEN_LIVE_WAITLIST
    assert account.approved_payout_count == 3


def test_orders_rejected_during_thursday_halt():
    account = Account.new_eval("user-1")
    thursday = datetime(2026, 9, 3, 4, 0, tzinfo=ET)
    assert is_thursday_halt(thursday, trading_active=True)
    market = MarketMeta(ticker="KXNFLGAME-26SEP09NESEA-NE", category="Sports")
    book = BookQuote(yes_bid=Decimal("0.35"), yes_ask=Decimal("0.40"))
    with pytest.raises(OrderRejected, match="halt"):
        submit_order(
            account,
            _order(ticker="KXNFLGAME-26SEP09NESEA-NE"),
            market,
            _load_fixture("single_leg_market.json"),
            book,
            thursday,
        )


def test_taker_fee_at_50c_100_contracts():
    assert taker_fee_dollars(100, Decimal("0.50")) == Decimal("1.75")
