# Polymarket BTC 5m Mean-Reversion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python backtester and live trading bot for a mean-reversion strategy on Polymarket BTC Up/Down 5m binary options.

**Architecture:** Three layers: (1) data access via Gamma REST API for historical markets + CLOB REST for price history + live polling; (2) pure strategy logic with stateless entry/exit signal functions; (3) a backtest runner that replays historical price series and a live trader that polls prices and places orders via `py_clob_client_v2`.

**Tech Stack:** Python 3.11+, `py_clob_client_v2`, `requests`, `python-dotenv`, `pytest`, `eth-account`

---

## File Structure

| File | Responsibility |
|------|----------------|
| `requirements.txt` | All Python dependencies |
| `.env.example` | Required environment variable template |
| `src/__init__.py` | Empty package marker |
| `src/config.py` | `StrategyParams` dataclass + `PARAM_GRID` |
| `src/client.py` | Build public/trading `ClobClient` from env vars |
| `src/gamma.py` | Gamma API: fetch BTC 5m markets, parse response, fetch price history |
| `src/strategy.py` | Pure functions: `check_entry`, `check_exit`, `ExitType`, `simulate_trade` |
| `src/backtest.py` | Fetch markets + price histories, run simulation, return trade list |
| `src/metrics.py` | Compute win rate, avg/median pnl, Sharpe, exit distribution |
| `src/trader.py` | Live polling loop: monitor prices, place/cancel orders |
| `scripts/backtest.py` | CLI: parameter grid scan, print report |
| `scripts/trade.py` | CLI: run live trader with configurable params |
| `tests/__init__.py` | Empty package marker |
| `tests/test_strategy.py` | Unit tests for `strategy.py` and `config.py` |
| `tests/test_backtest.py` | Unit tests for `backtest.py` and `gamma.py` with mocks |
| `tests/test_metrics.py` | Unit tests for `metrics.py` |

---

### Task 1: Project Setup

**Files:**
- Create: `requirements.txt`
- Create: `.env.example`
- Create: `src/__init__.py`
- Create: `tests/__init__.py`
- Create: `scripts/__init__.py`

- [ ] **Step 1: Create requirements.txt**

```
py_clob_client_v2
requests
python-dotenv
pytest
eth-account
```

- [ ] **Step 2: Create .env.example**

```bash
# Polygon wallet private key (hex, no 0x prefix)
PK=your_private_key_here

# Polymarket CLOB L2 API credentials
# Obtain by running: python -c "from src.client import derive_creds; derive_creds()"
CLOB_API_KEY=
CLOB_SECRET=
CLOB_PASS_PHRASE=

# API endpoints (these are the production mainnet defaults)
CLOB_API_URL=https://clob.polymarket.com
CHAIN_ID=137
```

- [ ] **Step 3: Install dependencies and create package markers**

```bash
pip install -r requirements.txt
mkdir -p src tests scripts
touch src/__init__.py tests/__init__.py scripts/__init__.py
```

- [ ] **Step 4: Verify installation**

```bash
python -c "import py_clob_client_v2; print('SDK OK')"
```
Expected: `SDK OK`

- [ ] **Step 5: Commit**

```bash
git init
git add requirements.txt .env.example src/__init__.py tests/__init__.py scripts/__init__.py
git commit -m "chore: initial project structure and dependencies"
```

---

### Task 2: Strategy Config

**Files:**
- Create: `src/config.py`
- Create: `tests/test_strategy.py`

- [ ] **Step 1: Write failing test**

```python
# tests/test_strategy.py
from src.config import StrategyParams, PARAM_GRID

def test_default_params():
    p = StrategyParams()
    assert p.entry_threshold == 0.20
    assert p.profit_target == 0.50
    assert p.stop_loss_pct == 0.30
    assert p.position_size_usdc == 100.0

def test_param_grid_has_expected_count():
    # 5 thresholds × 4 profit targets × 3 stop-loss values = 60 combinations
    assert len(PARAM_GRID) == 60
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_strategy.py -v
```
Expected: `ModuleNotFoundError`

- [ ] **Step 3: Implement src/config.py**

```python
from dataclasses import dataclass
from typing import Optional

@dataclass
class StrategyParams:
    entry_threshold: float = 0.20
    profit_target: float = 0.50
    stop_loss_pct: Optional[float] = 0.30
    position_size_usdc: float = 100.0

PARAM_GRID = [
    StrategyParams(entry_threshold=et, profit_target=pt, stop_loss_pct=sl)
    for et in [0.10, 0.15, 0.20, 0.25, 0.30]
    for pt in [0.30, 0.50, 0.75, 1.00]
    for sl in [None, 0.30, 0.50]
]
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_strategy.py -v
```
Expected: `PASSED` (2 tests)

- [ ] **Step 5: Commit**

```bash
git add src/config.py tests/test_strategy.py
git commit -m "feat: add StrategyParams config and 60-combination parameter grid"
```

---

### Task 3: Core Strategy Logic

**Files:**
- Create: `src/strategy.py`
- Modify: `tests/test_strategy.py`

- [ ] **Step 1: Write failing tests**

Add to `tests/test_strategy.py`:

