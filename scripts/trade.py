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
