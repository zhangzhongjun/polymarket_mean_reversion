from src.config import StrategyParams, PARAM_GRID


def test_default_params():
    p = StrategyParams()
    assert p.entry_threshold == 0.20
    assert p.profit_target == 0.50
    assert p.stop_loss_pct == 0.30
    assert p.position_size_usdc == 100.0


def test_param_grid_has_expected_count():
    # 5 thresholds × 4 profit targets × 3 stop-loss values = 60 combinations
    assert len(PARAM_GRID) == 60
