from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal
from uuid import uuid4


class AccountStatus(str, Enum):
    EVAL_ACTIVE = "EVAL_ACTIVE"
    EVAL_PAUSED = "EVAL_PAUSED"
    PASSED = "PASSED"
    SIM_ACTIVE = "SIM_ACTIVE"
    SIM_PAUSED = "SIM_PAUSED"
    PAYOUT_PENDING = "PAYOUT_PENDING"
    FROZEN_LIVE_WAITLIST = "FROZEN_LIVE_WAITLIST"
    BREACHED = "BREACHED"


OutcomeSide = Literal["yes", "no"]
OrderAction = Literal["buy", "sell"]
OrderStatus = Literal["resting", "filled", "cancelled", "rejected"]


@dataclass
class User:
    id: str
    email: str
    is_admin: bool = False
    kyc_verified: bool = False


@dataclass
class Position:
    ticker: str
    side: OutcomeSide
    contracts: int = 0
    cost_basis: Decimal = Decimal("0")

    @property
    def avg_price(self) -> Decimal:
        if self.contracts == 0:
            return Decimal("0")
        return self.cost_basis / self.contracts


@dataclass
class Order:
    id: str
    account_id: str
    ticker: str
    side: OutcomeSide
    action: OrderAction
    limit_price: Decimal
    count: int
    status: OrderStatus = "resting"
    filled_count: int = 0
    client_order_id: str | None = None
    created_at: datetime | None = None


@dataclass
class Fill:
    id: str
    order_id: str
    account_id: str
    ticker: str
    side: OutcomeSide
    action: OrderAction
    price: Decimal
    count: int
    fee: Decimal
    filled_at: datetime


@dataclass
class PayoutRequest:
    id: str
    account_id: str
    amount: Decimal
    status: Literal["pending", "approved", "denied"] = "pending"
    requested_at: datetime | None = None
    approved_at: datetime | None = None


@dataclass
class EquitySnapshot:
    id: str
    account_id: str
    as_of: datetime
    cash: Decimal
    equity: Decimal
    day_pnl: Decimal


@dataclass
class Account:
    id: str
    user_id: str
    status: AccountStatus = AccountStatus.EVAL_ACTIVE
    cash: Decimal = Decimal("10000")
    positions: dict[str, Position] = field(default_factory=dict)
    orders: list[Order] = field(default_factory=list)
    fills: list[Fill] = field(default_factory=list)
    payout_requests: list[PayoutRequest] = field(default_factory=list)
    approved_payout_count: int = 0
    trading_days: set[date] = field(default_factory=set)
    day_profit: dict[date, Decimal] = field(default_factory=dict)
    paused_until: datetime | None = None
    last_fill_at: datetime | None = None
    last_eod_date: date | None = None
    last_eod_equity: Decimal | None = None
    day_open_equity: dict[date, Decimal] = field(default_factory=dict)
    cycle_profit: Decimal = Decimal("0")
    cycle_day_profit: dict[date, Decimal] = field(default_factory=dict)

    @staticmethod
    def new_eval(user_id: str) -> Account:
        return Account(id=str(uuid4()), user_id=user_id)


@dataclass
class BookQuote:
    yes_bid: Decimal
    yes_ask: Decimal

    @property
    def mid(self) -> Decimal:
        return (self.yes_bid + self.yes_ask) / 2

    @property
    def no_bid(self) -> Decimal:
        return Decimal("1") - self.yes_ask

    @property
    def no_ask(self) -> Decimal:
        return Decimal("1") - self.yes_bid

    @property
    def no_mid(self) -> Decimal:
        return Decimal("1") - self.mid


@dataclass
class MarketMeta:
    ticker: str
    category: str
    fee_multiplier: Decimal = Decimal("1")
    raw: dict | None = None
