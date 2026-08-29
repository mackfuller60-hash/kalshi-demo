# Phase A Research — Funded Events

**Date:** 2026-08-29  
**Scope:** Kalshi demo API, Python clients, combo detection, fee formula, paper matching, competitor scan, NFL Week 1 timing.  
**Status:** Awaiting human approval before Phase B.

---

## Executive decisions (proposed)

| Decision | Choice | Rationale |
|---|---|---|
| Kalshi environment | **Demo only** (`external-api.demo.kalshi.co`) | Per AGENTS.md / execution plan; credentials isolated from live. |
| Python client | **`kalshi-python-sync`** (official) + owned signing helper | Official, OpenAPI-generated, weekly releases (v3.29.0 as of research). Keep a thin `httpx` signer for fixtures/tests. |
| Python version | **Bump to 3.13** (from plan’s 3.12) | `kalshi-python-sync` requires `>=3.13` on PyPI. Alternative: stay on 3.12 with raw `httpx` only — see open questions. |
| Web stack | **FastAPI + HTMX + Jinja2** | Faster beta delivery, one deployable API surface, matches Python-first backend; defer Next.js polish. |
| Market data transport | **REST poll for beta**; WebSocket optional in Phase C | Public orderbook/ticker via REST needs no auth; WS requires demo API keys even for `ticker` channel. Poll every 2–5s is enough for paper board. |
| Fee implementation | **`Decimal` + per-order cent ceil** | Matches Kalshi schedule; avoid float (0.07×100×0.10×0.90 can ceil wrong with floats). |
| Combo policy | **Reject if any MVE signal** (see §4) | Business rule: no parlays/combos in eval or sim-funded. |

---

## 1. Kalshi demo API

### 1.1 Base URLs (demo vs live)

| Surface | Demo (use this) | Production (do not default) |
|---|---|---|
| REST | `https://external-api.demo.kalshi.co/trade-api/v2` | `https://external-api.kalshi.com/trade-api/v2` |
| REST (legacy) | `https://demo-api.kalshi.co/trade-api/v2` | `https://api.elections.kalshi.com/trade-api/v2` |
| WebSocket | `wss://external-api-ws.demo.kalshi.co/trade-api/ws/v2` | `wss://external-api-ws.kalshi.com/trade-api/ws/v2` |

- Demo signup: https://demo.kalshi.co/ (separate credentials from live).
- Docs index: https://docs.kalshi.com/llms.txt
- Environments: https://docs.kalshi.com/getting_started/api_environments.md
- Demo guide: https://docs.kalshi.com/getting_started/demo_env.md

**Verified live:** `GET https://external-api.demo.kalshi.co/trade-api/v2/exchange/status` returns `trading_active: true` (2026-08-29).

### 1.2 Authentication (RSA-PSS)

Every authenticated REST/WS request needs three headers:

| Header | Value |
|---|---|
| `KALSHI-ACCESS-KEY` | API key ID (UUID) |
| `KALSHI-ACCESS-TIMESTAMP` | Unix time **milliseconds** (string) |
| `KALSHI-ACCESS-SIGNATURE` | Base64 RSA-PSS-SHA256 signature |

**Message to sign:** `timestamp + METHOD + path` where:

- `METHOD` is uppercase (`GET`, `POST`, …)
- `path` is from API root, **includes** `/trade-api/v2`, **excludes** query string  
  Example: for `…/trade-api/v2/markets?limit=5`, sign `/trade-api/v2/markets`

**Crypto:** RSA-PSS, MGF1-SHA256, `salt_length=padding.PSS.DIGEST_LENGTH` (32 bytes).

**Demo auth snippet** (owned helper — use in `services/api/app/market/kalshi_auth.py`):

