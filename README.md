# Polymarket BTC 5m Mean-Reversion

A Python backtester and live trading bot for a mean-reversion strategy on Polymarket's BTC Up/Down 5-minute binary option markets.

## Strategy

Enter a position when a token price drops to or below `entry_threshold` (default 0.20). Exit on:
- **Take profit** — price rises to `entry_price × (1 + profit_target)`
- **Stop loss** — price falls to `entry_price × (1 − stop_loss_pct)`
- **Settlement** — hold to expiry; win/lose based on BTC direction

## Project Structure

```
src/
  config.py     StrategyParams dataclass + 60-combination PARAM_GRID
  strategy.py   Pure functions: check_entry, check_exit, ExitType, simulate_trade
  gamma.py      Gamma API client — timestamp-based market discovery + SDK price history
  backtest.py   Fetch markets, run simulation, return trade list
  metrics.py    Win rate, avg/median PnL, Sharpe, exit distribution
  client.py     Build public/trading/relayer ClobClient from .env
  trader.py     Live polling loop — monitor prices, place/cancel orders
scripts/
  backtest.py          CLI: parameter grid scan or single-run, print report
  trade.py             CLI: run live trader with configurable params
  check_creds.py       Verify .env credentials + on-chain deposit wallet state
  setup_deposit_wallet.py  One-time deposit wallet deploy + pUSD allowances
tests/
  test_strategy.py
  test_backtest.py
  test_metrics.py
```

## Setup

### 1. Install dependencies

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### 2. Configure `.env`

Edit `.env` and fill in your EOA private key:

```
PRIVATE_KEY=your_eoa_private_key_hex   # no 0x prefix
```

### 3. Derive initial CLOB credentials (EOA mode)

```bash
make creds
```

Only requires `PRIVATE_KEY` in `.env` (no deposit wallet yet). Copy the printed values into `.env`:

```
CLOB_API_KEY=...
CLOB_SECRET=...
CLOB_PASS_PHRASE=...
```

### 4. Derive builder credentials (one-time)

```bash
make creds-builder
```

Requires `PRIVATE_KEY`, `CLOB_API_KEY`, `CLOB_SECRET`, `CLOB_PASS_PHRASE` — but NOT `DEPOSIT_WALLET`. Copy the printed values into `.env`:

```
BUILDER_API_KEY=...
BUILDER_SECRET=...
BUILDER_PASS_PHRASE=...
```

### 5. Deploy deposit wallet (one-time)

```bash
make setup-wallet
```

Requires `BUILDER_API_KEY`, `BUILDER_SECRET`, `BUILDER_PASS_PHRASE`. Copy the printed `DEPOSIT_WALLET=0x...` into `.env`.

### 6. Re-derive CLOB credentials in POLY_1271 mode

```bash
make creds
```

Now that `DEPOSIT_WALLET` is set, this re-derives the key bound to the deposit wallet (instead of the EOA). Update `.env` with the new values.

### 7. Verify everything

```bash
make check-creds
```

Expected output: credentials OK, pUSD balance > 0, all three contract allowances = unlimited.

## Make Targets

| Target | Description |
|--------|-------------|
| `make install` | Create venv and install dependencies |
| `make check-network` | Verify public API reachability (no `.env` needed) |
| `make check-creds` | Verify `.env` credentials + on-chain deposit wallet state |
| `make setup-wallet` | Deploy deposit wallet + approve pUSD allowances (one-time) |
| `make creds` | Derive CLOB L2 API credentials from private key |
| `make dry-run` | Paper trade with real prices, no real orders |
| `make trade` | Live trade with real orders |
| `make backtest` | Single-param backtest |
| `make grid` | Full 60-combination parameter grid scan |
| `make test` | Run unit tests |

## Backtest

```bash
# Single parameter set
make backtest THRESHOLD=0.20 PROFIT=0.50 STOPLOSS=0.30

# Limit entries per window
make backtest THRESHOLD=0.15 PROFIT=0.75 MAX_TRADES=1

# Time-gate: skip entry in final 60s of window
make backtest THRESHOLD=0.20 PROFIT=0.50 MIN_ENTRY_SECS=60

# Full 60-combination grid scan
make grid MARKETS=100 DAYS=7
```

