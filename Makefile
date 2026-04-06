.PHONY: start ingest backtest test clean

start:
	python -m apex.main

ingest:
	python -m apex.main --ingest-only

backtest:
	python -m apex.backtest

test:
	pytest src/ tests/ -v

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; true
