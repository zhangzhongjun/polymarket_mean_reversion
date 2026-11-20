import time
import logging
from datetime import datetime, timezone
from typing import Optional

from py_clob_client_v2 import ClobClient, Side, OrderType
from py_clob_client_v2 import OrderArgsV2, PartialCreateOrderOptions
from py_clob_client_v2.clob_types import MarketOrderArgsV2
from src.client import build_trading_client, build_public_client
from src.config import StrategyParams
from src.strategy import check_entry, check_exit, ExitType
from src.gamma import parse_market, WINDOW_SECONDS

log = logging.getLogger(__name__)

TICK_SIZE = "0.01"
POLL_INTERVAL_SEC = 10


def _find_active_market() -> Optional[dict]:
    """
    Fetch the BTC 5m market whose window contains the current time.
    Window start = now - (now % 300), identical to: windowStart := ts - (ts % 300)
    """
    now = int(datetime.now(timezone.utc).timestamp())
    window_start = now - (now % WINDOW_SECONDS)
    slug = f"btc-updown-5m-{window_start}"
    try:
        import requests as _requests
        resp = _requests.get(
            f"https://gamma-api.polymarket.com/markets/slug/{slug}", timeout=10
        )
        if resp.status_code == 404:
            log.debug(f"No market found for current window: {slug}")
            return None
        resp.raise_for_status()
        market = parse_market(resp.json())
        log.debug(f"Active market: {slug}")
        return market
    except Exception as e:
        log.warning(f"Failed to fetch active market {slug}: {e}")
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
            f"cost=${price * size_shares:.2f}  order={order_id}  [LIMIT/GTC]"
        )
        return order_id
    except Exception as e:
        log.error(f"Order failed ({side} {token_id[:10]}...): {e}")
        return None


def _place_market_order(
    client: ClobClient,
    token_id: str,
    side: Side,
    amount: float,
    label: str,
) -> Optional[str]:
    """
    Place a FOK market order.
    BUY:  amount = USDC to spend
    SELL: amount = shares to sell
    """
    try:
        resp = client.create_and_post_market_order(
            order_args=MarketOrderArgsV2(
                token_id=token_id,
                side=side,
                amount=round(amount, 2),
            ),
            options=PartialCreateOrderOptions(tick_size=TICK_SIZE),
        )
        order_id = resp.get("orderID") or resp.get("order_id") or resp.get("id")
        action = "BUY" if side == Side.BUY else "SELL"
        log.info(
            f"{action:4s} [{label}] amount={amount:.2f}  order={order_id}  [MARKET/FOK]"
        )
        return order_id
    except Exception as e:
        log.error(f"Market order failed ({side} {token_id[:10]}...): {e}")
        return None


def _place_order(
    client: ClobClient,
    token_id: str,
    side: Side,
    price: float,
    size_shares: float,
    size_usdc: float,
    label: str,
    use_market: bool,
) -> Optional[str]:
    if use_market:
        amount = size_usdc if side == Side.BUY else size_shares
        return _place_market_order(client, token_id, side, amount, label)
    return _place_limit_order(client, token_id, side, price, size_shares, label)


def _print_window_summary(completed_trades: list[dict], params: StrategyParams) -> float:
    """Print per-window trade summary and return net PnL in USDC."""
    if not completed_trades:
        log.info("Window summary: no positions entered")
        return 0.0
    log.info("─" * 60)
    log.info("WINDOW SUMMARY")
    total_pnl_usdc = 0.0
    for t in completed_trades:
        pnl_usdc = t["pnl_pct"] * params.position_size_usdc
        total_pnl_usdc += pnl_usdc
        log.info(
            f"  {t['label']:4s}  entry={t['entry_price']:.3f}  "
            f"exit={t['exit_price']:.3f}  "
            f"pnl={t['pnl_pct']:+.1%} (${pnl_usdc:+.2f})  "
            f"type={t['exit_type'].value}"
        )
    log.info(
        f"  Total: {len(completed_trades)} trade(s)  "
        f"net PnL=${total_pnl_usdc:+.2f}  "
        f"(position size ${params.position_size_usdc:.0f} each)"
    )
    log.info("─" * 60)
    return total_pnl_usdc