Or run the script directly:

```bash
python scripts/backtest.py --threshold 0.20 --profit 0.50 --stoploss 0.30 --days 7 --verbose
```

Options:

| Flag | Default | Description |
|------|---------|-------------|
| `--threshold` | grid | Entry price threshold |
| `--profit` | grid | Take-profit fraction (0.50 = 50%) |
| `--stoploss` | grid | Stop-loss fraction (omit to disable) |
| `--markets` | 200 | Max markets per parameter set |
| `--days` | 7 | Days of history to look back |
| `--max-trades` | unlimited | Max entries per 5m window |
| `--min-entry-secs` | 0 | Skip entry if fewer than N seconds remain |
| `--min-exit-secs` | 0 | Skip TP/SL exit if fewer than N seconds remain |
| `--verbose` | off | Print per-trade detail |

## Live Trading

### Paper trade (no real orders)

```bash
make dry-run THRESHOLD=0.20 PROFIT=0.50 SIZE=10
```

### Live trade

```bash
make trade THRESHOLD=0.20 PROFIT=0.50 STOPLOSS=0.30 SIZE=100
```

Or with full options:

```bash
python scripts/trade.py \
  --threshold 0.20 \
  --profit 0.50 \
  --stoploss 0.30 \
  --size 100 \
  --max-trades 1 \
  --min-entry-secs 60 \
  --min-exit-secs 60 \
  --market-order \
  --verbose
```

Options:

| Flag | Default | Description |
|------|---------|-------------|
| `--threshold` | 0.20 | Entry price threshold |
| `--profit` | 0.50 | Take-profit fraction |
| `--stoploss` | None | Stop-loss fraction (omit to disable) |
| `--size` | 100 | Position size in USDC per trade |
| `--max-trades` | unlimited | Max entries per 5m window |
| `--min-entry-secs` | 0 | Skip entry if fewer than N seconds remain in window |
| `--min-exit-secs` | 0 | Skip TP/SL exit if fewer than N seconds remain (hold to settlement) |
| `--market-order` | off | Use FOK market orders instead of GTC limit orders |
| `--dry-run` | off | Paper trade: real prices, no real orders |
| `--verbose` | off | Show per-tick price debug logs |

## Tests

```bash
make test
```

## How Markets Are Discovered

Polymarket BTC 5m markets have slugs of the form `btc-updown-5m-{unix_timestamp}` where the timestamp is the start of each 5-minute window (aligned to 300-second boundaries). The trader computes the current window start as `now - (now % 300)` and fetches:

```
https://gamma-api.polymarket.com/markets/slug/btc-updown-5m-{timestamp}
```

## Troubleshooting

**`the order signer address has to be the address of the API KEY`**

The CLOB API key is not registered to the deposit wallet. Re-derive credentials:

```bash
make creds
# Copy CLOB_API_KEY, CLOB_SECRET, CLOB_PASS_PHRASE into .env
```

Note: `make creds` will log a `status=400 Could not create api key` warning — this is expected (the POST attempt fails because a key already exists; the GET fallback derives the existing key successfully).

**`KeyError: 'CLOB_API_KEY'` when running `make creds`**

`PRIVATE_KEY` or `DEPOSIT_WALLET` is missing from `.env`. Run `make setup-wallet` first.

**`pUSD balance: 0` in `make check-creds`**

Deposit funds to the deposit wallet address shown in `make check-creds`. The deposit wallet (not your EOA) must hold pUSD.

## Dependencies

- `py_clob_client_v2` — Polymarket CLOB SDK (order placement, price history)
- `py_builder_relayer_client` — deposit wallet deployment via relayer
- `py_builder_signing_sdk` — builder API key signing
- `requests` — Gamma API calls (market discovery)
- `python-dotenv` — `.env` loading
- `eth-account` — wallet signing
- `pytest` — tests