```python
import base64
import datetime
from urllib.parse import urlparse

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

DEMO_BASE = "https://external-api.demo.kalshi.co/trade-api/v2"


def load_private_key(path: str):
    with open(path, "rb") as f:
        return serialization.load_pem_private_key(f.read(), password=None)


def sign(private_key, method: str, path: str, timestamp_ms: str | None = None) -> dict[str, str]:
    ts = timestamp_ms or str(int(datetime.datetime.now().timestamp() * 1000))
    sign_path = path.split("?")[0]
    message = f"{ts}{method.upper()}{sign_path}".encode()
    sig = private_key.sign(
        message,
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH),
        hashes.SHA256(),
    )
    return {
        "KALSHI-ACCESS-TIMESTAMP": ts,
        "KALSHI-ACCESS-SIGNATURE": base64.b64encode(sig).decode(),
    }


def auth_headers(api_key_id: str, private_key, method: str, url: str) -> dict[str, str]:
    path = urlparse(url).path
    h = sign(private_key, method, path)
    h["KALSHI-ACCESS-KEY"] = api_key_id
    return h
```

**WebSocket handshake:** sign `timestamp + "GET" + "/trade-api/ws/v2"` (same headers on upgrade).  
Ref: https://docs.kalshi.com/getting_started/quick_start_authenticated_requests.md , https://docs.kalshi.com/getting_started/quick_start_websockets.md

### 1.3 Key REST endpoints (market gateway)

| Purpose | Endpoint | Auth |
|---|---|---|
| Exchange status / halt | `GET /exchange/status` | No |
| List markets | `GET /markets?status=open&limit=…` | No |
| Market detail | `GET /markets/{ticker}` | No |
| Orderbook | `GET /markets/{ticker}/orderbook` | No |
| Events (non-MVE) | `GET /events` | No |
| Multivariate events | `GET /events/multivariate` | No |
| Series metadata (category, fees) | `GET /series/{series_ticker}` | No |
| Category tags | `GET /search/tags_by_categories` | No |

**Orderbook shape:** `orderbook_fp.yes_dollars` / `no_dollars` — arrays of `[price_dollars, count_fp]`, bids only. Best YES ask = `1.00 - best_NO_bid`.  
Ref: https://docs.kalshi.com/getting_started/orderbook_responses.md

**Ticker fields** (REST market object or WS `ticker` channel): `yes_bid_dollars`, `yes_ask_dollars`, `last_price_dollars`, `volume_fp`, `open_interest_fp`.  
Ref: https://docs.kalshi.com/websockets/market-ticker.md

### 1.4 Market ticker patterns (observed on demo, 2026-08-29)

**Single-leg (tradable candidates):**

| Category | Example series | Example market ticker | Example event |
|---|---|---|---|
| Sports (NFL) | `KXNFLGAME` | `KXNFLGAME-26SEP09NESEA-NE` | `KXNFLGAME-26SEP09NESEA` |
| Sports (MLB) | `KXMLBTEAMTOTAL` | `KXMLBTEAMTOTAL-26AUG291915BOSNYYG2-NYY8` | `KXMLBTEAMTOTAL-26AUG291915BOSNYYG2` |
| Crypto | `KXBTCD` (etc.) | `KXBTCD-…` | (series `category: Crypto`) |
| Weather | `KXHIGHNY` (etc.) | `KXHIGHNY-…` | (`Climate and Weather` tag family) |
| Economics | `KXCPI`, `KXJOBLESS`, `KXFED` (etc.) | scheduled print tickers | (`Economics` category) |

**Multivariate / combo (reject):**

| Field / pattern | Example |
|---|---|
| `mve_collection_ticker` | `KXMVECROSSCATEGORY-SHARD1-R` |
| `mve_selected_legs` (≥2 legs) | `[{event: KXNFLGAME-…, market: …-NE, side: yes}, …]` |
| `event_ticker` prefix | `KXMVECROSSCATEGORY-SHARD1-S20267A6AF7F0646` |
| `ticker` suffix hash | `KXMVECROSSCATEGORY-SHARD1-S20267A6AF7F0646-F83FBED7355` |
| `custom_strike` keys | `"Associated Markets"`, `"Multivariate Event Ticker"` |

In a sample of 50 open demo markets, **42 were combos** — filtering is mandatory, not optional.

### 1.5 Thursday maintenance

- **Window:** Thursday **03:00–05:00 America/New_York** every week.
- **Trading pause:** no new orders / matching; resting orders stay unless `cancel_order_on_pause=true`.
- **Our rule:** reject new paper orders in this window (per AGENTS.md).
- **Detection:** cron on ET wall clock **and** `GET /exchange/status` → `trading_active == false`.
- Ref: https://docs.kalshi.com/getting_started/maintenance_and_pauses.md , https://help.kalshi.com/en/articles/13823807-what-are-trading-hours

