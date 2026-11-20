"""
Create a CLOB API key bound to a Polymarket Deposit Wallet (ERC-1271 / POLY_1271).

Why this is needed
------------------
The CLOB server validates that the `signer` field in every order equals the address
associated with the API key (the `owner` field in the order payload).

When using signature_type=POLY_1271 the order's `signer` is the deposit wallet address
(not the EOA). Therefore the API key must also be registered under the deposit wallet
address, not under the EOA address.

How it works
------------
Normal `create_api_key()` sets POLY_ADDRESS = EOA address.
Here we set POLY_ADDRESS = deposit wallet address and sign the ClobAuth struct with the
EOA private key.  The server verifies by calling `isValidSignature()` on the deposit
wallet contract (ERC-1271), which accepts signatures from the wallet's EOA owner.

Prerequisites
-------------
1. Deposit wallet deployed (via py-builder-relayer-client).
2. pUSD sent to the deposit wallet (NOT to the EOA).
3. Token approvals granted FROM the deposit wallet (via relayer).

Environment variables
---------------------
Required:
  PK              EOA private key (owner of the deposit wallet)
  DEPOSIT_WALLET  Deployed deposit wallet address

Optional:
  CHAIN_ID        137 (mainnet) or 80002 (amoy testnet, default: 80002)
  CLOB_API_URL    defaults to https://clob.polymarket.com
"""

import os
import logging
from datetime import datetime

from dotenv import load_dotenv
from eth_utils import keccak
from py_order_utils.utils import prepend_zx

from py_clob_client_v2 import (
    ApiCreds,
    AssetType,
    BalanceAllowanceParams,
    ClobClient,
    OrderArgs,
    OrderType,
    PartialCreateOrderOptions,
    Side,
    SignatureTypeV2,
)
from py_clob_client_v2.endpoints import CREATE_API_KEY
from py_clob_client_v2.http_helpers.helpers import post
from py_clob_client_v2.signing.eip712 import get_clob_auth_domain
from py_clob_client_v2.signing.model import ClobAuth
from py_clob_client_v2.signer import Signer

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


def create_api_key_for_deposit_wallet(
    eoa_private_key: str,
    deposit_wallet: str,
    chain_id: int,
    host: str,
    nonce: int = 0,
) -> ApiCreds:
    """
    Register a CLOB API key bound to a deposit wallet address.

    The POLY_ADDRESS header is set to the deposit wallet (not the EOA).
    The ClobAuth message is signed by the EOA private key; the CLOB server
    verifies the signature via the deposit wallet's isValidSignature() (ERC-1271).
    """
    signer = Signer(eoa_private_key, chain_id)
    ts = int(datetime.now().timestamp())

    clob_auth_msg = ClobAuth(
        address=deposit_wallet,
        timestamp=str(ts),
        nonce=nonce,
        message="This message attests that I control the given wallet",
    )
    domain = get_clob_auth_domain(chain_id)
    struct_hash = prepend_zx(keccak(clob_auth_msg.signable_bytes(domain)).hex())
    signature = prepend_zx(signer.sign(struct_hash))

    headers = {
        "POLY_ADDRESS": deposit_wallet,
        "POLY_SIGNATURE": signature,
        "POLY_TIMESTAMP": str(ts),
        "POLY_NONCE": str(nonce),
    }

    log.info("Registering API key for deposit wallet %s", deposit_wallet)
    resp = post(f"{host}{CREATE_API_KEY}", headers=headers)
    creds = ApiCreds(
        api_key=resp["apiKey"],
        api_secret=resp["secret"],
        api_passphrase=resp["passphrase"],
    )
    log.info("API key created: %s", creds.api_key)
    return creds


def build_client(
    eoa_private_key: str,
    deposit_wallet: str,
    creds: ApiCreds,
    chain_id: int,
    host: str,
) -> ClobClient:
    """Build a ClobClient configured for POLY_1271 deposit wallet trading."""
    return ClobClient(
        host=host,
        chain_id=chain_id,
        key=eoa_private_key,
        creds=creds,
        signature_type=SignatureTypeV2.POLY_1271,
        funder=deposit_wallet,
    )


def sync_balance(client: ClobClient, token_id: str) -> None:
    """Push on-chain balances into the CLOB. Required before every order cycle."""
    client.update_balance_allowance(
        BalanceAllowanceParams(asset_type=AssetType.COLLATERAL)
    )
    client.update_balance_allowance(
        BalanceAllowanceParams(asset_type=AssetType.CONDITIONAL, token_id=token_id)
    )
    log.info("Balance synced")


def main():
    eoa_pk = os.environ["PRIVATE_KEY"]
    deposit_wallet = os.environ["DEPOSIT_WALLET"]
    chain_id = int(os.environ.get("CHAIN_ID", 80002))
    host = os.environ.get("CLOB_API_URL", "https://clob.polymarket.com")

    # Step 1: register API key under the deposit wallet address
    creds = create_api_key_for_deposit_wallet(
        eoa_private_key=eoa_pk,
        deposit_wallet=deposit_wallet,
        chain_id=chain_id,
        host=host,
    )
    print("\n=== Save these credentials ===")
    print(f"CLOB_API_KEY={creds.api_key}")
    print(f"CLOB_SECRET={creds.api_secret}")
    print(f"CLOB_PASS_PHRASE={creds.api_passphrase}")
    print("==============================\n")

    # Step 2: build client with POLY_1271
    # order.maker == order.signer == deposit_wallet == API key address  ✓
    client = build_client(eoa_pk, deposit_wallet, creds, chain_id, host)

    # Step 3: sync on-chain balance before placing orders
    token_id = os.environ.get(
        "TOKEN_ID",
        "71321045679252212594626385532706912750332728571942532289631379312455583992563",
    )
    sync_balance(client, token_id)

    # Step 4: place a GTC limit buy order
    resp = client.create_and_post_order(
        order_args=OrderArgs(
            token_id=token_id,
            price=0.5,
            size=10,
            side=Side.BUY,
        ),
        options=PartialCreateOrderOptions(tick_size="0.01"),
        order_type=OrderType.GTC,
    )
    log.info("Order response: %s", resp)


if __name__ == "__main__":
    main()
