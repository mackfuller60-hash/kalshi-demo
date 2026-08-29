# Funded Events

## Product
MFFU-style program: Evaluation → Sim funded → Live (later).
Venue: Kalshi event-contract prices. Fills: paper matcher.

## Plan: Core (only plan)
### Evaluation
- Display balance $10,000
- Profit target $600
- Max loss floor $9,600 (static, EOD 23:59 America/New_York)
- Daily pause −$200 until next 18:00 ET
- Consistency: no single calendar day > 50% of total eval profit (delays pass)
- Min trading days: 2
- No time limit
- Max premium per market $500
- Max open markets 8
- Limit orders only
- Combos / parlays / multivariate: reject
- Allow categories: sports, crypto, weather, economics/finance (scheduled prints)
- Eval price $79; beta flag can set $0
- Reset $79; $0 activation

### Sim funded
- Same risk grid
- Split 80 trader / 20 firm
- Buffer $500 above floor before first payout request
- Min payout $100, max $250 per request
- Max 3 approved payouts then status FROZEN_LIVE_WAITLIST
- Payout-cycle consistency 50%
- Inactivity 7 calendar days → BREACHED
- 1 sim-funded account per user
- Payouts manual approve only

### Live
Not implemented. No UI path except a waitlist flag.

## Engineering
- Kalshi host default: https://external-api.demo.kalshi.co/trade-api/v2
- Paper fill: worse of mid vs 1¢ inside displayed bid/ask
- If order crosses, apply taker fee: ceil(0.07 * C * P * (1-P) * 100) / 100 dollars
- Thursday 03:00–05:00 ET: reject new orders
- Equity = cash + mark-to-mid of open contracts
- One contract = $1 settlement; premium is price * count
- Tests required for ledger and rules before UI polish

## Language
Allowed: event contract, evaluation, simulated, sim-funded, defined risk.
Forbidden: bet, wager, sportsbook, lock it in, we fund you on Kalshi live.