```python
from src.strategy import check_entry, check_exit, ExitType, simulate_trade

def test_check_entry_triggers_at_or_below_threshold():
    assert check_entry(price=0.18, threshold=0.20) is True
    assert check_entry(price=0.20, threshold=0.20) is True

def test_check_entry_does_not_trigger_above_threshold():
    assert check_entry(price=0.21, threshold=0.20) is False

def test_check_exit_take_profit():
    # 0.31 >= 0.20 * 1.50 = 0.30 → take profit
    result = check_exit(entry_price=0.20, current_price=0.31,
                        profit_target=0.50, stop_loss_pct=0.30)
    assert result == ExitType.TAKE_PROFIT

def test_check_exit_stop_loss():
    # 0.13 <= 0.20 * 0.70 = 0.14 → stop loss
    result = check_exit(entry_price=0.20, current_price=0.13,
                        profit_target=0.50, stop_loss_pct=0.30)
    assert result == ExitType.STOP_LOSS

def test_check_exit_no_signal():
    result = check_exit(entry_price=0.20, current_price=0.22,
                        profit_target=0.50, stop_loss_pct=0.30)
    assert result is None

def test_check_exit_no_stop_loss_configured():
    # price crashed but stop loss is disabled → no exit signal
    result = check_exit(entry_price=0.20, current_price=0.05,
                        profit_target=0.50, stop_loss_pct=None)
    assert result is None

def test_simulate_trade_take_profit():
    # entry at tick[1]=0.19, then 0.25, 0.31 → take profit (0.19*1.5=0.285, 0.31>=0.285)
    ticks = [{"t": i * 60, "p": p} for i, p in enumerate([0.22, 0.19, 0.25, 0.31])]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=None)
    trade = simulate_trade(ticks, params, settlement_win=True)
    assert trade is not None
    assert trade["exit_type"] == ExitType.TAKE_PROFIT
    assert abs(trade["entry_price"] - 0.19) < 0.001
    assert abs(trade["pnl_pct"] - (0.31 - 0.19) / 0.19) < 0.001

def test_simulate_trade_stop_loss():
    # entry at tick[0]=0.20, then 0.12 → stop loss (0.12 <= 0.20*0.70=0.14)
    ticks = [{"t": i * 60, "p": p} for i, p in enumerate([0.20, 0.12])]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=0.30)
    trade = simulate_trade(ticks, params, settlement_win=True)
    assert trade["exit_type"] == ExitType.STOP_LOSS
    assert trade["pnl_pct"] < 0

def test_simulate_trade_resolution_win():
    # never triggers TP or SL → holds to settlement, token wins
    ticks = [{"t": i * 60, "p": p} for i, p in enumerate([0.20, 0.22, 0.23])]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=None)
    trade = simulate_trade(ticks, params, settlement_win=True)
    assert trade["exit_type"] == ExitType.RESOLUTION_WIN
    assert abs(trade["pnl_pct"] - (1.00 - 0.20) / 0.20) < 0.001  # +400%

def test_simulate_trade_resolution_lose():
    ticks = [{"t": i * 60, "p": p} for i, p in enumerate([0.20, 0.22, 0.23])]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=None)
    trade = simulate_trade(ticks, params, settlement_win=False)
    assert trade["exit_type"] == ExitType.RESOLUTION_LOSE
    assert abs(trade["pnl_pct"] - (0.00 - 0.20) / 0.20) < 0.001  # -100%

def test_simulate_trade_no_entry():
    # price never drops to threshold → no trade
    ticks = [{"t": i * 60, "p": p} for i, p in enumerate([0.40, 0.42, 0.45])]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=None)
    assert simulate_trade(ticks, params, settlement_win=True) is None
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_strategy.py -v
```
Expected: Multiple failures with `ImportError` or `ModuleNotFoundError`

- [ ] **Step 3: Implement src/strategy.py**

```python
from enum import Enum
from typing import Optional
from src.config import StrategyParams


class ExitType(str, Enum):
    TAKE_PROFIT = "take_profit"
    STOP_LOSS = "stop_loss"
    RESOLUTION_WIN = "resolution_win"
    RESOLUTION_LOSE = "resolution_lose"


def check_entry(price: float, threshold: float) -> bool:
    return price <= threshold


def check_exit(
    entry_price: float,
    current_price: float,
    profit_target: float,
    stop_loss_pct: Optional[float],
) -> Optional[ExitType]:
    if current_price >= entry_price * (1 + profit_target):
        return ExitType.TAKE_PROFIT
    if stop_loss_pct is not None and current_price <= entry_price * (1 - stop_loss_pct):
        return ExitType.STOP_LOSS
    return None


def simulate_trade(
    ticks: list[dict],          # [{"t": unix_ts, "p": float}, ...] sorted ascending
    params: StrategyParams,
    settlement_win: bool,        # True if this token settles at 1.00
) -> Optional[dict]:
    """
    Simulate one trade on a price series for a single token within one market window.
    Returns trade dict or None if no entry was triggered.
    """
    entry_price: Optional[float] = None
    entry_time: Optional[int] = None

    for tick in ticks:
        price = float(tick["p"])
        ts = int(tick["t"])

        if entry_price is None:
            if check_entry(price, params.entry_threshold):
                entry_price = price
                entry_time = ts
            continue

        exit_type = check_exit(entry_price, price, params.profit_target, params.stop_loss_pct)
        if exit_type is not None:
            pnl_pct = (price - entry_price) / entry_price
            return {
                "entry_time": entry_time,
                "exit_time": ts,
                "entry_price": entry_price,
                "exit_price": price,
                "exit_type": exit_type,
                "pnl_pct": pnl_pct,
            }

    if entry_price is None:
        return None

    # Held to settlement
    exit_price = 1.0 if settlement_win else 0.0
    exit_type = ExitType.RESOLUTION_WIN if settlement_win else ExitType.RESOLUTION_LOSE
    pnl_pct = (exit_price - entry_price) / entry_price
    return {
        "entry_time": entry_time,
        "exit_time": ticks[-1]["t"] if ticks else entry_time,
        "entry_price": entry_price,
        "exit_price": exit_price,
        "exit_type": exit_type,
        "pnl_pct": pnl_pct,
    }
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_strategy.py -v
```
Expected: All tests `PASSED`

