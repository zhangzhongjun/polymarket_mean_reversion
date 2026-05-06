import logging
import time
from datetime import datetime, timezone
from src.config import StrategyParams
from src.gamma import fetch_btc_5m_markets, parse_market, fetch_price_history, WINDOW_SECONDS
from src.strategy import simulate_trade

log = logging.getLogger(__name__)


def _parse_ts(date_str: str) -> int:
    dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
    return int(dt.timestamp())


def _fmt_ts(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def run_backtest(params: StrategyParams, market_limit: int = 200, days_back: int = 7) -> list[dict]:
    """
    Fetch historical BTC 5m markets and simulate the strategy on each token's price series.
    Returns a flat list of trade dicts (one per token per market where entry was triggered).
    """
    log.info(
        f"Fetching up to {market_limit} closed BTC 5m markets "
        f"({days_back}d back) …"
    )
    raw_markets = fetch_btc_5m_markets(limit=market_limit, days_back=days_back, closed=True)
    log.info(f"Found {len(raw_markets)} markets to process")

    trades = []
    skipped = 0

    for i, raw in enumerate(raw_markets, 1):
        market = parse_market(raw)

        if not market["token_up"] or not market["token_down"]:
            log.debug(f"[{i}/{len(raw_markets)}] {market['slug']} — skipped (missing tokens)")
            skipped += 1
            continue
        if market["settlement_up_wins"] is None:
            log.debug(f"[{i}/{len(raw_markets)}] {market['slug']} — skipped (no settlement data)")
            skipped += 1
            continue
        if market["window_start_ts"] is None:
            log.debug(f"[{i}/{len(raw_markets)}] {market['slug']} — skipped (bad slug/timestamp)")
            skipped += 1
            continue

        start_ts = market["window_start_ts"]
        end_ts = start_ts + WINDOW_SECONDS
        winner = "UP" if market["settlement_up_wins"] else "DOWN"
        log.debug(
            f"[{i}/{len(raw_markets)}] {market['slug']}  "
            f"window={_fmt_ts(start_ts)}  settled={winner}"
        )

        window_entries = 0
        for token_id, token_label, token_wins in [
            (market["token_up"],   "UP",   market["settlement_up_wins"]),
            (market["token_down"], "DOWN", not market["settlement_up_wins"]),
        ]:
            if (params.max_trades_per_window is not None
                    and window_entries >= params.max_trades_per_window):
                log.debug(
                    f"  {token_label} — skipped "
                    f"(max_trades={params.max_trades_per_window} reached for this window)"
                )
                continue

            try:
                ticks = fetch_price_history(token_id, start_ts, end_ts)
            except Exception as e:
                log.debug(f"  {token_label} price history failed: {e}")
                continue

            if len(ticks) < 2:
                log.debug(f"  {token_label} — skipped (only {len(ticks)} tick(s))")
                continue

            price_range = f"{min(t['p'] for t in ticks):.3f}–{max(t['p'] for t in ticks):.3f}"
            trade = simulate_trade(ticks, params, settlement_win=token_wins, window_end_ts=end_ts)

            if trade is None:
                log.debug(
                    f"  {token_label} — no entry  "
                    f"(prices {price_range}, threshold={params.entry_threshold})"
                )
            else:
                trade["market_slug"] = market["slug"]
                trade["token_id"] = token_id
                trade["token_label"] = token_label
                trades.append(trade)
                window_entries += 1
                log.debug(
                    f"  {token_label} — TRADE  entry={trade['entry_price']:.3f}  "
                    f"exit={trade['exit_price']:.3f}  "
                    f"pnl={trade['pnl_pct']:+.1%}  type={trade['exit_type'].value}"
                )

        time.sleep(0.05)

    log.info(
        f"Backtest complete: {len(raw_markets)} markets processed "
        f"({skipped} skipped), {len(trades)} trades found"
    )
    return trades
