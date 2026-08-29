# Funded Events

MFFU-style evaluation and sim-funded paper trading on Kalshi event-contract prices.

## Status

- Phase A: research (`docs/RESEARCH.md`)
- Phase B: ledger + rules engine (pytest)
- Phase C: Kalshi demo market gateway (httpx, fixture mode)

Live Kalshi order routing is out of scope for this beta.

## Quick start

```bash
cp .env.example .env
mkdir -p secrets && chmod 700 secrets
# paste demo PEM to secrets/kalshi-demo.pem && chmod 600 secrets/kalshi-demo.pem

cd services/api
pip install -e ".[dev]"
python3 -m pytest tests/ -v

cd ../..
python3 scripts/ping_demo.py
```

## API

```bash
cd services/api
uvicorn app.main:app --reload
```

Endpoints:

- `GET /health`
- `GET /exchange/status`
- `GET /markets/tradable`
- `GET /markets/{ticker}/mid`

## Configuration

Read from environment only (never commit `.env` or `secrets/`):

| Variable | Default |
|---|---|
| `KALSHI_HOST` | `https://external-api.demo.kalshi.co/trade-api/v2` |
| `KALSHI_API_KEY_ID` | — |
| `KALSHI_PRIVATE_KEY_PATH` | `./secrets/kalshi-demo.pem` |

## Docs

- `AGENTS.md` — product and engineering rules
- `CURSOR_EXECUTION_PLAN.md` — phased build plan
- `PHASE_A_APPROVAL.md` — approved decisions
- `docs/RULES.md` — state machine and fill rules