- [ ] **Step 5: Commit**

```bash
git add src/strategy.py tests/test_strategy.py
git commit -m "feat: add core strategy logic — entry/exit signals, ExitType, simulate_trade"
```

---

### Task 4: Metrics Computation

**Files:**
- Create: `src/metrics.py`
- Create: `tests/test_metrics.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_metrics.py
from src.metrics import compute_metrics
from src.strategy import ExitType

def test_win_rate_and_averages():
    trades = [
        {"pnl_pct": 0.5,  "exit_type": ExitType.TAKE_PROFIT},
        {"pnl_pct": -0.3, "exit_type": ExitType.STOP_LOSS},
        {"pnl_pct": 4.0,  "exit_type": ExitType.RESOLUTION_WIN},
        {"pnl_pct": -1.0, "exit_type": ExitType.RESOLUTION_LOSE},
    ]
    m = compute_metrics(trades)
    assert m["n_trades"] == 4
    assert abs(m["win_rate"] - 0.5) < 0.001
    expected_avg = (0.5 - 0.3 + 4.0 - 1.0) / 4
    assert abs(m["avg_pnl_pct"] - expected_avg) < 0.001
    assert abs(m["total_pnl_pct"] - (0.5 - 0.3 + 4.0 - 1.0)) < 0.001

def test_exit_distribution():
    trades = [
        {"pnl_pct": 0.5,  "exit_type": ExitType.TAKE_PROFIT},
        {"pnl_pct": 0.5,  "exit_type": ExitType.TAKE_PROFIT},
        {"pnl_pct": -0.3, "exit_type": ExitType.STOP_LOSS},
        {"pnl_pct": 4.0,  "exit_type": ExitType.RESOLUTION_WIN},
    ]
    m = compute_metrics(trades)
    d = m["exit_distribution"]
    assert d["take_profit"] == 2
    assert d["stop_loss"] == 1
    assert d["resolution_win"] == 1
    assert d.get("resolution_lose", 0) == 0

def test_median_even_count():
    trades = [
        {"pnl_pct": 0.1, "exit_type": ExitType.TAKE_PROFIT},
        {"pnl_pct": 0.3, "exit_type": ExitType.TAKE_PROFIT},
        {"pnl_pct": 0.5, "exit_type": ExitType.TAKE_PROFIT},
        {"pnl_pct": 0.7, "exit_type": ExitType.TAKE_PROFIT},
    ]
    m = compute_metrics(trades)
    assert abs(m["median_pnl_pct"] - 0.4) < 0.001  # (0.3+0.5)/2

def test_sharpe_positive_for_consistent_gains():
    trades = [{"pnl_pct": 0.5, "exit_type": ExitType.TAKE_PROFIT}] * 10
    m = compute_metrics(trades)
    assert m["sharpe"] is None  # std=0, undefined

def test_empty_trades():
    m = compute_metrics([])
    assert m["n_trades"] == 0
    assert m["win_rate"] == 0.0
    assert m["sharpe"] is None
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_metrics.py -v
```
Expected: `ModuleNotFoundError`

- [ ] **Step 3: Implement src/metrics.py**

```python
import math
from collections import Counter
from typing import Optional


def compute_metrics(trades: list[dict]) -> dict:
    """
    trades: list of dicts from simulate_trade() — each must have "pnl_pct" and "exit_type".
    """
    if not trades:
        return {
            "n_trades": 0,
            "win_rate": 0.0,
            "avg_pnl_pct": None,
            "median_pnl_pct": None,
            "total_pnl_pct": None,
            "sharpe": None,
            "exit_distribution": {},
        }

    pnl_list = [t["pnl_pct"] for t in trades]
    n = len(pnl_list)
    avg = sum(pnl_list) / n
    total = sum(pnl_list)
    winning = [p for p in pnl_list if p > 0]

    sorted_pnl = sorted(pnl_list)
    mid = n // 2
    median = sorted_pnl[mid] if n % 2 else (sorted_pnl[mid - 1] + sorted_pnl[mid]) / 2

    sharpe: Optional[float] = None
    if n >= 2:
        variance = sum((p - avg) ** 2 for p in pnl_list) / (n - 1)
        std = math.sqrt(variance)
        sharpe = avg / std if std > 0 else None

    exit_counts = Counter(t["exit_type"].value for t in trades)

    return {
        "n_trades": n,
        "win_rate": len(winning) / n,
        "avg_pnl_pct": avg,
        "median_pnl_pct": median,
        "total_pnl_pct": total,
        "sharpe": sharpe,
        "exit_distribution": dict(exit_counts),
    }
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_metrics.py -v
```
Expected: All tests `PASSED`