### 1.6 Position limits (live only — notes for later)

Not needed for paper beta, but documented for live waitlist:

- Event-market API has **order groups** (rolling 15s contract caps), not a simple per-market max in the Trade API docs.
- Margin/perps lane exposes `GET /margin/notional_risk_limit` for notional caps per market.
- Subaccounts: up to 63 numbered + primary (Advanced tier+).
- Ref: https://docs.kalshi.com/getting_started/order_groups.md , https://docs.kalshi.com/getting_started/subaccounts.md

---

## 2. Python client comparison

| Package | Official? | Last publish (research date) | Python | WebSocket | Notes |
|---|---|---|---|---|---|
| **`kalshi-python-sync`** | **Yes** | **v3.29.0** (PyPI) | **≥3.13** | Via separate async pkg | OpenAPI-generated; `KalshiClient` + `Configuration(host=…)`. **Recommended.** |
| `kalshi-python-async` | Yes | tracks sync | ≥3.13 | Yes | Use if we need async WS later. |
| `kalshi-python` | Deprecated | — | — | — | Do not use. |
| `pykalshi` | No (ArshKA) | v2.0.0 | ≥3.9 | Yes | Nice ergonomics + WS; unofficial; API field churn (May 2026 direction migration). |
| `kalshi-sdk` | No (TexasCoding) | v12.0.0 | ≥3.12 | — | Third-party; not Kalshi-maintained. |

**Pick:** `kalshi-python-sync` for Phase C gateway, with:

```python
from kalshi_python_sync import Configuration, KalshiClient

config = Configuration(host="https://external-api.demo.kalshi.co/trade-api/v2")
config.api_key_id = os.environ["KALSHI_API_KEY_ID"]
config.private_key_pem = Path(os.environ["KALSHI_PRIVATE_KEY_PATH"]).read_text()
client = KalshiClient(config)
# e.g. client.get_markets(status="open", limit=100)
```

Refs: https://docs.kalshi.com/sdks/overview.md , https://pypi.org/project/kalshi-python-sync/ , https://docs.kalshi.com/sdks/python/quickstart.md

SDK caveat (from Kalshi): SDKs may lag API; OpenAPI spec is source of truth for production traders. For our read-only market gateway + paper fills, lag risk is low.

---

## 3. Paper matching design

### 3.1 Principles

- **Limit orders only** — no market orders.
- **Price source:** Kalshi demo orderbook / ticker (or fixtures when offline).
- **Fill model:** internal matcher; no Kalshi order submission in Stage 1–2.

### 3.2 Order book → displayed bid/ask

From Kalshi orderbook (binary reciprocity):

- `best_yes_bid` = last element of `yes_dollars`
- `best_yes_ask` = `1.00 - best_no_bid`
- `best_no_bid` / `best_no_ask` symmetrically

**Mid:** `(best_yes_bid + best_yes_ask) / 2` when both sides exist; else use ticker `last_price_dollars` or reject quote.

### 3.3 Fill price (AGENTS.md)

> Paper fill: worse of mid vs 1¢ inside displayed bid/ask

For a **buy YES** limit at `L`:

| Step | Rule |
|---|---|
| 1 | If `L < best_yes_ask` → **rest** (no fill) |
| 2 | If `L ≥ best_yes_ask` → **cross** (taker) |
| 3 | Cross fill price | `max(mid, best_yes_ask - 0.01)` for buys; symmetric for sells / NO side |
| 4 | Fee | Taker fee formula if crossed (§5) |
| 5 | Premium debit | `fill_price × contracts` from cash |

Use `Decimal` for all prices. Respect market `price_ranges` / `price_level_structure` (tick size).

### 3.4 Partial fills

When crossing size exceeds top-of-book depth:

1. Walk implied ask levels (from reciprocal NO bids) until size filled or limit exhausted.
2. Each level can partial; aggregate multiple fills into one `Fill` row or multiple rows — **recommend one `Fill` per price level** for audit clarity.
3. Unfilled remainder rests as limit order if any size left and order is not IOC (we only support GTC limits).

