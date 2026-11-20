PYTHON := venv/bin/python
PIP    := venv/bin/pip

.PHONY: install test backtest grid trade dry-run creds creds-builder setup-wallet check-network check-creds clean

install: venv
	$(PIP) install -r requirements.txt

venv:
	python3 -m venv venv

test:
	venv/bin/pytest tests/ -v

# Single-param backtest (edit values or override: make backtest THRESHOLD=0.15)
THRESHOLD ?= 0.5
PROFIT    ?= 0.20
STOPLOSS  ?= 0.20
MARKETS   ?= 50
DAYS      ?= 7
MAX_TRADES     ?= 1
MIN_ENTRY_SECS ?= 60
MIN_EXIT_SECS  ?= 60

backtest:
	$(PYTHON) scripts/backtest.py \
		--threshold $(THRESHOLD) \
		--profit $(PROFIT) \
		$(if $(STOPLOSS),--stoploss $(STOPLOSS),) \
		--markets $(MARKETS) \
		--days $(DAYS) \
		$(if $(MAX_TRADES),--max-trades $(MAX_TRADES),) \
		$(if $(MIN_ENTRY_SECS),--min-entry-secs $(MIN_ENTRY_SECS),) \
		$(if $(MIN_EXIT_SECS),--min-exit-secs $(MIN_EXIT_SECS),) \
		--verbose

# Full 60-combination grid scan
grid:
	$(PYTHON) scripts/backtest.py --markets $(MARKETS) --days $(DAYS) --verbose

# Paper trade — real prices, no real orders (no .env credentials needed)
SIZE         ?= 1
MARKET_ORDER ?=
dry-run:
	$(PYTHON) scripts/trade.py \
		--threshold $(THRESHOLD) \
		--profit $(PROFIT) \
		$(if $(STOPLOSS),--stoploss $(STOPLOSS),) \
		--size $(SIZE) \
		$(if $(MAX_TRADES),--max-trades $(MAX_TRADES),) \
		$(if $(MIN_ENTRY_SECS),--min-entry-secs $(MIN_ENTRY_SECS),) \
		$(if $(MIN_EXIT_SECS),--min-exit-secs $(MIN_EXIT_SECS),) \
		$(if $(MARKET_ORDER),--market-order,) \
		--dry-run \
		--verbose

# Live trader (requires .env with credentials)
trade:
	$(PYTHON) scripts/trade.py \
		--threshold $(THRESHOLD) \
		--profit $(PROFIT) \
		$(if $(STOPLOSS),--stoploss $(STOPLOSS),) \
		--size $(SIZE) \
		$(if $(MAX_TRADES),--max-trades $(MAX_TRADES),) \
		$(if $(MIN_ENTRY_SECS),--min-entry-secs $(MIN_ENTRY_SECS),) \
		$(if $(MIN_EXIT_SECS),--min-exit-secs $(MIN_EXIT_SECS),) \
		$(if $(MARKET_ORDER),--market-order,)

# Derive CLOB API credentials from PK in .env
creds:
	$(PYTHON) -c "from src.client import derive_creds; derive_creds()"

# Create builder API key (needed for deposit wallet management)
creds-builder:
	$(PYTHON) -c "from src.client import derive_builder_creds; derive_builder_creds()"

# One-time deposit wallet setup: deploy + approve pUSD allowances
setup-wallet:
	$(PYTHON) scripts/setup_deposit_wallet.py

# Step 1: verify network connectivity (no .env needed)
check-network:
	$(PYTHON) -c "from src.client import build_public_client; c = build_public_client(); m = c.get_sampling_simplified_markets(); print('Public API OK — sampled', len(m.get('data', [])), 'markets')"

# Step 2: verify .env credentials + on-chain proxy wallet pUSD balance
check-creds:
	$(PYTHON) scripts/check_creds.py

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true

