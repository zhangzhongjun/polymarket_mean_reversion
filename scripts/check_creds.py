#!/usr/bin/env python3
"""Verify .env credentials and on-chain deposit wallet pUSD balance."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests
from dotenv import load_dotenv
from py_clob_client_v2 import AssetType, BalanceAllowanceParams, SignatureTypeV2
from src.client import build_trading_client

load_dotenv()

PUSD = "0xC011a7E12a19f7B1f670d46F03B03f3342E82DFB"
POLYGON_RPC = "https://polygon-bor-rpc.publicnode.com"
CLOB_CONTRACTS = {
    "exchange_v2":      "0xE111180000d2663C0091e4f400237545B87B996B",
    "neg_risk_v2":      "0xe2222d279d744050d28e00520010520000310F59",
    "neg_risk_adapter": "0xd91E80cF2E7be2e162c6513ceD06f1dD0dA35296",
}


def _call(to: str, data: str) -> str:
    resp = requests.post(POLYGON_RPC, json={
        "jsonrpc": "2.0", "method": "eth_call",
        "params": [{"to": to, "data": data}, "latest"], "id": 1,
    }, timeout=10)
    return resp.json()["result"]


def _balance_of(token: str, address: str) -> float:
    addr = address.lower().replace("0x", "")
    data = "0x70a08231" + addr.zfill(64)
    return int(_call(token, data), 16) / 1e6


def _allowance(token: str, owner: str, spender: str) -> float:
    o = owner.lower().replace("0x", "").zfill(64)
    s = spender.lower().replace("0x", "").zfill(64)
    data = "0xdd62ed3e" + o + s
    raw = int(_call(token, data), 16)
    return raw / 1e6 if raw < 10**30 else float("inf")


def main():
    # --- CLOB API credentials ---
    print("=== CLOB API credentials ===")
    try:
        c = build_trading_client()
        keys = c.get_api_keys()
        print(f"  API key:        {keys['apiKeys'][0]}")
        print(f"  EOA address:    {c.get_address()}")
        print(f"  signature_type: {c.builder.signature_type} (POLY_1271)")
        deposit_wallet = c.builder.funder
        print(f"  deposit wallet: {deposit_wallet}")
        print("  Credentials:    OK")
    except Exception as e:
        print(f"  ERROR: {e}")
        sys.exit(1)

    # --- On-chain pUSD balance & allowances ---
    print(f"\n=== On-chain pUSD state for deposit wallet ===")
    try:
        balance = _balance_of(PUSD, deposit_wallet)
        print(f"  pUSD balance: {balance:.6f}")
        for label, spender in CLOB_CONTRACTS.items():
            allowance = _allowance(PUSD, deposit_wallet, spender)
            status = "unlimited ✓" if allowance == float("inf") else f"{allowance:.2f} ✗ (run: make setup-wallet)"
            print(f"  allowance → {label}: {status}")
    except Exception as e:
        print(f"  ERROR querying chain: {e}")

    # --- CLOB API balance sync ---
    print(f"\n=== CLOB API balance (POLY_1271) ===")
    try:
        bal = c.get_balance_allowance(
            BalanceAllowanceParams(
                asset_type=AssetType.COLLATERAL,
                signature_type=SignatureTypeV2.POLY_1271,
            )
        )
        print(f"  {bal}")
    except Exception as e:
        print(f"  ERROR: {e}")

    print("\nDone.")


if __name__ == "__main__":
    main()
