import math
from collections import Counter
from typing import Optional


def compute_metrics(trades: list[dict]) -> dict:
    if not trades:
        return {
            "n_trades": 0,
            "win_rate": 0.0,
            "avg_pnl_pct": None,
            "median_pnl_pct": None,
            "total_pnl_pct": None,
            "sharpe": None,
            "exit_distribution": {},
        }

    pnl_list = [t["pnl_pct"] for t in trades]
    n = len(pnl_list)
    avg = sum(pnl_list) / n
    total = sum(pnl_list)
    winning = [p for p in pnl_list if p > 0]

    sorted_pnl = sorted(pnl_list)
    mid = n // 2
    median = sorted_pnl[mid] if n % 2 else (sorted_pnl[mid - 1] + sorted_pnl[mid]) / 2

    sharpe: Optional[float] = None
    if n >= 2:
        variance = sum((p - avg) ** 2 for p in pnl_list) / (n - 1)
        std = math.sqrt(variance)
        sharpe = avg / std if std > 0 else None

    exit_counts = Counter(t["exit_type"].value for t in trades)

    return {
        "n_trades": n,
        "win_rate": len(winning) / n,
        "avg_pnl_pct": avg,
        "median_pnl_pct": median,
        "total_pnl_pct": total,
        "sharpe": sharpe,
        "exit_distribution": dict(exit_counts),
    }
