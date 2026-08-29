from decimal import Decimal

DISPLAY_BALANCE = Decimal("10000")
FLOOR = Decimal("9600")
PROFIT_TARGET = Decimal("600")
DAILY_PAUSE_THRESHOLD = Decimal("-200")
PAYOUT_BUFFER = Decimal("500")
MIN_PAYOUT = Decimal("100")
MAX_PAYOUT = Decimal("250")
MAX_APPROVED_PAYOUTS = 3
MAX_PREMIUM_PER_MARKET = Decimal("500")
MAX_OPEN_MARKETS = 8
MIN_TRADING_DAYS = 2
CONSISTENCY_RATIO = Decimal("0.50")
PAYOUT_CONSISTENCY_RATIO = Decimal("0.50")
INACTIVITY_DAYS = 7
ONE_CENT = Decimal("0.01")
DEFAULT_FEE_MULTIPLIER = Decimal("1")
TAKER_FEE_COEFF = Decimal("0.07")

ALLOWED_CATEGORIES = frozenset(
    {
        "Sports",
        "Crypto",
        "Climate and Weather",
        "Economics",
    }
)

ET = "America/New_York"
