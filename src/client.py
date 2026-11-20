import os
from dotenv import load_dotenv
from py_clob_client_v2 import ClobClient, SignatureTypeV2
from py_clob_client_v2.clob_types import ApiCreds
from py_builder_relayer_client.client import RelayClient
from py_builder_signing_sdk.config import BuilderApiKeyCreds, BuilderConfig

load_dotenv()

_HOST = os.environ.get("CLOB_API_URL", "https://clob.polymarket.com")
_CHAIN_ID = int(os.environ.get("CHAIN_ID", 137))
_RELAYER_URL = os.environ.get("RELAYER_URL", "https://relayer-v2.polymarket.com/")


def build_public_client() -> ClobClient:
    """Unauthenticated client for reading prices and order books."""
    return ClobClient(host=_HOST, chain_id=_CHAIN_ID)


def build_trading_client() -> ClobClient:
    """
    Authenticated CLOB client for placing orders via deposit wallet (POLY_1271).
    Requires PRIVATE_KEY, CLOB_API_KEY, CLOB_SECRET, CLOB_PASS_PHRASE, DEPOSIT_WALLET in environment.
    """
    pk = os.environ["PRIVATE_KEY"]
    
    temp_client = ClobClient(
        host=_HOST,
        chain_id=_CHAIN_ID,
        key=os.environ["PRIVATE_KEY"],
    )
    api_creds = temp_client.create_or_derive_api_key()

    deposit_wallet = os.environ["DEPOSIT_WALLET"]
    return ClobClient(
        host=_HOST,
        chain_id=_CHAIN_ID,
        key=pk,
        creds=api_creds,
        signature_type=SignatureTypeV2.POLY_1271,
        funder=deposit_wallet,
    )


def build_relayer_client() -> RelayClient:
    """
    Relayer client for deploying and managing the deposit wallet.
    Requires PRIVATE_KEY, BUILDER_API_KEY, BUILDER_SECRET, BUILDER_PASS_PHRASE in environment.
    """
    builder_config = BuilderConfig(
        local_builder_creds=BuilderApiKeyCreds(
            key=os.environ["BUILDER_API_KEY"],
            secret=os.environ["BUILDER_SECRET"],
            passphrase=os.environ["BUILDER_PASS_PHRASE"],
        )
    )
    return RelayClient(
        _RELAYER_URL,
        _CHAIN_ID,
        os.environ["PRIVATE_KEY"],
        builder_config,
    )


def derive_creds() -> None:
    """
    One-time helper: derive L2 API credentials in POLY_1271 context (deposit wallet).
    Run once, then save the output to your .env file.
    Requires PRIVATE_KEY, DEPOSIT_WALLET in environment.
    """
    client = ClobClient(
        host=_HOST,
        chain_id=_CHAIN_ID,
        key=os.environ["PRIVATE_KEY"],
    )
    creds = client.create_or_derive_api_key()
    print(f"CLOB_API_KEY={creds.api_key}")
    print(f"CLOB_SECRET={creds.api_secret}")
    print(f"CLOB_PASS_PHRASE={creds.api_passphrase}")


def derive_builder_creds() -> None:
    """
    One-time helper: create a builder API key for deposit wallet management.
    Run once, then save the output to your .env file.
    Requires PRIVATE_KEY, CLOB_API_KEY, CLOB_SECRET, CLOB_PASS_PHRASE in environment.
    Does NOT require DEPOSIT_WALLET.
    """
    client = ClobClient(
        host=_HOST,
        chain_id=_CHAIN_ID,
        key=os.environ["PRIVATE_KEY"],
        creds=ApiCreds(
            api_key=os.environ["CLOB_API_KEY"],
            api_secret=os.environ["CLOB_SECRET"],
            api_passphrase=os.environ["CLOB_PASS_PHRASE"],
        ),
    )
    k = client.create_builder_api_key()
    print(f"BUILDER_API_KEY={k['key']}")
    print(f"BUILDER_SECRET={k['secret']}")
    print(f"BUILDER_PASS_PHRASE={k['passphrase']}")
