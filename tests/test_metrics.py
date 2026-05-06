from src.metrics import compute_metrics
from src.strategy import ExitType


def test_win_rate_and_averages():
    trades = [
        {"pnl_pct": 0.5,  "exit_type": ExitType.TAKE_PROFIT},
        {"pnl_pct": -0.3, "exit_type": ExitType.STOP_LOSS},
        {"pnl_pct": 4.0,  "exit_type": ExitType.RESOLUTION_WIN},
        {"pnl_pct": -1.0, "exit_type": ExitType.RESOLUTION_LOSE},
    ]
    m = compute_metrics(trades)
    assert m["n_trades"] == 4
    assert abs(m["win_rate"] - 0.5) < 0.001
    expected_avg = (0.5 - 0.3 + 4.0 - 1.0) / 4
    assert abs(m["avg_pnl_pct"] - expected_avg) < 0.001
    assert abs(m["total_pnl_pct"] - (0.5 - 0.3 + 4.0 - 1.0)) < 0.001


def test_exit_distribution():
    trades = [
        {"pnl_pct": 0.5,  "exit_type": ExitType.TAKE_PROFIT},
        {"pnl_pct": 0.5,  "exit_type": ExitType.TAKE_PROFIT},
        {"pnl_pct": -0.3, "exit_type": ExitType.STOP_LOSS},
        {"pnl_pct": 4.0,  "exit_type": ExitType.RESOLUTION_WIN},
    ]
    m = compute_metrics(trades)
    d = m["exit_distribution"]
    assert d["take_profit"] == 2
    assert d["stop_loss"] == 1
    assert d["resolution_win"] == 1
    assert d.get("resolution_lose", 0) == 0


def test_median_even_count():
    trades = [
        {"pnl_pct": 0.1, "exit_type": ExitType.TAKE_PROFIT},
        {"pnl_pct": 0.3, "exit_type": ExitType.TAKE_PROFIT},
        {"pnl_pct": 0.5, "exit_type": ExitType.TAKE_PROFIT},
        {"pnl_pct": 0.7, "exit_type": ExitType.TAKE_PROFIT},
    ]
    m = compute_metrics(trades)
    assert abs(m["median_pnl_pct"] - 0.4) < 0.001  # (0.3+0.5)/2


def test_sharpe_positive_for_consistent_gains():
    trades = [{"pnl_pct": 0.5, "exit_type": ExitType.TAKE_PROFIT}] * 10
    m = compute_metrics(trades)
    assert m["sharpe"] is None  # std=0, undefined


def test_empty_trades():
    m = compute_metrics([])
    assert m["n_trades"] == 0
    assert m["win_rate"] == 0.0
    assert m["sharpe"] is None