- [ ] **Step 5: Commit**

```bash
git add src/metrics.py tests/test_metrics.py
git commit -m "feat: add metrics — win rate, avg/median pnl, total pnl, Sharpe, exit distribution"
```

---

### Task 5: Gamma API Client

**Files:**
- Create: `src/gamma.py`
- Create: `tests/test_backtest.py`

> **Important:** The Gamma API response structure must be verified before use. Run this first:
> ```bash
> curl "https://gamma-api.polymarket.com/markets?q=btc-updown-5m&limit=3" | python -m json.tool | head -80
> ```
> Check the actual field names (e.g. `conditionId` vs `condition_id`, `clobTokenIds` vs `clob_token_ids`, `outcomePrices` vs `outcome_prices`) and adjust `parse_market()` if needed.

- [ ] **Step 1: Write failing test**

```python
# tests/test_backtest.py
from src.gamma import parse_market

def test_parse_market_extracts_fields():
    raw = {
        "conditionId": "0xabc123",
        "slug": "btc-updown-5m-1777977900",
        "clobTokenIds": ["token_up_id", "token_down_id"],
        "startDate": "2026-05-05T18:45:00Z",
        "endDate": "2026-05-05T18:50:00Z",
        "closed": True,
        "outcomePrices": ["1", "0"],
    }
    m = parse_market(raw)
    assert m["condition_id"] == "0xabc123"
    assert m["token_up"] == "token_up_id"
    assert m["token_down"] == "token_down_id"
    assert m["settlement_up_wins"] is True

def test_parse_market_down_wins():
    raw = {
        "conditionId": "0xdef",
        "slug": "btc-updown-5m-1777977900",
        "clobTokenIds": ["token_up_id", "token_down_id"],
        "startDate": "2026-05-05T18:45:00Z",
        "endDate": "2026-05-05T18:50:00Z",
        "closed": True,
        "outcomePrices": ["0", "1"],
    }
    m = parse_market(raw)
    assert m["settlement_up_wins"] is False

def test_parse_market_missing_tokens():
    raw = {"conditionId": "0x1", "slug": "btc-updown-5m-x", "clobTokenIds": []}
    m = parse_market(raw)
    assert m["token_up"] is None
    assert m["token_down"] is None
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_backtest.py -v
```
Expected: `ModuleNotFoundError`

- [ ] **Step 3: Implement src/gamma.py**

```python
import requests
from typing import Optional

GAMMA_API = "https://gamma-api.polymarket.com"
CLOB_API = "https://clob.polymarket.com"


def fetch_btc_5m_markets(limit: int = 200, closed: bool = True) -> list[dict]:
    """
    Search Gamma API for BTC Up/Down 5m markets.
    Returns raw dicts — pass each through parse_market() before use.

    If this returns 0 results, try adjusting the query:
      curl "https://gamma-api.polymarket.com/markets?q=btc+updown+5m&limit=5"
      curl "https://gamma-api.polymarket.com/markets?tag_slug=bitcoin&limit=5"
    """
    params = {
        "q": "btc updown 5m",
        "closed": str(closed).lower(),
        "limit": limit,
    }
    resp = requests.get(f"{GAMMA_API}/markets", params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    markets = data.get("markets", data) if isinstance(data, dict) else data
    return [
        m for m in markets
        if "btc-updown-5m" in m.get("slug", "").lower()
        or "btc-up-down-5m" in m.get("slug", "").lower()
    ]


def parse_market(raw: dict) -> dict:
    """
    Normalize raw Gamma API market dict to internal format.
    settlement_up_wins: True if YES/UP token settled at 1.00.

    Field name fallbacks handle both camelCase and snake_case API variants.
    outcomePrices[0] is assumed to correspond to the YES/UP token.
    """
    token_ids = (
        raw.get("clobTokenIds")
        or raw.get("clob_token_ids")
        or []
    )
    outcome_prices = (
        raw.get("outcomePrices")
        or raw.get("outcome_prices")
        or []
    )
    settlement_up_wins: Optional[bool] = None
    if outcome_prices:
        try:
            settlement_up_wins = float(outcome_prices[0]) >= 0.99
        except (ValueError, TypeError):
            pass

    return {
        "condition_id": raw.get("conditionId") or raw.get("condition_id"),
        "slug": raw.get("slug", ""),
        "token_up": token_ids[0] if len(token_ids) > 0 else None,
        "token_down": token_ids[1] if len(token_ids) > 1 else None,
        "start_date": raw.get("startDate") or raw.get("start_date"),
        "end_date": raw.get("endDate") or raw.get("end_date"),
        "closed": raw.get("closed", False),
        "settlement_up_wins": settlement_up_wins,
    }


def fetch_price_history(token_id: str, start_ts: int, end_ts: int) -> list[dict]:
    """
    Fetch per-tick price history for a token over a time window.
    Returns [{"t": unix_ts_int, "p": float}, ...] sorted ascending by time.

    Uses CLOB REST API (no auth needed for public price history).
    If this returns empty data, verify with:
      curl "https://clob.polymarket.com/prices-history?market=<token_id>&startTs=<>&endTs=<>&fidelity=1"
    """
    params = {
        "market": token_id,
        "startTs": start_ts,
        "endTs": end_ts,
        "fidelity": 1,
    }
    resp = requests.get(f"{CLOB_API}/prices-history", params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    history = data.get("history", data) if isinstance(data, dict) else data
    ticks = [{"t": int(item["t"]), "p": float(item["p"])} for item in history]
    return sorted(ticks, key=lambda x: x["t"])
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_backtest.py -v
```
Expected: All tests `PASSED`

