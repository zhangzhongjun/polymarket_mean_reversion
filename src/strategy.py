from enum import Enum
from typing import Optional
from src.config import StrategyParams


class ExitType(str, Enum):
    TAKE_PROFIT = "take_profit"
    STOP_LOSS = "stop_loss"
    RESOLUTION_WIN = "resolution_win"
    RESOLUTION_LOSE = "resolution_lose"


def check_entry(price: float, threshold: float) -> bool:
    return price <= threshold


def check_exit(
    entry_price: float,
    current_price: float,
    profit_target: float,
    stop_loss_pct: Optional[float],
) -> Optional[ExitType]:
    if current_price >= entry_price * (1 + profit_target):
        return ExitType.TAKE_PROFIT
    if stop_loss_pct is not None and current_price <= entry_price * (1 - stop_loss_pct):
        return ExitType.STOP_LOSS
    return None


def simulate_trade(
    ticks: list[dict],
    params: StrategyParams,
    settlement_win: bool,
    window_end_ts: Optional[int] = None,  # required to enforce min_entry_secs / min_exit_secs
) -> Optional[dict]:
    entry_price: Optional[float] = None
    entry_time: Optional[int] = None

    for tick in ticks:
        price = float(tick["p"])
        ts = int(tick["t"])
        secs_left = (window_end_ts - ts) if window_end_ts is not None else None

        if entry_price is None:
            # Skip entry if too little time remains
            if (secs_left is not None
                    and params.min_entry_secs > 0
                    and secs_left < params.min_entry_secs):
                continue
            if check_entry(price, params.entry_threshold):
                entry_price = price
                entry_time = ts
            continue

        # Skip TP/SL exit if too little time remains — hold to settlement instead
        if (secs_left is not None
                and params.min_exit_secs > 0
                and secs_left < params.min_exit_secs):
            continue

        exit_type = check_exit(entry_price, price, params.profit_target, params.stop_loss_pct)
        if exit_type is not None:
            pnl_pct = (price - entry_price) / entry_price
            return {
                "entry_time": entry_time,
                "exit_time": ts,
                "entry_price": entry_price,
                "exit_price": price,
                "exit_type": exit_type,
                "pnl_pct": pnl_pct,
            }

    if entry_price is None:
        return None

    exit_price = 1.0 if settlement_win else 0.0
    exit_type = ExitType.RESOLUTION_WIN if settlement_win else ExitType.RESOLUTION_LOSE
    pnl_pct = (exit_price - entry_price) / entry_price
    return {
        "entry_time": entry_time,
        "exit_time": ticks[-1]["t"] if ticks else entry_time,
        "entry_price": entry_price,
        "exit_price": exit_price,
        "exit_type": exit_type,
        "pnl_pct": pnl_pct,
    }
