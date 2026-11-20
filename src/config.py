from dataclasses import dataclass
from typing import Optional


@dataclass
class StrategyParams:
    entry_threshold: float = 0.20
    profit_target: float = 0.50
    stop_loss_pct: Optional[float] = 0.30
    position_size_usdc: float = 100.0
    max_trades_per_window: Optional[int] = None  # None = unlimited
    min_entry_secs: int = 0   # skip entry if fewer than N seconds remain in window
    min_exit_secs: int = 0    # skip TP/SL exit if fewer than N seconds remain (hold to settlement)
    use_market_order: bool = False  # True = FOK market order, False = GTC limit order


PARAM_GRID = [
    StrategyParams(entry_threshold=et, profit_target=pt, stop_loss_pct=sl)
    for et in [0.10, 0.15, 0.20, 0.25, 0.30]
    for pt in [0.30, 0.50, 0.75, 1.00]
    for sl in [None, 0.30, 0.50]
]