- [ ] **Step 5: Commit**

```bash
git add src/gamma.py tests/test_backtest.py
git commit -m "feat: add Gamma API client for market discovery and price history"
```

---

### Task 6: Backtest Engine

**Files:**
- Create: `src/backtest.py`
- Modify: `tests/test_backtest.py`

- [ ] **Step 1: Write failing tests**

Add to `tests/test_backtest.py`:

```python
from unittest.mock import patch
from src.backtest import run_backtest, _parse_ts
from src.config import StrategyParams
from src.strategy import ExitType

def test_parse_ts_iso_format():
    ts = _parse_ts("2026-05-05T18:45:00Z")
    assert ts == 1746470700  # verify with: python -c "import datetime; print(int(datetime.datetime(2026,5,5,18,45,0,tzinfo=datetime.timezone.utc).timestamp()))"

def test_run_backtest_take_profit_with_mock():
    # UP token: price series 0.25, 0.19 (entry), 0.25, 0.29 (TP: 0.19*1.5=0.285, 0.29>=0.285)
    ticks_up = [{"t": i * 60, "p": p} for i, p in enumerate([0.25, 0.19, 0.25, 0.29])]
    # DOWN token: complement prices, entry never triggered (all > 0.20 threshold)
    ticks_down = [{"t": i * 60, "p": p} for i, p in enumerate([0.75, 0.81, 0.75, 0.71])]

    raw_markets = [{
        "conditionId": "0xabc",
        "slug": "btc-updown-5m-1000",
        "clobTokenIds": ["up_token", "down_token"],
        "startDate": "2026-01-01T00:00:00Z",
        "endDate": "2026-01-01T00:05:00Z",
        "closed": True,
        "outcomePrices": ["1", "0"],
    }]

    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=None)

    with patch("src.backtest.fetch_btc_5m_markets", return_value=raw_markets), \
         patch("src.backtest.fetch_price_history") as mock_hist:
        mock_hist.side_effect = lambda tid, *_: ticks_up if tid == "up_token" else ticks_down
        trades = run_backtest(params, market_limit=1)

    assert len(trades) == 1
    assert trades[0]["exit_type"] == ExitType.TAKE_PROFIT
    assert trades[0]["token_id"] == "up_token"

def test_run_backtest_no_entry_returns_empty():
    ticks = [{"t": i * 60, "p": 0.50} for i in range(5)]  # price never drops to threshold
    raw_markets = [{
        "conditionId": "0xabc",
        "slug": "btc-updown-5m-1000",
        "clobTokenIds": ["up_token", "down_token"],
        "startDate": "2026-01-01T00:00:00Z",
        "endDate": "2026-01-01T00:05:00Z",
        "closed": True,
        "outcomePrices": ["1", "0"],
    }]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=None)

    with patch("src.backtest.fetch_btc_5m_markets", return_value=raw_markets), \
         patch("src.backtest.fetch_price_history", return_value=ticks):
        trades = run_backtest(params, market_limit=1)

    assert trades == []
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_backtest.py -v
```
Expected: New tests fail with `ModuleNotFoundError`

- [ ] **Step 3: Implement src/backtest.py**

```python
import time
from datetime import datetime, timezone
from src.config import StrategyParams
from src.gamma import fetch_btc_5m_markets, parse_market, fetch_price_history
from src.strategy import simulate_trade


def _parse_ts(date_str: str) -> int:
    dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
    return int(dt.timestamp())


def run_backtest(params: StrategyParams, market_limit: int = 200) -> list[dict]:
    """
    Fetch historical BTC 5m markets and simulate the strategy on each token's price series.
    Returns a flat list of trade dicts (one per token per market where entry was triggered).
    Errors fetching individual markets are silently skipped.
    """
    raw_markets = fetch_btc_5m_markets(limit=market_limit, closed=True)
    trades = []

    for raw in raw_markets:
        market = parse_market(raw)

        if not market["token_up"] or not market["token_down"]:
            continue
        if market["settlement_up_wins"] is None:
            continue
        if not market["start_date"] or not market["end_date"]:
            continue

        try:
            start_ts = _parse_ts(market["start_date"])
            end_ts = _parse_ts(market["end_date"])
        except Exception:
            continue

        for token_id, token_wins in [
            (market["token_up"], market["settlement_up_wins"]),
            (market["token_down"], not market["settlement_up_wins"]),
        ]:
            try:
                ticks = fetch_price_history(token_id, start_ts, end_ts)
            except Exception:
                continue

            if len(ticks) < 2:
                continue

            trade = simulate_trade(ticks, params, settlement_win=token_wins)
            if trade is not None:
                trade["market_slug"] = market["slug"]
                trade["token_id"] = token_id
                trades.append(trade)

        time.sleep(0.05)  # gentle rate limiting

    return trades
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_backtest.py -v
```
Expected: All tests `PASSED`

- [ ] **Step 5: Commit**

