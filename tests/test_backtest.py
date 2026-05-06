from unittest.mock import patch
from src.gamma import parse_market
from src.backtest import run_backtest, _parse_ts
from src.config import StrategyParams
from src.strategy import ExitType


def test_parse_market_extracts_fields():
    raw = {
        "conditionId": "0xabc123",
        "slug": "btc-updown-5m-1777977900",
        "clobTokenIds": '["token_up_id", "token_down_id"]',
        "startDate": "2026-05-05T18:45:00Z",
        "endDate": "2026-05-05T18:50:00Z",
        "closed": True,
        "outcomePrices": '["1", "0"]',
    }
    m = parse_market(raw)
    assert m["condition_id"] == "0xabc123"
    assert m["token_up"] == "token_up_id"
    assert m["token_down"] == "token_down_id"
    assert m["settlement_up_wins"] is True
    assert m["window_start_ts"] == 1777977900


def test_parse_market_down_wins():
    raw = {
        "conditionId": "0xdef",
        "slug": "btc-updown-5m-1777977900",
        "clobTokenIds": '["token_up_id", "token_down_id"]',
        "startDate": "2026-05-05T18:45:00Z",
        "endDate": "2026-05-05T18:50:00Z",
        "closed": True,
        "outcomePrices": '["0", "1"]',
    }
    m = parse_market(raw)
    assert m["settlement_up_wins"] is False


def test_parse_market_missing_tokens():
    raw = {"conditionId": "0x1", "slug": "btc-updown-5m-x", "clobTokenIds": "[]"}
    m = parse_market(raw)
    assert m["token_up"] is None
    assert m["token_down"] is None


def test_parse_market_list_format():
    # Also accept list format (for test convenience)
    raw = {
        "conditionId": "0xabc123",
        "slug": "btc-updown-5m-1777977900",
        "clobTokenIds": ["token_up_id", "token_down_id"],
        "endDate": "2026-05-05T18:50:00Z",
        "closed": True,
        "outcomePrices": ["1", "0"],
    }
    m = parse_market(raw)
    assert m["token_up"] == "token_up_id"
    assert m["settlement_up_wins"] is True


def test_parse_ts_iso_format():
    ts = _parse_ts("2026-05-05T18:45:00Z")
    assert ts == 1778006700


def _make_raw_market(slug="btc-updown-5m-1746057600", up_wins=True):
    prices = '["1", "0"]' if up_wins else '["0", "1"]'
    return {
        "conditionId": "0xabc",
        "slug": slug,
        "clobTokenIds": '["up_token", "down_token"]',
        "startDate": "2026-01-01T00:00:00Z",
        "endDate": "2026-01-01T00:05:00Z",
        "closed": True,
        "outcomePrices": prices,
    }


def test_run_backtest_take_profit_with_mock():
    # UP token: price series 0.25, 0.19 (entry), 0.25, 0.29 (TP: 0.19*1.5=0.285)
    ticks_up = [{"t": i * 60, "p": p} for i, p in enumerate([0.25, 0.19, 0.25, 0.29])]
    ticks_down = [{"t": i * 60, "p": p} for i, p in enumerate([0.75, 0.81, 0.75, 0.71])]

    raw_markets = [_make_raw_market(up_wins=True)]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=None)

    with patch("src.backtest.fetch_btc_5m_markets", return_value=raw_markets), \
         patch("src.backtest.fetch_price_history") as mock_hist:
        mock_hist.side_effect = lambda tid, *_: ticks_up if tid == "up_token" else ticks_down
        trades = run_backtest(params, market_limit=1)

    assert len(trades) == 1
    assert trades[0]["exit_type"] == ExitType.TAKE_PROFIT
    assert trades[0]["token_id"] == "up_token"


def test_run_backtest_no_entry_returns_empty():
    ticks = [{"t": i * 60, "p": 0.50} for i in range(5)]
    raw_markets = [_make_raw_market(up_wins=True)]
    params = StrategyParams(entry_threshold=0.20, profit_target=0.50, stop_loss_pct=None)

    with patch("src.backtest.fetch_btc_5m_markets", return_value=raw_markets), \
         patch("src.backtest.fetch_price_history", return_value=ticks):
        trades = run_backtest(params, market_limit=1)

    assert trades == []
