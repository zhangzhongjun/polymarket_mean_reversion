import time
import logging
from datetime import datetime, timezone
from typing import Optional

from py_clob_client_v2 import ClobClient, Side, OrderType
from py_clob_client_v2 import OrderArgsV2, PartialCreateOrderOptions
from src.client import build_trading_client, build_public_client
from src.config import StrategyParams
from src.strategy import check_entry, check_exit, ExitType
from src.gamma import fetch_btc_5m_markets, parse_market, WINDOW_SECONDS

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

TICK_SIZE = "0.01"
POLL_INTERVAL_SEC = 10


def _find_active_market() -> Optional[dict]:
    """Return currently active (open) BTC 5m market, or None."""
    try:
        raw_markets = fetch_btc_5m_markets(limit=10, days_back=1, closed=False)
    except Exception as e:
        log.warning(f"Failed to fetch active markets: {e}")
        return None

    now = datetime.now(timezone.utc).timestamp()
    for raw in raw_markets:
        m = parse_market(raw)
        if m["window_start_ts"] is None:
            continue
        window_end = m["window_start_ts"] + WINDOW_SECONDS
        if m["window_start_ts"] <= now <= window_end:
            return m
    return None


def _get_midpoint(client: ClobClient, token_id: str) -> Optional[float]:
    try:
        result = client.get_midpoint(token_id)
        raw = result.get("mid") or result.get("price") or result.get("midpoint")
        return float(raw) if raw is not None else None
    except Exception as e:
        log.debug(f"Midpoint fetch failed for {token_id[:10]}...: {e}")
        return None


def _place_limit_order(
    client: ClobClient,
    token_id: str,
    side: Side,
    price: float,
    size_shares: float,
    label: str,
) -> Optional[str]:
    try:
        resp = client.create_and_post_order(
            order_args=OrderArgsV2(
                token_id=token_id,
                price=round(price, 2),
                side=side,
                size=round(size_shares, 2),
            ),
            options=PartialCreateOrderOptions(tick_size=TICK_SIZE),
            order_type=OrderType.GTC,
        )
        order_id = resp.get("orderID") or resp.get("order_id") or resp.get("id")
        action = "BUY" if side == Side.BUY else "SELL"
        log.info(
            f"{action:4s} {size_shares:.2f} shares [{label}] @ {price:.3f}  "
            f"cost=${price * size_shares:.2f}  order={order_id}"
        )
        return order_id
    except Exception as e:
        log.error(f"Order failed ({side} {token_id[:10]}...): {e}")
        return None


def run_trader(params: StrategyParams) -> None:
    """
    Continuous live trading loop.

    For each active BTC 5m window:
    - Polls UP and DOWN token prices every POLL_INTERVAL_SEC seconds
    - Enters when price <= params.entry_threshold (one position per token max)
    - Exits on take profit or stop loss via a new limit sell order
    - Clears state when the market window closes
    """
    trading_client = build_trading_client()
    read_client = build_public_client()

    log.info(
        f"Live trader started | "
        f"entry<={params.entry_threshold} | "
        f"profit>={params.profit_target:.0%} | "
        f"stoploss={params.stop_loss_pct}"
    )

    # token_id → {"entry_price": float, "shares": float, "label": str}
    positions: dict[str, dict] = {}

    while True:
        market = _find_active_market()
        if not market:
            log.info("No active BTC 5m market. Retrying in 30s...")
            time.sleep(30)
            continue

        window_end = market["window_start_ts"] + WINDOW_SECONDS
        tokens = [
            (market["token_up"],   "UP"),
            (market["token_down"], "DOWN"),
        ]
        log.info(f"Monitoring market: {market['slug']}")

        while True:
            now = datetime.now(timezone.utc).timestamp()
            if now >= window_end:
                log.info(f"Market closed: {market['slug']}")
                positions.clear()
                break

            for token_id, label in tokens:
                if token_id is None:
                    continue

                price = _get_midpoint(read_client, token_id)
                if price is None:
                    continue

                if token_id not in positions:
                    if check_entry(price, params.entry_threshold):
                        shares = round(params.position_size_usdc / price, 2)
                        order_id = _place_limit_order(
                            trading_client, token_id, Side.BUY, price, shares, label
                        )
                        if order_id:
                            positions[token_id] = {
                                "entry_price": price,
                                "shares": shares,
                                "label": label,
                            }
                else:
                    pos = positions[token_id]
                    exit_type = check_exit(
                        pos["entry_price"], price,
                        params.profit_target, params.stop_loss_pct,
                    )
                    if exit_type in (ExitType.TAKE_PROFIT, ExitType.STOP_LOSS):
                        _place_limit_order(
                            trading_client, token_id, Side.SELL,
                            price, pos["shares"], pos["label"]
                        )
                        pnl = (price - pos["entry_price"]) / pos["entry_price"]
                        log.info(
                            f"CLOSE {pos['label']:4s} | {exit_type.value:12s} "
                            f"@ {price:.3f}  pnl={pnl:+.1%}"
                        )
                        del positions[token_id]

            time.sleep(POLL_INTERVAL_SEC)
