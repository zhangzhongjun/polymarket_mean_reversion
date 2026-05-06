import time
from datetime import datetime, timezone
from src.config import StrategyParams
from src.gamma import fetch_btc_5m_markets, parse_market, fetch_price_history, WINDOW_SECONDS
from src.strategy import simulate_trade


def _parse_ts(date_str: str) -> int:
    dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
    return int(dt.timestamp())


def run_backtest(params: StrategyParams, market_limit: int = 200, days_back: int = 7) -> list[dict]:
    """
    Fetch historical BTC 5m markets and simulate the strategy on each token's price series.
    Returns a flat list of trade dicts (one per token per market where entry was triggered).
    """
    raw_markets = fetch_btc_5m_markets(limit=market_limit, days_back=days_back, closed=True)
    trades = []

    for raw in raw_markets:
        market = parse_market(raw)

        if not market["token_up"] or not market["token_down"]:
            continue
        if market["settlement_up_wins"] is None:
            continue
        if market["window_start_ts"] is None:
            continue

        start_ts = market["window_start_ts"]
        end_ts = start_ts + WINDOW_SECONDS

        for token_id, token_wins in [
            (market["token_up"],   market["settlement_up_wins"]),
            (market["token_down"], not market["settlement_up_wins"]),
        ]:
            try:
                ticks = fetch_price_history(token_id, start_ts, end_ts)
            except Exception:
                continue

            if len(ticks) < 2:
                continue

            trade = simulate_trade(ticks, params, settlement_win=token_wins)
            if trade is not None:
                trade["market_slug"] = market["slug"]
                trade["token_id"] = token_id
                trades.append(trade)

        time.sleep(0.05)

    return trades
