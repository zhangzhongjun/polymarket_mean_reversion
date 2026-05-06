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
  client.py     Build public/trading ClobClient from .env
  trader.py     Live polling loop — monitor prices, place/cancel orders
scripts/
  backtest.py   CLI: parameter grid scan or single-run, print report
  trade.py      CLI: run live trader with configurable params
tests/
  test_strategy.py
  test_backtest.py
  test_metrics.py
```

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with your wallet private key and API credentials. To derive CLOB credentials from your private key:

```bash
python -c "from src.client import derive_creds; derive_creds()"
```

## Backtest

```bash
# Single parameter set
python scripts/backtest.py --threshold 0.20 --profit 0.50 --days 7

# With stop loss
python scripts/backtest.py --threshold 0.20 --profit 0.50 --stoploss 0.30

# Full 60-combination grid scan (slow — makes many API calls)
python scripts/backtest.py --markets 100 --days 7
```

Options:

| Flag | Default | Description |
|------|---------|-------------|
| `--threshold` | grid | Entry price threshold |
| `--profit` | grid | Take-profit fraction (0.50 = 50%) |
| `--stoploss` | grid | Stop-loss fraction (omit to disable) |
| `--markets` | 200 | Max markets per parameter set |
| `--days` | 7 | Days of history to look back |

## Live Trading

```bash
python scripts/trade.py --threshold 0.20 --profit 0.50 --stoploss 0.30 --size 100
```

The trader polls prices every 10 seconds, places limit orders on entry/exit signals, and resets state between 5-minute market windows.

## Tests

```bash
make test
```

## How Markets Are Discovered

Polymarket BTC 5m markets have slugs of the form `btc-updown-5m-{unix_timestamp}` where the timestamp is the start of each 5-minute window (aligned to 300-second boundaries). The backtest generates these timestamps for a given time range and fetches each market from:

```
https://gamma-api.polymarket.com/markets/slug/btc-updown-5m-{timestamp}
```

## Dependencies

- `py_clob_client_v2` — Polymarket CLOB SDK (order placement, price history)
- `requests` — Gamma API calls (market discovery)
- `python-dotenv` — `.env` loading
- `eth-account` — wallet signing
- `pytest` — tests
