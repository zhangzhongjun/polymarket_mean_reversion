#!/usr/bin/env python3
"""
Run the live mean-reversion trader.

Requires a .env file with PRIVATE_KEY, CLOB_API_KEY, CLOB_SECRET, CLOB_PASS_PHRASE.
To generate API credentials from your private key:
  python -c "from src.client import derive_creds; derive_creds()"

Usage:
  python scripts/trade.py --dry-run                   # paper trade, no real orders
  python scripts/trade.py                              # live trading (real orders)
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
    parser.add_argument("--max-trades", type=int, default=None,
                        help="Max entries per 5m window, e.g. 1 = only one side (default: unlimited)")
    parser.add_argument("--min-entry-secs", type=int, default=0,
                        help="Skip entry if fewer than N seconds remain in window (default: 0)")
    parser.add_argument("--min-exit-secs", type=int, default=0,
                        help="Skip TP/SL exit if fewer than N seconds remain, hold to settlement (default: 0)")
    parser.add_argument("--market-order", action="store_true",
                        help="Use FOK market orders instead of GTC limit orders")
    parser.add_argument("--dry-run", action="store_true",
                        help="Paper trade: use real prices but place no real orders")
    parser.add_argument("--verbose", action="store_true",
                        help="Show per-tick price logs (DEBUG level)")
    args = parser.parse_args()

    import logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s %(levelname)-8s %(message)s",
        datefmt="%H:%M:%S",
    )
    for noisy in ("httpx", "httpcore", "hpack", "h2"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    params = StrategyParams(
        entry_threshold=args.threshold,
        profit_target=args.profit,
        stop_loss_pct=args.stoploss,
        position_size_usdc=args.size,
        max_trades_per_window=args.max_trades,
        min_entry_secs=args.min_entry_secs,
        min_exit_secs=args.min_exit_secs,
        use_market_order=args.market_order,
    )
    run_trader(params, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