```bash
git add src/backtest.py tests/test_backtest.py
git commit -m "feat: add backtesting engine — fetches markets, runs simulation, returns trade list"
```

---

### Task 7: Backtest CLI Script

**Files:**
- Create: `scripts/backtest.py`

- [ ] **Step 1: Create scripts/backtest.py**

```python
#!/usr/bin/env python3
"""
Run the mean-reversion backtest.

Usage:
  python scripts/backtest.py                         # full 60-combination grid, 200 markets each
  python scripts/backtest.py --markets 50            # limit to 50 markets per combination
  python scripts/backtest.py --threshold 0.20 --profit 0.50 --stoploss 0.30
  python scripts/backtest.py --threshold 0.15 --profit 0.75  # no stop loss
"""
import argparse
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import StrategyParams, PARAM_GRID
from src.backtest import run_backtest
from src.metrics import compute_metrics


def print_report(params: StrategyParams, metrics: dict) -> None:
    sl = f"{params.stop_loss_pct:.0%}" if params.stop_loss_pct else "None"
    print(f"\n{'='*65}")
    print(f"entry<={params.entry_threshold:.2f} | profit>={params.profit_target:.0%} | stoploss={sl}")
    if metrics["n_trades"] == 0:
        print("  (no trades triggered)")
        return
    d = metrics["exit_distribution"]
    sharpe_str = f"{metrics['sharpe']:.2f}" if metrics["sharpe"] is not None else "N/A"
    print(f"  Trades:     {metrics['n_trades']}")
    print(f"  Win rate:   {metrics['win_rate']:.1%}")
    print(f"  Avg PnL:    {metrics['avg_pnl_pct']:.1%}")
    print(f"  Median PnL: {metrics['median_pnl_pct']:.1%}")
    print(f"  Total PnL:  {metrics['total_pnl_pct']:.1%}")
    print(f"  Sharpe:     {sharpe_str}")
    print(f"  Exit types: TP={d.get('take_profit',0)}  SL={d.get('stop_loss',0)}  "
          f"WIN={d.get('resolution_win',0)}  LOSE={d.get('resolution_lose',0)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Polymarket BTC 5m mean-reversion backtest")
    parser.add_argument("--markets", type=int, default=200,
                        help="Max number of historical markets to fetch per parameter set")
    parser.add_argument("--threshold", type=float, default=None,
                        help="Single entry threshold (skip grid scan)")
    parser.add_argument("--profit", type=float, default=None)
    parser.add_argument("--stoploss", type=float, default=None)
    args = parser.parse_args()

    if args.threshold is not None:
        grid = [StrategyParams(
            entry_threshold=args.threshold,
            profit_target=args.profit if args.profit is not None else 0.50,
            stop_loss_pct=args.stoploss,
        )]
    else:
        grid = PARAM_GRID

    print(f"Running backtest: {len(grid)} parameter set(s), up to {args.markets} markets each.")

    for params in grid:
        trades = run_backtest(params, market_limit=args.markets)
        metrics = compute_metrics(trades)
        print_report(params, metrics)

    print(f"\nDone.")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify script runs without errors (no data needed)**

```bash
python scripts/backtest.py --help
```
Expected: Prints usage help.

- [ ] **Step 3: Smoke test against real API (requires internet)**

```bash
python scripts/backtest.py --markets 5 --threshold 0.20 --profit 0.50
```
Expected: Prints results or "(no trades triggered)". If you see a Gamma API error, inspect the raw response:
```bash
curl "https://gamma-api.polymarket.com/markets?q=btc+updown+5m&limit=3" | python -m json.tool
```
Then update `src/gamma.py:parse_market()` field names to match.

- [ ] **Step 4: Commit**

```bash
git add scripts/backtest.py
git commit -m "feat: add backtest CLI — single params or full 60-combination grid scan"
```

---

### Task 8: CLOB Client Factory

**Files:**
- Create: `src/client.py`

- [ ] **Step 1: Create src/client.py**

```python
import os
from dotenv import load_dotenv
from py_clob_client_v2 import ClobClient, ApiCreds

load_dotenv()

_HOST = os.environ.get("CLOB_API_URL", "https://clob.polymarket.com")
_CHAIN_ID = int(os.environ.get("CHAIN_ID", 137))


def build_public_client() -> ClobClient:
    """Unauthenticated client for reading prices and order books."""
    return ClobClient(host=_HOST, chain_id=_CHAIN_ID)


def build_trading_client() -> ClobClient:
    """
    Fully authenticated client for placing and cancelling orders.
    Requires PK, CLOB_API_KEY, CLOB_SECRET, CLOB_PASS_PHRASE in environment.
    """
    pk = os.environ["PK"]
    creds = ApiCreds(
        api_key=os.environ["CLOB_API_KEY"],
        api_secret=os.environ["CLOB_SECRET"],
        api_passphrase=os.environ["CLOB_PASS_PHRASE"],
    )
    return ClobClient(host=_HOST, chain_id=_CHAIN_ID, key=pk, creds=creds)


def derive_creds() -> None:
    """
    One-time helper: derive L2 API credentials from your wallet private key.
    Run once, then save the output to your .env file.
    Requires PK in environment.
    """
    pk = os.environ["PK"]
    client = ClobClient(host=_HOST, chain_id=_CHAIN_ID, key=pk)
    creds = client.create_or_derive_api_key()
    print(f"CLOB_API_KEY={creds.api_key}")
    print(f"CLOB_SECRET={creds.api_secret}")
    print(f"CLOB_PASS_PHRASE={creds.api_passphrase}")
