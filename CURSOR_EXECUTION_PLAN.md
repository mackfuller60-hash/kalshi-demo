# Funded Events — Cursor execution plan

Drop this file in the repo root as `CURSOR_EXECUTION_PLAN.md`.
Copy `AGENTS.md` section into `AGENTS.md` and `.cursor/rules/funded-events.mdc`.

Product: My Funded Futures structure on Kalshi **event-contract prices**.
Stages: **Evaluation (sim) → Sim funded (sim, cash from ops) → Live Kalshi (out of scope).**
Public beta target: **Monday 8 September 2026**. Fallback **12 September 2026**.

Cursor’s job is research + software for Stage 1–2 only.

---

## 0. Start here (first 15 minutes)

```bash
mkdir funded-events && cd funded-events
git init
```

Create these files before generating app code:

1. `AGENTS.md` — paste section 2
2. `CURSOR_EXECUTION_PLAN.md` — this file
3. `.env.example`
4. `docs/RULES.md` — paste section 5

Then in Cursor Agent:

```
Read AGENTS.md and CURSOR_EXECUTION_PLAN.md.
Do Phase A research only. Write findings to docs/RESEARCH.md.
Do not write application code until I approve Phase A.
```

---

## 1. Mission and non-negotiables

**Build:** a web app where a user buys (or is gifted) an evaluation, paper-trades live Kalshi prices, auto-promotes to sim-funded on pass, and requests capped payouts that an admin approves by hand.

**Do not build:** live Kalshi order routing, Rapid daily auto-payouts, $50k/$100k sizes, combos, affiliate system, AI autobuy, “bet on sports” marketing.

**Never:**

- Default to `https://external-api.kalshi.com` (live). Default **demo**.
- Commit Kalshi PEM / API key / Stripe live key.
- Use market orders.
- Call sim books “live funded Kalshi accounts”.
- Lead copy with bet, wager, sportsbook, guaranteed payout.

**Copy footer (every public page):**

> Evaluation and sim-funded accounts are simulated. Prices come from Kalshi event contracts. Payouts, if any, are paid from company operating funds and are capped. Live Kalshi trading is by invitation only and is not offered in this beta.

---

## 2. AGENTS.md (paste verbatim)

```md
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
```

---

## 3. Stack (do not bikeshed)

| Piece | Choice |
|---|---|
| Language | Python 3.12 |
| API | FastAPI |
| DB | Postgres 16 + SQLAlchemy 2 + Alembic |
| Cache / jobs | Redis optional; APScheduler or a cron worker for EOD |
| Web | Next.js 15 (App Router) **or** FastAPI + HTMX if faster. Pick one in Phase A and stick. |
| Auth | Email magic link or Clerk/Auth.js. Email+password fine for beta. |
| Payments | Stripe Checkout stub; unpaid beta flag `BETA_FREE_EVAL=true` |
| Kalshi | Official demo REST + websocket. Prefer `kalshi-python-sync` or raw httpx. Confirm current package in Phase A. |
| Tests | pytest |
| Lint | ruff |
| Run | docker compose: api, web, postgres |

---

## 4. Repo layout

```
funded-events/
  AGENTS.md
  CURSOR_EXECUTION_PLAN.md
  README.md
  docker-compose.yml
  .env.example
  apps/web/
  services/api/
    app/main.py
    app/config.py
    app/models/
    app/ledger/
    app/rules/
    app/market/
    app/matching/
    app/api/
    tests/
  docs/
    RESEARCH.md
    RULES.md
    API.md
  scripts/
```

`.env.example`:

```
KALSHI_HOST=https://external-api.demo.kalshi.co/trade-api/v2
KALSHI_API_KEY_ID=
KALSHI_PRIVATE_KEY_PATH=./secrets/kalshi-demo.pem
DATABASE_URL=postgresql+psycopg://funded:funded@localhost:5432/funded
BETA_FREE_EVAL=true
TZ=America/New_York
```

---

## 5. docs/RULES.md — state machine

Account statuses:

`EVAL_ACTIVE → EVAL_PAUSED → EVAL_ACTIVE`
`EVAL_ACTIVE → PASSED → SIM_ACTIVE`
`EVAL_ACTIVE → BREACHED`
`SIM_ACTIVE → SIM_PAUSED → SIM_ACTIVE`
`SIM_ACTIVE → PAYOUT_PENDING → SIM_ACTIVE`
`SIM_ACTIVE → FROZEN_LIVE_WAITLIST`
`SIM_ACTIVE → BREACHED`

Trading day: any ET calendar day with ≥1 fill.

EOD job 23:59 ET:

- Snapshot equity
- If equity ≤ floor → BREACHED
- Clear or set daily pause based on day PnL
- Recompute consistency

Promotion when **all** true:

- status EVAL_ACTIVE
- realized+mtm profit ≥ 600
- trading_days ≥ 2
- no day_profit > 0.50 * total_eval_profit
- not paused

Payout request when **all** true:

- SIM_ACTIVE
- equity ≥ floor + 500
- amount in [100, 250]
- approved_payouts < 3
- cycle consistency ok
- KYC flag true (beta: admin can waive)

---

## 6. Phases

### Phase A — Research (Cursor first session)

**Goal:** `docs/RESEARCH.md` with citations/links and decisions.

Research checklist (do in this order):

1. Kalshi demo API
   - Auth (RSA-PSS headers)
   - List markets, orderbook, ticker websocket
   - Demo base URLs vs live
   - Market ticker patterns for sports / crypto / combos
   - How to detect combo/multivariate tickers so we can reject
   - Thursday maintenance
   - Position-limit docs (for later live notes only)
