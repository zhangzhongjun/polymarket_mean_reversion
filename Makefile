PYTHON := venv/bin/python
PIP    := venv/bin/pip

.PHONY: install test backtest trade clean

install: venv
	$(PIP) install -r requirements.txt

venv:
	python3 -m venv venv

test:
	venv/bin/pytest tests/ -v

# Single-param backtest (edit values or override: make backtest THRESHOLD=0.15)
THRESHOLD ?= 0.20
PROFIT    ?= 0.50
STOPLOSS  ?=
MARKETS   ?= 50
DAYS      ?= 7

backtest:
	$(PYTHON) scripts/backtest.py \
		--threshold $(THRESHOLD) \
		--profit $(PROFIT) \
		$(if $(STOPLOSS),--stoploss $(STOPLOSS),) \
		--markets $(MARKETS) \
		--days $(DAYS)

# Full 60-combination grid scan
grid:
	$(PYTHON) scripts/backtest.py --markets $(MARKETS) --days $(DAYS)

# Live trader (requires .env with credentials)
SIZE ?= 100
trade:
	$(PYTHON) scripts/trade.py \
		--threshold $(THRESHOLD) \
		--profit $(PROFIT) \
		$(if $(STOPLOSS),--stoploss $(STOPLOSS),) \
		--size $(SIZE)

# Derive CLOB API credentials from PK in .env
creds:
	$(PYTHON) -c "from src.client import derive_creds; derive_creds()"

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