```

- [ ] **Step 2: Verify import**

```bash
python -c "from src.client import build_public_client, build_trading_client; print('OK')"
```
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add src/client.py
git commit -m "feat: add CLOB client factory — public and authenticated variants"
```

---

### Task 9: Live Trading Loop

**Files:**
- Create: `src/trader.py`

- [ ] **Step 1: Create src/trader.py**

```python
import time
import logging
from datetime import datetime, timezone
from typing import Optional

from py_clob_client_v2 import (
    ClobClient, OrderArgs, OrderType, Side, PartialCreateOrderOptions
)
from src.client import build_trading_client, build_public_client
from src.config import StrategyParams
from src.strategy import check_entry, check_exit, ExitType
from src.gamma import fetch_btc_5m_markets, parse_market
from src.backtest import _parse_ts

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

TICK_SIZE = "0.01"
POLL_INTERVAL_SEC = 10


def _find_active_market() -> Optional[dict]:
    """Return currently active (open) BTC Up/Down 5m market, or None."""
    try:
        raw_markets = fetch_btc_5m_markets(limit=10, closed=False)
    except Exception as e:
        log.warning(f"Failed to fetch active markets: {e}")
        return None

    now = datetime.now(timezone.utc).timestamp()
    for raw in raw_markets:
        m = parse_market(raw)
        if not m["start_date"] or not m["end_date"]:
            continue
        try:
            if _parse_ts(m["start_date"]) <= now <= _parse_ts(m["end_date"]):
                return m
        except Exception:
            continue
    return None


def _get_midpoint(client: ClobClient, token_id: str) -> Optional[float]:
    try:
        result = client.get_midpoint(token_id)
        raw = result.get("mid") or result.get("price") or result.get("midpoint")
        return float(raw) if raw is not None else None
    except Exception as e:
        log.debug(f"Midpoint fetch failed for {token_id[:10]}...: {e}")
        return None


def _place_limit_order(
    client: ClobClient,
    token_id: str,
    side: Side,
    price: float,
    size_shares: float,
    label: str,
) -> Optional[str]:
    try:
        resp = client.create_and_post_order(
            order_args=OrderArgs(
                token_id=token_id,
                price=round(price, 2),
                side=side,
                size=round(size_shares, 2),
            ),
            options=PartialCreateOrderOptions(tick_size=TICK_SIZE),
            order_type=OrderType.GTC,
        )
        order_id = resp.get("orderID") or resp.get("order_id") or resp.get("id")
        action = "BUY" if side == Side.BUY else "SELL"
        log.info(
            f"{action:4s} {size_shares:.2f} shares [{label}] @ {price:.3f}  "
            f"cost=${price*size_shares:.2f}  order={order_id}"
        )
        return order_id
    except Exception as e:
        log.error(f"Order failed ({side} {token_id[:10]}...): {e}")
        return None


def run_trader(params: StrategyParams) -> None:
    """
    Continuous live trading loop.

    For each active BTC 5m window:
    - Polls UP and DOWN token prices every POLL_INTERVAL_SEC seconds
    - Enters when price <= params.entry_threshold (one position per token max)
    - Exits on take profit or stop loss via a new limit sell order
    - Clears state when the market window closes (settlement handled by Polymarket)
    """
    trading_client = build_trading_client()
    read_client = build_public_client()

    log.info(
        f"Live trader started | "
        f"entry<={params.entry_threshold} | "
        f"profit>={params.profit_target:.0%} | "
        f"stoploss={params.stop_loss_pct}"
    )

    # token_id → {"entry_price": float, "shares": float, "label": str}
    positions: dict[str, dict] = {}

    while True:
        market = _find_active_market()
        if not market:
            log.info("No active BTC 5m market. Retrying in 30s...")
            time.sleep(30)
            continue

        end_ts = _parse_ts(market["end_date"])
        tokens = [
            (market["token_up"],   "UP"),
            (market["token_down"], "DOWN"),
        ]
        log.info(f"Monitoring market: {market['slug']}")

        while True:
            now = datetime.now(timezone.utc).timestamp()
            if now >= end_ts:
                log.info(f"Market closed: {market['slug']}")
                positions.clear()
                break

            for token_id, label in tokens:
                if token_id is None:
                    continue

                price = _get_midpoint(read_client, token_id)
                if price is None:
                    continue

                if token_id not in positions:
                    if check_entry(price, params.entry_threshold):
                        shares = round(params.position_size_usdc / price, 2)
                        order_id = _place_limit_order(
                            trading_client, token_id, Side.BUY, price, shares, label
                        )
                        if order_id:
                            positions[token_id] = {
                                "entry_price": price,
                                "shares": shares,
                                "label": label,
                            }
                else:
                    pos = positions[token_id]
                    exit_type = check_exit(
                        pos["entry_price"], price,
                        params.profit_target, params.stop_loss_pct,
                    )
                    if exit_type in (ExitType.TAKE_PROFIT, ExitType.STOP_LOSS):
                        _place_limit_order(
                            trading_client, token_id, Side.SELL,
                            price, pos["shares"], pos["label"]
                        )
                        pnl = (price - pos["entry_price"]) / pos["entry_price"]
                        log.info(
                            f"CLOSE {pos['label']:4s} | {exit_type.value:12s} "
                            f"@ {price:.3f}  pnl={pnl:+.1%}"
                        )
                        del positions[token_id]

            time.sleep(POLL_INTERVAL_SEC)
```

