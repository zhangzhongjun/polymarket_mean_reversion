from src.gamma import parse_market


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
