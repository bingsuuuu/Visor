.PHONY: start ingest backtest test clean

PYTHONPATH := src

start:
	PYTHONPATH=$(PYTHONPATH) python -m apex.main

ingest:
	PYTHONPATH=$(PYTHONPATH) python -m apex.main --ingest-only

backtest:
	PYTHONPATH=$(PYTHONPATH) python -m apex.backtest

test:
	pytest src/ tests/ -v

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; true
