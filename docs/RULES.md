# Funded Events — rules state machine

## Account statuses

`EVAL_ACTIVE → EVAL_PAUSED → EVAL_ACTIVE`  
`EVAL_ACTIVE → PASSED → SIM_ACTIVE`  
`EVAL_ACTIVE → BREACHED`  
`SIM_ACTIVE → SIM_PAUSED → SIM_ACTIVE`  
`SIM_ACTIVE → PAYOUT_PENDING → SIM_ACTIVE`  
`SIM_ACTIVE → FROZEN_LIVE_WAITLIST`  
`SIM_ACTIVE → BREACHED`

Trading day: any America/New_York calendar day with ≥1 fill.

## EOD job (23:59 ET)

- Snapshot equity
- If equity ≤ floor ($9,600) → `BREACHED`
- Clear or set daily pause based on day PnL
- Recompute consistency
- Check eval promotion (eval accounts only)

## Daily pause

- Trigger: day PnL ≤ −$200
- Effect: no new orders until next 18:00 ET
- Cleared at EOD if day PnL recovers above threshold (or on next EOD per engine)

## Promotion (eval → sim funded)

All must be true:

- status `EVAL_ACTIVE`
- realized + MTM profit ≥ $600 (vs $10,000 display baseline)
- trading_days ≥ 2
- no `day_profit > 0.50 × total_eval_profit`
- not paused

## Payout request (sim funded)

All must be true:

- status `SIM_ACTIVE`
- equity ≥ floor + $500 ($10,100)
- amount in [$100, $250]
- approved_payouts < 3
- payout-cycle consistency ok (no single cycle > 50% of cycle profit)
- KYC flag true (beta: admin can waive)

After 3 approved payouts → `FROZEN_LIVE_WAITLIST`.

## Paper fill (symmetric haircut)

When a limit order crosses the displayed book:

- **Buy YES:** fill price = `min(limit, max(mid, best_yes_ask − $0.01))`
- **Sell YES:** fill price = `max(limit, min(mid, best_yes_bid + $0.01))`
- **Buy NO:** fill price = `min(limit, max(no_mid, best_no_ask − $0.01))` where `no_mid = 1 − yes_mid`
- **Sell NO:** fill price = `max(limit, min(no_mid, best_no_bid + $0.01))`

Taker fee on cross: `ceil_to_cent(M × 0.07 × C × P × (1 − P))` with `M` from cached series or `1`.

## Trading halts

Reject new orders when **either**:

- America/New_York clock is Thursday 03:00–05:00, or
- exchange `trading_active == false`

## Market eligibility

- **Allow categories:** Sports, Crypto, Climate and Weather, Economics (four buckets only)
- **Reject:** all multivariate/combo markets (`mve_*` fields, `KXMVE*` tickers)
- **Contracts:** positive integers only
- **Orders:** limit only; max $500 premium per market; max 8 open markets
