import os
from dotenv import load_dotenv
from py_clob_client_v2 import ClobClient
from py_clob_client_v2.clob_types import ApiCreds

load_dotenv()

_HOST = os.environ.get("CLOB_API_URL", "https://clob.polymarket.com")
_CHAIN_ID = int(os.environ.get("CHAIN_ID", 137))


def build_public_client() -> ClobClient:
    """Unauthenticated client for reading prices and order books."""
    return ClobClient(host=_HOST, chain_id=_CHAIN_ID)


def build_trading_client() -> ClobClient:
    """
    Authenticated client for placing and cancelling orders.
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