- [ ] **Step 2: Verify import**

```bash
python -c "from src.trader import run_trader; print('OK')"
```
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add src/trader.py
git commit -m "feat: add live trading loop — entry/exit order management with polling"
```

---

### Task 10: Live Trader CLI Script

**Files:**
- Create: `scripts/trade.py`

- [ ] **Step 1: Create scripts/trade.py**

```python
#!/usr/bin/env python3
"""
Run the live mean-reversion trader.

Requires a .env file with PK, CLOB_API_KEY, CLOB_SECRET, CLOB_PASS_PHRASE.
To generate API credentials from your private key:
  python -c "from src.client import derive_creds; derive_creds()"

Usage:
  python scripts/trade.py                              # default params
  python scripts/trade.py --threshold 0.20 --profit 0.50 --stoploss 0.30
  python scripts/trade.py --threshold 0.15 --profit 0.75 --size 50
"""
import argparse
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import StrategyParams
from src.trader import run_trader


def main() -> None:
    parser = argparse.ArgumentParser(description="Polymarket BTC 5m mean-reversion live trader")
    parser.add_argument("--threshold", type=float, default=0.20,
                        help="Entry price threshold (default: 0.20)")
    parser.add_argument("--profit", type=float, default=0.50,
                        help="Take-profit fraction, e.g. 0.50 = 50%% (default: 0.50)")
    parser.add_argument("--stoploss", type=float, default=None,
                        help="Stop-loss fraction, e.g. 0.30 = 30%% (default: None)")
    parser.add_argument("--size", type=float, default=100.0,
                        help="Position size in USDC per trade (default: 100)")
    args = parser.parse_args()

    params = StrategyParams(
        entry_threshold=args.threshold,
        profit_target=args.profit,
        stop_loss_pct=args.stoploss,
        position_size_usdc=args.size,
    )
    print(f"Starting live trader: {params}")
    run_trader(params)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify help output**

```bash
python scripts/trade.py --help
```
Expected: Prints usage without errors.

- [ ] **Step 3: Commit**

```bash
git add scripts/trade.py
git commit -m "feat: add live trader CLI with configurable params"
```

---

### Task 11: Full Test Suite Verification

- [ ] **Step 1: Run all unit tests**

```bash
pytest tests/ -v
```
Expected: All tests pass. There should be at least 20 tests across the three test files.

- [ ] **Step 2: Verify Gamma API response format**

```bash
curl "https://gamma-api.polymarket.com/markets?q=btc+updown+5m&limit=3&closed=true" | python -m json.tool | head -60
```
Check that `conditionId`, `clobTokenIds`, `outcomePrices`, `startDate`, `endDate` field names match what's in `src/gamma.py:parse_market()`. If any differ, update the fallback lookups in `parse_market()`.

- [ ] **Step 3: Smoke-test backtest against live API**

```bash
python scripts/backtest.py --markets 10 --threshold 0.20 --profit 0.50
```
Expected: Prints metrics table. If "(no trades triggered)" for all markets, lower the threshold:
```bash
python scripts/backtest.py --markets 10 --threshold 0.30 --profit 0.30
```

- [ ] **Step 4: Run full parameter grid backtest (takes 5–15 min depending on data)**

```bash
python scripts/backtest.py --markets 100
```
Expected: Prints results for all 60 combinations. Look for combinations with positive Sharpe and avg_pnl > 0.

---

## Self-Review Against Spec

| Spec Requirement | Task | Implementation |
|---|---|---|
| Entry: `price(token_x) <= entry_threshold` | Task 3 | `strategy.py:check_entry` |
| Exit case 1: take profit | Task 3 | `strategy.py:check_exit` → `ExitType.TAKE_PROFIT` |
| Exit case 2: stop loss | Task 3 | `strategy.py:check_exit` → `ExitType.STOP_LOSS` |
| Exit case 3: resolution win/lose | Task 3 | `strategy.py:simulate_trade` |
| entry_threshold grid: 0.10–0.30 | Task 2 | `config.py:PARAM_GRID` |
| profit_target grid: 30%–100% | Task 2 | `config.py:PARAM_GRID` |
| stop_loss_pct grid: None/30%/50% | Task 2 | `config.py:PARAM_GRID` |
| Win rate metric | Task 4 | `metrics.py:compute_metrics` |
| Avg/median pnl% | Task 4 | `metrics.py:compute_metrics` |
| Exit type distribution | Task 4 | `metrics.py:compute_metrics` |
| Total pnl% | Task 4 | `metrics.py:compute_metrics` |
| Sharpe ratio | Task 4 | `metrics.py:compute_metrics` |
| Historical data via CLOB API | Task 5 | `gamma.py:fetch_price_history` |
| Market discovery via Gamma API | Task 5 | `gamma.py:fetch_btc_5m_markets` |
| Live trading bot | Task 9 | `trader.py:run_trader` |
| Log output matching spec format | Task 9 | `_place_limit_order` log lines |
| py-clob-client-v2 SDK | Task 8, 9 | `client.py`, `trader.py` |
