import json
import requests
from datetime import datetime, timezone
from typing import Optional

from py_clob_client_v2 import ClobClient
from py_clob_client_v2.clob_types import PricesHistoryParams

GAMMA_API = "https://gamma-api.polymarket.com"
CLOB_HOST = "https://clob.polymarket.com"
CHAIN_ID = 137
WINDOW_SECONDS = 300  # 5-minute windows


def _generate_window_timestamps(days_back: int = 7) -> list[int]:
    """
    Generate all 5-minute window start timestamps for the past N days.
    BTC 5m market slugs are btc-updown-5m-{window_start_ts} where timestamps
    are aligned to 300-second boundaries.
    """
    now = int(datetime.now(timezone.utc).timestamp())
    end_ts = (now // WINDOW_SECONDS) * WINDOW_SECONDS
    start_ts = end_ts - days_back * 24 * 3600
    return list(range(start_ts, end_ts, WINDOW_SECONDS))


def fetch_btc_5m_markets(limit: int = 200, days_back: int = 7, closed: bool = True) -> list[dict]:
    """
    Fetch historical BTC 5m markets by calculating window timestamps and fetching
    each by slug: https://gamma-api.polymarket.com/markets/slug/btc-updown-5m-{ts}

    Returns raw market dicts from Gamma API — pass each through parse_market() before use.
    """
    timestamps = sorted(_generate_window_timestamps(days_back), reverse=True)[:limit]
    markets = []
    for ts in timestamps:
        slug = f"btc-updown-5m-{ts}"
        try:
            resp = requests.get(f"{GAMMA_API}/markets/slug/{slug}", timeout=10)
            if resp.status_code == 404:
                continue
            resp.raise_for_status()
            market = resp.json()
            if closed and not market.get("closed", False):
                continue
            if not closed and market.get("closed", False):
                continue
            markets.append(market)
        except Exception:
            continue
    return markets


def parse_market(raw: dict) -> dict:
    """
    Normalize a raw Gamma API market dict to internal format.

    clobTokenIds and outcomePrices arrive as JSON strings from the real API
    (e.g. '["tokenA","tokenB"]') but may also be plain lists in tests.
    settlement_up_wins: True when outcome_prices[0] (Up token) settled at 1.00.
    window_start_ts: extracted from slug — this is the true 5m window start,
    not the market creation date in startDate.
    """
    def _parse_json_or_list(val) -> list:
        if val is None:
            return []
        if isinstance(val, str):
            try:
                return json.loads(val)
            except (json.JSONDecodeError, ValueError):
                return []
        return list(val)

    token_ids = _parse_json_or_list(raw.get("clobTokenIds"))
    outcome_prices = _parse_json_or_list(raw.get("outcomePrices"))

    settlement_up_wins: Optional[bool] = None
    if outcome_prices:
        try:
            settlement_up_wins = float(outcome_prices[0]) >= 0.99
        except (ValueError, TypeError):
            pass

    slug = raw.get("slug", "")
    window_start_ts: Optional[int] = None
    try:
        window_start_ts = int(slug.split("-")[-1])
    except (ValueError, IndexError):
        pass

    # Use window_start_ts to derive the accurate 5m window start ISO string
    if window_start_ts is not None:
        start_date = datetime.fromtimestamp(window_start_ts, tz=timezone.utc).isoformat()
    else:
        start_date = raw.get("startDate")

    return {
        "condition_id": raw.get("conditionId"),
        "slug": slug,
        "token_up": token_ids[0] if len(token_ids) > 0 else None,
        "token_down": token_ids[1] if len(token_ids) > 1 else None,
        "start_date": start_date,
        "end_date": raw.get("endDate"),
        "closed": raw.get("closed", False),
        "settlement_up_wins": settlement_up_wins,
        "window_start_ts": window_start_ts,
    }


def fetch_price_history(token_id: str, start_ts: int, end_ts: int) -> list[dict]:
    """
    Fetch per-tick price history for a token using the py_clob_client_v2 SDK.
    Returns [{"t": unix_ts_int, "p": float}, ...] sorted ascending by time.
    """
    client = ClobClient(host=CLOB_HOST, chain_id=CHAIN_ID)
    params = PricesHistoryParams(
        market=token_id,
        start_ts=start_ts,
        end_ts=end_ts,
        fidelity=1,
    )
    result = client.get_prices_history(params)
    history = result.get("history", []) if isinstance(result, dict) else result
    ticks = [{"t": int(item["t"]), "p": float(item["p"])} for item in history]
    return sorted(ticks, key=lambda x: x["t"])
