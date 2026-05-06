#!/usr/bin/env python3
"""
Run the mean-reversion backtest.

Usage:
  python scripts/backtest.py                         # full 60-combination grid, 200 markets each
  python scripts/backtest.py --markets 50            # limit to 50 markets per combination
  python scripts/backtest.py --threshold 0.20 --profit 0.50 --stoploss 0.30
  python scripts/backtest.py --threshold 0.15 --profit 0.75  # no stop loss
  python scripts/backtest.py --days 3               # look back 3 days
  python scripts/backtest.py --verbose              # show per-market debug logs + trade list
"""
import argparse
import logging
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import StrategyParams, PARAM_GRID
from src.backtest import run_backtest
from src.metrics import compute_metrics

W = 65  # report width


def print_report(params: StrategyParams, metrics: dict, trades: list[dict], verbose: bool) -> None:
    sl = f"{params.stop_loss_pct:.0%}" if params.stop_loss_pct else "None"
    print(f"\n{'='*W}")
    print(f"entry<={params.entry_threshold:.2f} | profit>={params.profit_target:.0%} | stoploss={sl}")

    if metrics["n_trades"] == 0:
        print("  (no trades triggered — price never reached the entry threshold)")
        return

    d = metrics["exit_distribution"]
    n_tp   = d.get("take_profit", 0)
    n_sl   = d.get("stop_loss", 0)
    n_win  = d.get("resolution_win", 0)
    n_lose = d.get("resolution_lose", 0)
    sharpe_str = f"{metrics['sharpe']:.2f}" if metrics["sharpe"] is not None else "N/A (std=0)"

    print(f"  Trades:     {metrics['n_trades']}")
    print(f"  Win rate:   {metrics['win_rate']:.1%}")
    print(f"  Avg PnL:    {metrics['avg_pnl_pct']:.1%}  (per-trade mean)")
    print(f"  Median PnL: {metrics['median_pnl_pct']:.1%}  (middle value, less sensitive to outliers)")
    print(f"  Total PnL:  {metrics['total_pnl_pct']:.1%}  (sum of all trade PnL%)")
    print(f"  Sharpe:     {sharpe_str}  (avg/std of per-trade PnL%)")
    print(f"  Exit types: TP={n_tp}  SL={n_sl}  WIN={n_win}  LOSE={n_lose}")

    # Exit type breakdown explanation
    total = metrics["n_trades"]
    parts = []
    if n_tp:
        parts.append(f"{n_tp/total:.0%} hit take-profit early")
    if n_sl:
        parts.append(f"{n_sl/total:.0%} stopped out early")
    if n_win:
        parts.append(f"{n_win/total:.0%} held to settlement and won")
    if n_lose:
        parts.append(f"{n_lose/total:.0%} held to settlement and lost")
    if parts:
        print(f"             → {', '.join(parts)}")

    if verbose and trades:
        print(f"\n  {'Slug':<38} {'Token':<5} {'Entry':>6} {'Exit':>6} {'PnL%':>7}  Type")
        print(f"  {'-'*38} {'-'*5} {'-'*6} {'-'*6} {'-'*7}  {'-'*14}")
        for t in trades:
            label = t.get("token_label", "?")
            print(
                f"  {t['market_slug']:<38} {label:<5} "
                f"{t['entry_price']:>6.3f} {t['exit_price']:>6.3f} "
                f"{t['pnl_pct']:>+7.1%}  {t['exit_type'].value}"
            )


def print_legend() -> None:
    print(f"\n{'─'*W}")
    print("LEGEND")
    print("  entry<=X      Buy when token price ≤ X  (1.00 = 100% chance of winning)")
    print("  profit>=Y%    Sell when price rises Y% above entry (take-profit)")
    print("  stoploss=Z%   Sell when price falls Z% below entry (stop-loss, None = disabled)")
    print("  Win rate      % of trades with positive PnL")
    print("  Avg/Median PnL  Per-trade return as % of entry price")
    print("  Total PnL     Sum of all per-trade PnL% (not dollar-weighted)")
    print("  Sharpe        avg_pnl / std_pnl — higher = more consistent returns")
    print("  TP            Exited early via take-profit")
    print("  SL            Exited early via stop-loss")
    print("  WIN           Held to settlement, token resolved to 1.00 (+X%)")
    print("  LOSE          Held to settlement, token resolved to 0.00 (−100%)")