def _print_session_summary(
    session_windows: int,
    session_trades: int,
    session_pnl: float,
) -> None:
    sign = "+" if session_pnl >= 0 else ""
    log.info(
        f"{'━' * 60}\n"
        f"  SESSION TOTAL  windows={session_windows}  "
        f"trades={session_trades}  "
        f"net_pnl={sign}${session_pnl:.2f}\n"
        f"{'━' * 60}"
    )


def run_trader(params: StrategyParams, dry_run: bool = False) -> None:
    """
    Continuous live trading loop.

    dry_run=True: polls real prices, logs what would happen, never places orders.
    dry_run=False: places real limit orders via the authenticated CLOB client.

    For each active BTC 5m window:
    - Polls UP and DOWN token prices every POLL_INTERVAL_SEC seconds
    - Enters when price <= params.entry_threshold (one position per token max)
    - Exits on take profit or stop loss
    - Prints a per-window PnL summary in dry-run mode
    """
    read_client = build_public_client()
    trading_client = None if dry_run else build_trading_client()

    mode = "DRY-RUN" if dry_run else "LIVE"
    max_str = str(params.max_trades_per_window) if params.max_trades_per_window is not None else "∞"
    order_mode = "MARKET/FOK" if params.use_market_order else "LIMIT/GTC"
    log.info(
        f"Trader started [{mode}] | "
        f"entry<={params.entry_threshold} | "
        f"profit>={params.profit_target:.0%} | "
        f"stoploss={params.stop_loss_pct} | "
        f"size=${params.position_size_usdc:.0f} | "
        f"max_trades={max_str}/window | "
        f"min_entry_secs={params.min_entry_secs} | "
        f"min_exit_secs={params.min_exit_secs} | "
        f"order_type={order_mode}"
    )
    if dry_run:
        log.info("DRY-RUN: prices are real, but NO orders will be placed")

    # token_id → {"entry_price": float, "shares": float, "label": str}
    positions: dict[str, dict] = {}
    # trades closed within the current window
    window_trades: list[dict] = []
    # number of entries opened in the current window
    window_entry_count: int = 0
    # session-level accumulators
    session_windows: int = 0
    session_trades: int = 0
    session_pnl: float = 0.0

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
        window_start_str = datetime.fromtimestamp(
            market["window_start_ts"], tz=timezone.utc
        ).strftime("%H:%M UTC")
        window_end_str = datetime.fromtimestamp(
            window_end, tz=timezone.utc
        ).strftime("%H:%M UTC")
        log.info(
            f"Monitoring market: {market['slug']}  "
            f"window={window_start_str}→{window_end_str}  "
            f"settled={'?' if market['settlement_up_wins'] is None else ('UP' if market['settlement_up_wins'] else 'DOWN')}"
        )
        positions.clear()
        window_trades.clear()
        window_entry_count = 0
        tick = 0

        while True:
            now = datetime.now(timezone.utc).timestamp()
            secs_left = max(0.0, window_end - now)

            if now >= window_end:
                log.info(f"Market window closed: {market['slug']}")
                if dry_run:
                    for token_id, pos in list(positions.items()):
                        price = _get_midpoint(read_client, token_id)
                        if price is not None:
                            pnl = (price - pos["entry_price"]) / pos["entry_price"]
                            log.info(
                                f"[DRY-RUN] SETTLE {pos['label']:4s} @ {price:.3f}  "
                                f"pnl={pnl:+.1%}  (held to expiry)"
                            )
                            window_trades.append({
                                "label": pos["label"],
                                "entry_price": pos["entry_price"],
                                "exit_price": price,
                                "pnl_pct": pnl,
                                "exit_type": ExitType.RESOLUTION_WIN if pnl > 0 else ExitType.RESOLUTION_LOSE,
                            })
                    window_pnl = _print_window_summary(window_trades, params)
                    session_pnl += window_pnl
                    session_trades += len(window_trades)
                else:
                    session_pnl += sum(
                        t["pnl_pct"] * params.position_size_usdc for t in window_trades
                    )
                    session_trades += len(window_trades)
                session_windows += 1
                _print_session_summary(session_windows, session_trades, session_pnl)
                positions.clear()
                window_trades.clear()
                break

            tick += 1
            tick_prices: list[str] = []

            for token_id, label in tokens:
                if token_id is None:
                    continue

                price = _get_midpoint(read_client, token_id)
                if price is None:
                    log.debug(f"  tick#{tick} {label}: price unavailable")
                    continue

                # Build per-tick status string for debug output
                if token_id in positions:
                    pos = positions[token_id]
                    entry = pos["entry_price"]
                    tp_price = entry * (1 + params.profit_target)
                    sl_price = entry * (1 - params.stop_loss_pct) if params.stop_loss_pct else None
                    sl_str = f"  sl_trigger={sl_price:.3f}" if sl_price else ""
                    tick_prices.append(
                        f"{label}={price:.3f} [IN  entry={entry:.3f}  "
                        f"tp_trigger={tp_price:.3f}{sl_str}  "
                        f"pnl={((price - entry) / entry):+.1%}]"
                    )
                else:
                    gap = price - params.entry_threshold
                    tick_prices.append(
                        f"{label}={price:.3f} [OUT gap={gap:+.3f} to entry≤{params.entry_threshold}]"
                    )

                if token_id not in positions:
                    at_cap = (
                        params.max_trades_per_window is not None
                        and window_entry_count >= params.max_trades_per_window
                    )
                    too_late = params.min_entry_secs > 0 and secs_left < params.min_entry_secs
                    if at_cap:
                        log.debug(
                            f"  {label} entry signal @ {price:.3f} ignored — "
                            f"max_trades={params.max_trades_per_window} reached this window"
                        )
                    elif too_late:
                        log.debug(
                            f"  {label} entry blocked — only {secs_left:.0f}s left "
                            f"(min_entry_secs={params.min_entry_secs})"
                        )
                    elif check_entry(price, params.entry_threshold):
                        shares = round(params.position_size_usdc / price, 2)
                        if dry_run:
                            log.info(
                                f"[DRY-RUN] BUY  {shares:.2f} shares [{label}] @ {price:.3f}  "
                                f"cost=${price * shares:.2f}  "
                                f"tp_target={price * (1 + params.profit_target):.3f}  "
                                f"time_left={secs_left:.0f}s  "
                                f"trade={window_entry_count + 1}"
                                + (f"/{params.max_trades_per_window}" if params.max_trades_per_window else "")
                            )
                            positions[token_id] = {
                                "entry_price": price,
                                "shares": shares,
                                "label": label,
                            }
                            window_entry_count += 1
                        else:
                            order_id = _place_order(
                                trading_client, token_id, Side.BUY,
                                price, shares, params.position_size_usdc, label,
                                params.use_market_order,
                            )
                            if order_id:
                                positions[token_id] = {
                                    "entry_price": price,
                                    "shares": shares,
                                    "label": label,
                                }
                                window_entry_count += 1
                else:
                    pos = positions[token_id]
                    if params.min_exit_secs > 0 and secs_left < params.min_exit_secs:
                        log.debug(
                            f"  {label} TP/SL check skipped — only {secs_left:.0f}s left "
                            f"(min_exit_secs={params.min_exit_secs}), holding to settlement"
                        )
                        continue
                    exit_type = check_exit(
                        pos["entry_price"], price,
                        params.profit_target, params.stop_loss_pct,
                    )
                    if exit_type in (ExitType.TAKE_PROFIT, ExitType.STOP_LOSS):
                        pnl = (price - pos["entry_price"]) / pos["entry_price"]
                        if dry_run:
                            log.info(
                                f"[DRY-RUN] SELL {pos['shares']:.2f} shares [{pos['label']}] "
                                f"@ {price:.3f}  pnl={pnl:+.1%}  type={exit_type.value}"
                            )
                            window_trades.append({
                                "label": pos["label"],
                                "entry_price": pos["entry_price"],
                                "exit_price": price,
                                "pnl_pct": pnl,
                                "exit_type": exit_type,
                            })
                        else:
                            _place_order(
                                trading_client, token_id, Side.SELL,
                                price, pos["shares"], pos["shares"] * price, pos["label"],
                                params.use_market_order,
                            )
                            log.info(
                                f"CLOSE {pos['label']:4s} | {exit_type.value:12s} "
                                f"@ {price:.3f}  pnl={pnl:+.1%}"
                            )
                            window_trades.append({
                                "label": pos["label"],
                                "entry_price": pos["entry_price"],
                                "exit_price": price,
                                "pnl_pct": pnl,
                                "exit_type": exit_type,
                            })
                        del positions[token_id]

            if tick_prices:
                n_open = len(positions)
                log.debug(
                    f"tick#{tick:03d}  {secs_left:.0f}s left  "
                    f"positions={n_open}  |  " + "  |  ".join(tick_prices)
                )

            time.sleep(POLL_INTERVAL_SEC)
