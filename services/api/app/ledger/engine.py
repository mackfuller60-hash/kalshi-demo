from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.constants import (
    CONSISTENCY_RATIO,
    DAILY_PAUSE_THRESHOLD,
    DEFAULT_FEE_MULTIPLIER,
    DISPLAY_BALANCE,
    ET,
    FLOOR,
    MAX_OPEN_MARKETS,
    MAX_PAYOUT,
    MAX_PREMIUM_PER_MARKET,
    MIN_PAYOUT,
    MIN_TRADING_DAYS,
    PAYOUT_BUFFER,
    PAYOUT_CONSISTENCY_RATIO,
    PROFIT_TARGET,
)
from app.matching.paper import crosses_book, fill_price
from app.models.entities import (
    Account,
    AccountStatus,
    BookQuote,
    EquitySnapshot,
    Fill,
    MarketMeta,
    Order,
    PayoutRequest,
    Position,
)
from app.rules.categories import is_allowed_category
from app.rules.combo import is_combo_market
from app.rules.fees import taker_fee_dollars
from app.rules.halt import is_thursday_halt

ET_ZONE = ZoneInfo(ET)
TRADABLE = {AccountStatus.EVAL_ACTIVE, AccountStatus.SIM_ACTIVE}


class OrderRejected(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


class PayoutRejected(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def _position_key(ticker: str, side: str) -> str:
    return f"{ticker}:{side}"


def mark_to_mid(account: Account, mids: dict[str, Decimal]) -> Decimal:
    total = account.cash
    for pos in account.positions.values():
        if pos.contracts == 0:
            continue
        mid = mids.get(pos.ticker, Decimal("0"))
        if pos.side == "yes":
            total += Decimal(pos.contracts) * mid
        else:
            total += Decimal(pos.contracts) * (Decimal("1") - mid)
    return total


def equity(account: Account, mids: dict[str, Decimal]) -> Decimal:
    return mark_to_mid(account, mids)


def eval_profit(account: Account, mids: dict[str, Decimal]) -> Decimal:
    return equity(account, mids) - DISPLAY_BALANCE


def _next_unpause(at: datetime) -> datetime:
    local = at.astimezone(ET_ZONE)
    target = local.replace(hour=18, minute=0, second=0, microsecond=0)
    if local >= target:
        target += timedelta(days=1)
    return target.astimezone(at.tzinfo) if at.tzinfo else target


def _is_paused(account: Account, now: datetime) -> bool:
    if account.status not in (AccountStatus.EVAL_PAUSED, AccountStatus.SIM_PAUSED):
        return False
    if account.paused_until is None:
        return True
    return now < account.paused_until


def _set_paused(account: Account, now: datetime) -> None:
    account.paused_until = _next_unpause(now)
    if account.status == AccountStatus.EVAL_ACTIVE:
        account.status = AccountStatus.EVAL_PAUSED
    elif account.status == AccountStatus.SIM_ACTIVE:
        account.status = AccountStatus.SIM_PAUSED


def _clear_pause_if_elapsed(account: Account, now: datetime) -> None:
    if account.paused_until and now >= account.paused_until:
        account.paused_until = None
        if account.status == AccountStatus.EVAL_PAUSED:
            account.status = AccountStatus.EVAL_ACTIVE
        elif account.status == AccountStatus.SIM_PAUSED:
            account.status = AccountStatus.SIM_ACTIVE


def _open_market_count(account: Account) -> int:
    return sum(1 for p in account.positions.values() if p.contracts > 0)


def _premium_for_order(price: Decimal, count: int) -> Decimal:
    return price * count


def validate_order(
    account: Account,
    order: Order,
    market: MarketMeta,
    market_payload: dict,
    now: datetime,
    trading_active: bool = True,
) -> None:
    _clear_pause_if_elapsed(account, now)
    if account.status not in TRADABLE:
        raise OrderRejected(f"account status {account.status} cannot trade")
    if _is_paused(account, now):
        raise OrderRejected("account is paused")
    if is_thursday_halt(now, trading_active):
        raise OrderRejected("trading halt active")
    if not isinstance(order.count, int) or order.count <= 0:
        raise OrderRejected("contracts must be a positive integer")
    if is_combo_market(market_payload):
        raise OrderRejected("combo markets are not tradable")
    if not is_allowed_category(market.category):
        raise OrderRejected(f"category {market.category!r} not allowed")
    premium_cap = _premium_for_order(order.limit_price, order.count)
    if premium_cap > MAX_PREMIUM_PER_MARKET:
        raise OrderRejected("premium exceeds per-market cap")
    key = _position_key(order.ticker, order.side)
    if key not in account.positions and _open_market_count(account) >= MAX_OPEN_MARKETS:
        raise OrderRejected("max open markets reached")


def _apply_fill_to_position(account: Account, fill: Fill) -> None:
    key = _position_key(fill.ticker, fill.side)
    pos = account.positions.get(key)
    if pos is None:
        pos = Position(ticker=fill.ticker, side=fill.side)
        account.positions[key] = pos

    notional = fill.price * fill.count
    if fill.action == "buy":
        account.cash -= notional + fill.fee
        pos.contracts += fill.count
        pos.cost_basis += notional
    else:
        account.cash += notional - fill.fee
        pos.contracts -= fill.count
        pos.cost_basis -= fill.price * fill.count
        if pos.contracts == 0:
            pos.cost_basis = Decimal("0")


def submit_order(
    account: Account,
    order: Order,
    market: MarketMeta,
    market_payload: dict,
    book: BookQuote,
    now: datetime,
    trading_active: bool = True,
) -> Order:
    validate_order(account, order, market, market_payload, now, trading_active)
    order.created_at = now

    if not crosses_book(order.side, order.action, order.limit_price, book):
        order.status = "resting"
        account.orders.append(order)
        return order

    price = fill_price(order.side, order.action, order.limit_price, book)
    fee = taker_fee_dollars(
        order.count,
        price,
        market.fee_multiplier if market.fee_multiplier else DEFAULT_FEE_MULTIPLIER,
    )
    fill = Fill(
        id=str(uuid4()),
        order_id=order.id,
        account_id=account.id,
        ticker=order.ticker,
        side=order.side,
        action=order.action,
        price=price,
        count=order.count,
        fee=fee,
        filled_at=now,
    )
    _apply_fill_to_position(account, fill)
    account.fills.append(fill)
    order.status = "filled"
    order.filled_count = order.count
    account.orders.append(order)
    account.last_fill_at = now
    trade_date = now.astimezone(ET_ZONE).date()
    account.trading_days.add(trade_date)
    _ensure_day_open(account, trade_date, {fill.ticker: book.mid})
    return order


def _ensure_day_open(account: Account, trade_date: date, mids: dict[str, Decimal]) -> None:
    if trade_date not in account.day_open_equity:
        account.day_open_equity[trade_date] = account.last_eod_equity or DISPLAY_BALANCE


def run_eod(
    account: Account,
    mids: dict[str, Decimal],
    as_of: datetime,
) -> EquitySnapshot:
    eq = equity(account, mids)
    trade_date = as_of.astimezone(ET_ZONE).date()
    open_eq = account.day_open_equity.get(
        trade_date, account.last_eod_equity or DISPLAY_BALANCE
    )
    day_pnl = eq - open_eq
    if day_pnl > 0:
        account.day_profit[trade_date] = account.day_profit.get(trade_date, Decimal("0")) + day_pnl
        if account.status == AccountStatus.SIM_ACTIVE:
            account.cycle_day_profit[trade_date] = (
                account.cycle_day_profit.get(trade_date, Decimal("0")) + day_pnl
            )
            account.cycle_profit += day_pnl

    snapshot = EquitySnapshot(
        id=str(uuid4()),
        account_id=account.id,
        as_of=as_of,
        cash=account.cash,
        equity=eq,
        day_pnl=day_pnl,
    )

    if eq <= FLOOR:
        account.status = AccountStatus.BREACHED
        account.last_eod_date = trade_date
        account.last_eod_equity = eq
        return snapshot

    if day_pnl <= DAILY_PAUSE_THRESHOLD and account.status in (
        AccountStatus.EVAL_ACTIVE,
        AccountStatus.SIM_ACTIVE,
    ):
        _set_paused(account, as_of)

    if account.status == AccountStatus.EVAL_ACTIVE:
        _maybe_promote(account, mids, as_of)

    account.last_eod_date = trade_date
    account.last_eod_equity = eq
    return snapshot


def _maybe_promote(account: Account, mids: dict[str, Decimal], now: datetime) -> None:
    if account.status != AccountStatus.EVAL_ACTIVE:
        return
    if _is_paused(account, now):
        return
    profit = eval_profit(account, mids)
    if profit < PROFIT_TARGET:
        return
    if len(account.trading_days) < MIN_TRADING_DAYS:
        return
    if profit > 0:
        for day, p in account.day_profit.items():
            if p > CONSISTENCY_RATIO * profit:
                return
    account.status = AccountStatus.SIM_ACTIVE


def request_payout(
    account: Account,
    amount: Decimal,
    user_kyc: bool,
    now: datetime,
    mids: dict[str, Decimal],
) -> PayoutRequest:
    if account.status != AccountStatus.SIM_ACTIVE:
        raise PayoutRejected("payouts only for sim-funded accounts")
    if not user_kyc:
        raise PayoutRejected("kyc required")
    eq = equity(account, mids)
    if eq < FLOOR + PAYOUT_BUFFER:
        raise PayoutRejected("equity below payout buffer")
    if amount < MIN_PAYOUT or amount > MAX_PAYOUT:
        raise PayoutRejected("amount outside allowed range")
    if account.approved_payout_count >= 3:
        raise PayoutRejected("max payouts reached")
    if account.cycle_profit > 0:
        for day_p in account.cycle_day_profit.values():
            if day_p > PAYOUT_CONSISTENCY_RATIO * account.cycle_profit:
                raise PayoutRejected("payout cycle consistency failed")

    req = PayoutRequest(
        id=str(uuid4()),
        account_id=account.id,
        amount=amount,
        requested_at=now,
    )
    account.payout_requests.append(req)
    account.status = AccountStatus.PAYOUT_PENDING
    return req


def approve_payout(account: Account, payout_id: str, now: datetime) -> PayoutRequest:
    req = next((p for p in account.payout_requests if p.id == payout_id), None)
    if req is None:
        raise PayoutRejected("payout not found")
    if req.status != "pending":
        raise PayoutRejected("payout already processed")
    req.status = "approved"
    req.approved_at = now
    account.approved_payout_count += 1
    account.cash -= req.amount
    account.cycle_profit = Decimal("0")
    account.cycle_day_profit.clear()
    if account.approved_payout_count >= 3:
        account.status = AccountStatus.FROZEN_LIVE_WAITLIST
    else:
        account.status = AccountStatus.SIM_ACTIVE
    return req
