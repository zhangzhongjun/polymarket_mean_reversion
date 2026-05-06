#!/usr/bin/env python3
"""
Run the mean-reversion backtest.

Usage:
  python scripts/backtest.py                         # full 60-combination grid, 200 markets each
  python scripts/backtest.py --markets 50            # limit to 50 markets per combination
  python scripts/backtest.py --threshold 0.20 --profit 0.50 --stoploss 0.30
  python scripts/backtest.py --threshold 0.15 --profit 0.75  # no stop loss
  python scripts/backtest.py --days 3               # look back 3 days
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
    parser.add_argument("--days", type=int, default=7,
                        help="Number of days back to look for historical markets (default: 7)")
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

    print(f"Running backtest: {len(grid)} parameter set(s), up to {args.markets} markets each, {args.days} days back.")

    for params in grid:
        trades = run_backtest(params, market_limit=args.markets, days_back=args.days)
        metrics = compute_metrics(trades)
        print_report(params, metrics)

    print(f"\nDone.")


if __name__ == "__main__":
    main()