2. Python client options
   - `kalshi-python-sync` vs `kalshi-sdk` vs `pykalshi` vs raw
   - Pick one. Note last publish date.
3. Paper matching design
   - Cross vs rest
   - Partial fills
   - Fee formula unit test cases at P=0.10, 0.50, 0.90
4. Existing prediction-market props (PropMarket et al.) — what not to copy (live Polymarket funding claims)
5. Confirm NFL 2026 Week 1 = Wed 9 Sep 2026

**Stop.** Wait for human approve of `docs/RESEARCH.md`.

Cursor prompt:

```
Complete Phase A in CURSOR_EXECUTION_PLAN.md.
Write docs/RESEARCH.md with:
- chosen Kalshi client
- demo auth snippet
- combo-detection heuristic
- fee test vectors
- open questions
No application package yet.
```

### Phase B — Ledger + rules (no UI)

Implement and test only:

- User, Account, Position, Order, Fill, PayoutRequest, EquitySnapshot
- Post limit order → paper fill or rest
- Mark positions
- EOD + pause + breach + pass + payout eligibility

Acceptance tests (must exist and pass):

```
test_buy_100_yes_at_040_debits_40
test_mark_to_mid_updates_equity
test_eod_equity_at_or_below_9600_breaches
test_day_pnl_minus_200_pauses
test_eval_profit_600_two_days_consistency_passes
test_one_day_is_60_percent_of_profit_delays_pass
test_combo_ticker_rejected
test_sim_payout_below_buffer_rejected
test_third_payout_freezes
test_orders_rejected_during_thursday_halt
test_taker_fee_at_50c_100_contracts
```

Cursor prompt:

```
Implement Phase B only per CURSOR_EXECUTION_PLAN.md.
Do not start the Next.js app.
All listed pytest names must exist and pass.
```

### Phase C — Market gateway

- Demo auth from env
- `list_tradable_markets()` with category allowlist + combo reject
- Websocket or poll mids into Redis/memory
- Recorded fixtures in `services/api/tests/fixtures/` so CI does not need Kalshi

Cursor prompt:

```
Implement Phase C. Use demo host only.
If credentials missing, gateway runs in fixture mode.
Add a script scripts/ping_demo.py that prints 5 open markets or exits 0 in fixture mode.
```

### Phase D — Trader UI

Minimum screens:

1. Login
2. Start eval (free if BETA_FREE_EVAL)
3. Board — allowlisted markets, mid, spread
4. Ticket — Yes/No, limit, size, estimated premium
5. Positions / orders / equity meters (target, floor, daily pause)
6. Journal
7. Payout request form (sim only)

Must show the disclosure footer.

### Phase E — Admin

- User list + status + equity
- Force pause / breach
- Payout queue Approve / Deny
- CSV export of accounts (for Grok Bot Risk persona)
- Feature flags: free eval, halt, disable sports category if needed

### Phase F — Beta harden

- Idempotent order submit (`client_order_id`)
- No double payout approve
- Basic rate limit
- README: how to run demo
- Seed script: one admin, one eval user

### Phase G — Explicitly later (do not start)

- Stripe live
- Live Kalshi execution
- Subaccounts / ECP
- Rapid plan
- Mobile app
- Affiliates

---

## 7. Research notes Cursor must not “fix”

These are business decisions, not bugs:

- Evaluation exists. Do not skip to instant sim-funded.
- $10,000 is a **display** balance, not live Kalshi buying power.
- 80/20 split is optics. Caps are the P&L control.
- Target eval pass rate 15–20%. If paper testing shows >25% pass with random longshots, tighten min price or per-market cap — ask the human, do not silently change RULES.md.
- Sports copy stays “event contracts”.

Historical funnel to remember (MFFU public):

- ~20% eval → sim funded
- ~39% of sim-funded get ≥1 payout
- ~8% of buyers ever paid
- ~4% of sim-funded reach live

Income is eval + reset fees minus capped sim payouts.

---

## 8. Definition of done (8 Sep beta)

Done when all true:

- [ ] Demo-only Kalshi connection
- [ ] Phase B tests pass in CI or locally
- [ ] User can complete an eval path on paper
- [ ] Pass promotes to sim-funded automatically
- [ ] Payout request appears in admin and does nothing until Approve
- [ ] Footer disclosure on all pages
- [ ] No live keys in repo (`git grep kalshi.com` should not show live host as default)
- [ ] README can bring a stranger up in 20 minutes

Not done: pretty design, mobile, payments, live trading.

---

## 9. Daily Cursor loop

Each session:

```
1. Read AGENTS.md.
2. Say which phase you are in.
3. List files you will touch.
4. Implement.
5. Run tests.
6. Stop at phase boundary.
```

If blocked on Kalshi API, write fixtures and continue. Do not invent live trading.

---

## 10. Human / Grok split

| Work | Who |
|---|---|
| This plan, rules, copy, payout Approve | Human + Grok Expert |
| Code, tests, UI | Cursor |
| Daily briefs, support drafts, forbidden-word scan | Grok Bot (no keys) |
| Kalshi demo account + PEM on disk | Human only |

Grok Bot must never receive `.env` or the PEM.

---

## 11. First Cursor message (copy-paste)

```
You are implementing Funded Events.

Read AGENTS.md and CURSOR_EXECUTION_PLAN.md end to end.

Work Phase A only:
- Research Kalshi demo API, python clients, combo ticker detection, fee formula.
- Write docs/RESEARCH.md with decisions and open questions.
- Do not scaffold the full app yet.

When Phase A is done, stop and wait.
```

After you approve RESEARCH.md:

```
Phase B only. Ledger + rules + the exact pytest names in CURSOR_EXECUTION_PLAN.md.
No frontend.
```