### 3.5 Resting orders

- No fee on rest.
- Re-evaluate on each book update (poll or WS): if market moves through limit, fill per §3.3.
- Store `client_order_id` for idempotency (Phase F).

### 3.6 Equity / MTM

Per AGENTS.md: `equity = cash + mark-to-mid(open positions)`; one contract settles at $1.

---

## 4. Combo / multivariate detection heuristic

**Function:** `is_tradable_market(market, event, series) -> bool`

Return **False** (reject) if **any** of:

```python
def is_combo_market(m: dict) -> bool:
    if m.get("mve_collection_ticker"):
        return True
    legs = m.get("mve_selected_legs") or []
    if len(legs) >= 2:
        return True
    if len(legs) == 1 and legs[0].get("market_ticker") != m.get("ticker"):
        return True  # defensive
    ticker = m.get("ticker", "")
    event_ticker = m.get("event_ticker", "")
    if event_ticker.startswith("KXMVE") or ticker.startswith("KXMVE"):
        return True
    cs = m.get("custom_strike") or {}
    if cs.get("Multivariate Event Ticker") or cs.get("Associated Markets"):
        return True
    return False
```

**Additional safeguards:**

- Never ingest from `GET /events/multivariate` into the tradable board.
- Optionally block series where `fee_type == "quadratic_with_combo_maker_fees"` (combo-specific fee class).
- Unit test: `test_combo_ticker_rejected` should use a recorded fixture from demo (e.g. `KXMVECROSSCATEGORY-SHARD1-S20267A6AF7F0646-F83FBED7355`).

Refs: https://docs.kalshi.com/api-reference/market/get-market.md , https://docs.kalshi.com/api-reference/events/get-multivariate-events.md

---

## 5. Fee formula and test vectors

### 5.1 Formula (AGENTS.md / Kalshi general taker)

```
fee_dollars = ceil_to_cent(M × 0.07 × C × P × (1 − P))
```

- `M` = series fee multiplier (default `1`; read from `GET /series/{ticker}` → `fee_multiplier`)
- `C` = contracts (integer for our tests)
- `P` = fill price in dollars (0.01–0.99)
- `ceil_to_cent` = round up to next $0.01 **per order** (use `Decimal`, not float)

Maker/resting fills: **$0** fee in our paper sim unless we later model maker fees (not required for beta).

Kalshi also has 6-decimal internal trade fees + balance rounding; for paper sim **per-order cent ceil on the quadratic formula is sufficient** and matches published examples.

Ref: https://docs.kalshi.com/getting_started/fee_rounding.md , Kalshi fee schedule PDF linked from series API.

### 5.2 Reference implementation

```python
from decimal import Decimal, ROUND_CEILING

def taker_fee_dollars(contracts: int, price: Decimal, multiplier: Decimal = Decimal("1")) -> Decimal:
    raw = multiplier * Decimal("0.07") * Decimal(contracts) * price * (Decimal("1") - price)
    return (raw * 100).to_integral_value(rounding=ROUND_CEILING) / 100
```

### 5.3 Test vectors (M=1)

| C | P | Raw fee | Fee (ceil cent) | Notes |
|---|---|---|---|---|
| 100 | 0.10 | $0.63 | **$0.63** | Symmetric with 0.90 |
| 100 | 0.50 | $1.75 | **$1.75** | Peak; `test_taker_fee_at_50c_100_contracts` |
| 100 | 0.90 | $0.63 | **$0.63** | Symmetric with 0.10 |
| 1 | 0.10 | $0.0063 | **$0.01** | Per-order ceil matters |
| 1 | 0.50 | $0.0175 | **$0.02** | |
| 1 | 0.90 | $0.0063 | **$0.01** | |

**Float trap:** `0.07 * 100 * 0.10 * 0.90` in IEEE float can ceil to **$0.64** — always use `Decimal`.

---

## 6. Category allowlist (sports, crypto, weather, economics)

**Approach:** join market → event → series; filter on `series.category` and/or `event.category`.

