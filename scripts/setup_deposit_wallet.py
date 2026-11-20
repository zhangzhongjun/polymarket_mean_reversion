#!/usr/bin/env python3
"""
One-time setup: verify deposit wallet and sync balance allowance with CLOB API.

If the wallet is already deployed and funded (e.g. existing proxy wallet),
only the CLOB balance sync step is needed.
"""
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests
from dotenv import load_dotenv
load_dotenv()

from py_clob_client_v2 import AssetType, BalanceAllowanceParams, SignatureTypeV2
from src.client import build_trading_client

PUSD = "0xC011a7E12a19f7B1f670d46F03B03f3342E82DFB"
POLYGON_RPC = "https://polygon-bor-rpc.publicnode.com"
CLOB_CONTRACTS = {
    "exchange_v2":      "0xE111180000d2663C0091e4f400237545B87B996B",
    "neg_risk_v2":      "0xe2222d279d744050d28e00520010520000310F59",
    "neg_risk_adapter": "0xd91E80cF2E7be2e162c6513ceD06f1dD0dA35296",
}


def _rpc(to, data):
    r = requests.post(POLYGON_RPC, json={
        "jsonrpc": "2.0", "method": "eth_call",
        "params": [{"to": to, "data": data}, "latest"], "id": 1,
    }, timeout=10)
    return r.json()["result"]


def _balance_of(token, address):
    addr = address.lower().replace("0x", "").zfill(64)
    return int(_rpc(token, "0x70a08231" + addr), 16) / 1e6


def _allowance(token, owner, spender):
    o = owner.lower().replace("0x", "").zfill(64)
    s = spender.lower().replace("0x", "").zfill(64)
    raw = int(_rpc(token, "0xdd62ed3e" + o + s), 16)
    return float("inf") if raw > 10**30 else raw / 1e6


def main():
    deposit_wallet = os.environ.get("DEPOSIT_WALLET")
    if not deposit_wallet:
        # Try to derive it via relayer if builder creds are available
        try:
            from src.client import build_relayer_client
            relayer = build_relayer_client()
            deposit_wallet = relayer.get_expected_deposit_wallet()
            print(f"Derived deposit wallet: {deposit_wallet}")
            print(f"Add to .env: DEPOSIT_WALLET={deposit_wallet}")
        except Exception as e:
            print(f"ERROR: DEPOSIT_WALLET not set and cannot derive: {e}")
            sys.exit(1)

    print(f"Deposit wallet: {deposit_wallet}")

    # --- Check on-chain state ---
    print("\n=== On-chain state ===")
    balance = _balance_of(PUSD, deposit_wallet)
    print(f"  pUSD balance: {balance:.6f}")
    all_approved = True
    for label, spender in CLOB_CONTRACTS.items():
        a = _allowance(PUSD, deposit_wallet, spender)
        status = "unlimited ✓" if a == float("inf") else f"{a:.2f} ✗"
        if a != float("inf"):
            all_approved = False
        print(f"  allowance → {label}: {status}")

    if not all_approved:
        print("\nWARNING: Some allowances are not set.")
        print("If you have builder/relayer credentials, run the full setup with:")
        print("  venv/bin/python scripts/setup_deposit_wallet_full.py")

    # --- Sync with CLOB API ---
    print("\n=== Syncing balance with CLOB API (POLY_1271) ===")
    clob = build_trading_client()
    clob.update_balance_allowance(
        BalanceAllowanceParams(
            asset_type=AssetType.COLLATERAL,
            signature_type=SignatureTypeV2.POLY_1271,
        )
    )
    bal = clob.get_balance_allowance(
        BalanceAllowanceParams(
            asset_type=AssetType.COLLATERAL,
            signature_type=SignatureTypeV2.POLY_1271,
        )
    )
    print(f"  CLOB balance: {bal}")
    print("\nDone.")


if __name__ == "__main__":
    main()
