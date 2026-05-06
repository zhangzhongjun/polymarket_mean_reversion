from src.config import StrategyParams, PARAM_GRID
from src.strategy import check_entry, check_exit, ExitType, simulate_trade


def test_default_params():
    p = StrategyParams()
    assert p.entry_threshold == 0.20
    assert p.profit_target == 0.50
    assert p.stop_loss_pct == 0.30
    assert p.position_size_usdc == 100.0


def test_param_grid_has_expected_count():
    # 5 thresholds × 4 profit targets × 3 stop-loss values = 60 combinations
    assert len(PARAM_GRID) == 60


def test_check_entry_triggers_at_or_below_threshold():
    assert check_entry(price=0.18, threshold=0.20) is True
    assert check_entry(price=0.20, threshold=0.20) is True


def test_check_entry_does_not_trigger_above_threshold():
    assert check_entry(price=0.21, threshold=0.20) is False


def test_check_exit_take_profit():
    # 0.31 >= 0.20 * 1.50 = 0.30 → take profit
    result = check_exit(entry_price=0.20, current_price=0.31,
                        profit_target=0.50, stop_loss_pct=0.30)
    assert result == ExitType.TAKE_PROFIT


def test_check_exit_stop_loss():
    # 0.13 <= 0.20 * 0.70 = 0.14 → stop loss
    result = check_exit(entry_price=0.20, current_price=0.13,
                        profit_target=0.50, stop_loss_pct=0.30)
    assert result == ExitType.STOP_LOSS


def test_check_exit_no_signal():
    result = check_exit(entry_price=0.20, current_price=0.22,
                        profit_target=0.50, stop_loss_pct=0.30)
    assert result is None


def test_check_exit_no_stop_loss_configured():
    # price crashed but stop loss is disabled → no exit signal
    result = check_exit(entry_price=0.20, current_price=0.05,
                        profit_target=0.50, stop_loss_pct=None)
    assert result is None


def test_simulate_trade_take_profit():
    # entry at tick[1]=0.19, then 0.25, 0.31 → take profit (0.19*1.5=0.285, 0.31>=0.285)
    ticks = [{"t": i * 60, "p": p} for i, p in enumerate([0.22, 0.19, 0.25, 0.31])]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=None)
    trade = simulate_trade(ticks, params, settlement_win=True)
    assert trade is not None
    assert trade["exit_type"] == ExitType.TAKE_PROFIT
    assert abs(trade["entry_price"] - 0.19) < 0.001
    assert abs(trade["pnl_pct"] - (0.31 - 0.19) / 0.19) < 0.001


def test_simulate_trade_stop_loss():
    # entry at tick[0]=0.20, then 0.12 → stop loss (0.12 <= 0.20*0.70=0.14)
    ticks = [{"t": i * 60, "p": p} for i, p in enumerate([0.20, 0.12])]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=0.30)
    trade = simulate_trade(ticks, params, settlement_win=True)
    assert trade["exit_type"] == ExitType.STOP_LOSS
    assert trade["pnl_pct"] < 0


def test_simulate_trade_resolution_win():
    # never triggers TP or SL → holds to settlement, token wins
    ticks = [{"t": i * 60, "p": p} for i, p in enumerate([0.20, 0.22, 0.23])]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=None)
    trade = simulate_trade(ticks, params, settlement_win=True)
    assert trade["exit_type"] == ExitType.RESOLUTION_WIN
    assert abs(trade["pnl_pct"] - (1.00 - 0.20) / 0.20) < 0.001  # +400%


def test_simulate_trade_resolution_lose():
    ticks = [{"t": i * 60, "p": p} for i, p in enumerate([0.20, 0.22, 0.23])]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=None)
    trade = simulate_trade(ticks, params, settlement_win=False)
    assert trade["exit_type"] == ExitType.RESOLUTION_LOSE
    assert abs(trade["pnl_pct"] - (0.00 - 0.20) / 0.20) < 0.001  # -100%


def test_simulate_trade_no_entry():
    # price never drops to threshold → no trade
    ticks = [{"t": i * 60, "p": p} for i, p in enumerate([0.40, 0.42, 0.45])]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=None)
    assert simulate_trade(ticks, params, settlement_win=True) is None