| Funded Events bucket | Kalshi `category` / tag families |
|---|---|
| sports | `Sports` |
| crypto | `Crypto` |
| weather | `Climate and Weather` |
| economics/finance | `Economics` (+ scheduled prints: Fed, CPI, Jobs, GDP tags) |

**Exclude** (non-exhaustive): `Elections`, `Entertainment`, `Companies`, `Financials` (unless mapped), all `KXMVE*` combos.

**API:** `GET /search/tags_by_categories` for discovery; cache series→category map in Redis/DB with TTL.

---

## 7. Competitor scan — what not to copy

| Firm | Model | Risk for us |
|---|---|---|
| **PropMarket** (prop.market) | Eval → funded trading on **Polymarket/Kalshi**; markets as “live funded” | Implies live venue execution; US Polymarket routing is legally murky. **Do not** claim we fund live Kalshi accounts. |
| PolyFundr, Funding Predicts, FundedPoly | Prediction-market evals | Various; several emphasize instant funding / high splits. We keep **eval gate**, **capped manual payouts**, **sim disclosure**. |
| PropMarket rules | 20% target / 10% DD / 30-day limit; trade only 20–80¢ | Different economics; our rules are in AGENTS.md — don’t silently adopt theirs. |

**Copy patterns OK:** eval fee + reset revenue, consistency rules, category restrictions, paper-then-payout funnel.

**Do not copy:** “trade live on Polymarket with our capital”, auto-payout promises, sportsbook marketing, hiding sim nature.

Refs: https://prop.market/ , https://www.globenewswire.com/news-release/2026/06/05/3307352/0/en/PropMarket-Launches-as-the-First-Prop-Firm-Built-for-Prediction-Markets.html , https://vettedpropfirms.com/prediction-market-prop-firms/

---

## 8. NFL 2026 Week 1 — beta timing

**Confirmed:** 2026 NFL regular season **opens Wednesday, 9 September 2026**.

- Kickoff game: **New England @ Seattle**, 8:20 p.m. ET (NBC) — matches demo event `KXNFLGAME-26SEP09NESEA`.
- Week 1 runs **Sep 9–14** (Thu international game, Sun slate, Mon night).

This aligns with public beta target **Monday 8 Sep 2026** (day before kickoff) and fallback **12 Sep 2026**.

Refs: https://www.nfl.com/news/2026-nfl-schedule-release-complete-slate-of-week-1-games , https://en.wikipedia.org/wiki/2026_NFL_season

---

## 9. Open questions (need human input)

1. **Python 3.12 vs 3.13:** Official SDK requires 3.13. OK to bump `docker-compose` / CI to 3.13, or prefer raw `httpx` on 3.12?
2. **Demo API keys:** Human must create demo account + PEM at `./secrets/kalshi-demo.pem` (not in repo). Confirm when ready for Phase C live polling.
3. **Category mapping edge cases:** Include `Financials` / `Commodities` under economics, or strict four-bucket only?
4. **Sports scope for beta:** All `Sports` series, or NFL-only flag for week 1 launch?
5. **Paper fill aggressiveness:** Is “1¢ inside displayed bid/ask” applied on both sides for sells, or only buys? (Plan implies symmetric — confirm.)
6. **Fractional contracts:** Kalshi now supports `*_fp` fractional sizes; do we enforce **integer contracts only** for beta?
7. **Series fee multiplier:** Use live `fee_multiplier` from API per series, or assume `M=1` for all paper fees?
8. **WebSocket vs poll:** Is 2–5s REST poll acceptable for beta board, or require WS before launch?

---

## 10. Phase B readiness checklist

After approval of this doc:

- [ ] Add `docs/RULES.md` and `.env.example` (per execution plan §0)
- [ ] Implement ledger + rules engine with pytest names from plan §6 Phase B
- [ ] Record Kalshi fixtures under `services/api/tests/fixtures/` (combo + single-leg samples from this research)
- [ ] No frontend until Phase B tests pass

---

## Sources

- Kalshi docs: https://docs.kalshi.com/
- Demo API probe: `external-api.demo.kalshi.co/trade-api/v2` (2026-08-29)
- NFL schedule: https://www.nfl.com/news/2026-nfl-schedule-release-complete-slate-of-week-1-games
- PropMarket: https://prop.market/