def print_best(results: list[tuple]) -> None:
    """Print the top-3 parameter sets by Sharpe, then by avg PnL."""
    tradeable = [(p, m, t) for p, m, t in results if m["n_trades"] >= 5]
    if not tradeable:
        return

    by_sharpe = sorted(
        [(p, m, t) for p, m, t in tradeable if m["sharpe"] is not None],
        key=lambda x: x[1]["sharpe"],
        reverse=True,
    )
    by_avg = sorted(tradeable, key=lambda x: x[1]["avg_pnl_pct"], reverse=True)

    print(f"\n{'='*W}")
    print("TOP RESULTS (≥5 trades)")

    if by_sharpe:
        print("\n  By Sharpe ratio:")
        for rank, (p, m, _) in enumerate(by_sharpe[:3], 1):
            sl = f"{p.stop_loss_pct:.0%}" if p.stop_loss_pct else "None"
            print(
                f"  #{rank}  entry<={p.entry_threshold:.2f} profit>={p.profit_target:.0%} "
                f"sl={sl}  sharpe={m['sharpe']:.2f}  "
                f"winrate={m['win_rate']:.0%}  trades={m['n_trades']}"
            )

    if by_avg:
        print("\n  By average PnL%:")
        for rank, (p, m, _) in enumerate(by_avg[:3], 1):
            sl = f"{p.stop_loss_pct:.0%}" if p.stop_loss_pct else "None"
            print(
                f"  #{rank}  entry<={p.entry_threshold:.2f} profit>={p.profit_target:.0%} "
                f"sl={sl}  avg_pnl={m['avg_pnl_pct']:+.1%}  "
                f"winrate={m['win_rate']:.0%}  trades={m['n_trades']}"
            )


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
    parser.add_argument("--max-trades", type=int, default=None,
                        help="Max entries per 5m window, e.g. 1 = only first token to trigger (default: unlimited)")
    parser.add_argument("--min-entry-secs", type=int, default=0,
                        help="Skip entry if fewer than N seconds remain in window (default: 0)")
    parser.add_argument("--min-exit-secs", type=int, default=0,
                        help="Skip TP/SL exit if fewer than N seconds remain, hold to settlement (default: 0)")
    parser.add_argument("--verbose", action="store_true",
                        help="Show per-market debug logs and individual trade table")
    args = parser.parse_args()

    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s %(levelname)-8s %(message)s",
        datefmt="%H:%M:%S",
    )
    # Silence noisy SDK / HTTP internals
    for noisy in ("httpx", "httpcore", "urllib3", "requests", "hpack", "h2"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    if args.threshold is not None:
        grid = [StrategyParams(
            entry_threshold=args.threshold,
            profit_target=args.profit if args.profit is not None else 0.50,
            stop_loss_pct=args.stoploss,
            max_trades_per_window=args.max_trades,
            min_entry_secs=args.min_entry_secs,
            min_exit_secs=args.min_exit_secs,
        )]
    else:
        grid = [
            StrategyParams(
                entry_threshold=p.entry_threshold,
                profit_target=p.profit_target,
                stop_loss_pct=p.stop_loss_pct,
                max_trades_per_window=args.max_trades,
                min_entry_secs=args.min_entry_secs,
                min_exit_secs=args.min_exit_secs,
            )
            for p in PARAM_GRID
        ]

    print(f"Running backtest: {len(grid)} parameter set(s), "
          f"up to {args.markets} markets each, {args.days} days back.")

    results = []
    for params in grid:
        trades = run_backtest(params, market_limit=args.markets, days_back=args.days)
        metrics = compute_metrics(trades)
        print_report(params, metrics, trades, verbose=args.verbose)
        results.append((params, metrics, trades))

    if len(grid) > 1:
        print_best(results)

    print_legend()
    print(f"\n{'─'*W}")
    print("Done.")


if __name__ == "__main__":
    main()
