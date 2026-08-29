# Phase A approval — Funded Events
**Date:** 2026-08-29  
**Status:** APPROVED with the decisions below. Start Phase B.

The research doc is accepted. Cursor may implement ledger + rules. Do not reopen stack debates in Phase B.

---

## Verdict

- Demo-only, combo reject, Decimal fees, FastAPI+HTMX, REST poll: **yes**
- Official SDK as a *later* dependency: **optional**, not required for B/C
- NFL Week 1 = Wed 9 Sep 2026: **confirmed**
- 42/50 open demo markets being combos: treat as a hard filter, not a nice-to-have

Do **not** copy PropMarket “live funded on Kalshi/Polymarket” language.

---

## Open questions — decided

| # | Question | Decision |
|---|---|---|
| 1 | Python 3.12 vs 3.13 | **Stay on 3.12.** Phase B needs no Kalshi SDK. Phase C uses owned `httpx` + the signing helper already in RESEARCH.md. Public market GETs need no auth. Add `kalshi-python-sync` only if we later bump the image to 3.13. Do not block beta on 3.13. |
| 2 | Demo API keys | **Not needed for Phase B.** Human creates demo PEM before Phase C live polling. Until then, fixtures only. Path `./secrets/kalshi-demo.pem`, gitignored. |
| 3 | Financials / Commodities | **Strict four buckets:** Sports, Crypto, Climate and Weather, Economics. No Financials, Commodities, Elections, Entertainment. |
| 4 | Sports scope | **All `Sports` series** on the board. Feature NFL first in UI sort, do not hide MLB/CFB. Add env `FEATURE_NFL_ONLY=false`. |
| 5 | Fill haircut sides | **Symmetric.** Buy YES fill = `max(mid, best_yes_ask - 0.01)` capped at limit. Sell YES fill = `min(mid, best_yes_bid + 0.01)` floored at limit. Same idea on NO. Intent: taker-unfavorable, not a gift. |
| 6 | Fractional contracts | **Integers only** in beta. Reject `count` that is not a positive int. |
| 7 | Fee multiplier | **Default M=1.** If series payload is already in the fixture/cache and `fee_multiplier` is present, use it. Do not extra-call series just for fees in beta. |
| 8 | WS vs poll | **REST poll 2–5s is acceptable for 8 Sep.** No WebSocket requirement. |

---

## Corrections to the research (implement these, not the ambiguous bits)

1. **Python:** lock `requires-python = ">=3.12,<3.14"` and do not install `kalshi-python-sync` in Phase B.
2. **Fill rule:** research step 3 “max(mid, ask-0.01) for buys” is approved **only with the sell-side mirror above**. Document both in `docs/RULES.md`.
3. **Fee test:** `test_taker_fee_at_50c_100_contracts` expects `Decimal("1.75")`.
4. **Combo fixture ticker** from research is the canonical reject case:  
   `KXMVECROSSCATEGORY-SHARD1-S20267A6AF7F0646-F83FBED7355`
5. **Thursday halt:** reject on ET clock **or** `trading_active == false`. Either is enough to block.

---

## Phase B go order (Cursor)

```
Phase A is approved via PHASE_A_APPROVAL.md.

Implement Phase B only:
- Python 3.12
- No kalshi-python-sync
- No frontend
- Ledger + rules + the exact pytest names in CURSOR_EXECUTION_PLAN.md
- Add docs/RULES.md and .env.example if missing
- Record combo + single-leg fixtures from Phase A research
- Integer contracts, M=1 fees, four-category allowlist encoded as constants

Stop when all named tests pass.
```

Do not start Phase C until those tests pass and the human has a demo PEM.
