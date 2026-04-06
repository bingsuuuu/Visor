---
phase: 01-data-infrastructure
plan: "01"
subsystem: infra
tags: [python, setuptools, pyyaml, python-dotenv, duckdb, alpaca, structlog, pytest]

# Dependency graph
requires: []
provides:
  - src/apex package with 7 layer-based sub-packages (data, infra, sentiment, models, strategies, safety)
  - Settings dataclass loading secrets from .env via python-dotenv
  - load_config() and get_tickers() helpers for config.yaml
  - config.yaml with 9 tickers (3 source, 6 target) and backtest/session parameters
  - requirements.txt with all 15 Phase 1 pinned dependencies
  - Makefile with start, ingest, backtest, test, clean targets
  - .gitignore excluding secrets, logs, duckdb files, caches
affects: [01-02, 01-03, 01-04, 01-05, 01-06, all-phase-1-plans]

# Tech tracking
tech-stack:
  added: [setuptools>=68, pyyaml>=6.0, python-dotenv==1.2.2, duckdb==1.5.1, alpaca-py==0.43.2, yfinance==1.2.0, structlog==25.5.0, scikit-learn>=1.5, PyWavelets==1.9.0, statsmodels==0.14.6, pandas>=2.0, numpy>=1.26, joblib>=1.3, APScheduler>=3.10, pytest>=8.0]
  patterns: [src-layout PEP 517 packaging, frozen dataclass Settings for secrets, config.yaml + .env separation of static config vs runtime secrets]

key-files:
  created:
    - src/apex/__init__.py
    - src/apex/data/__init__.py
    - src/apex/infra/__init__.py
    - src/apex/sentiment/__init__.py
    - src/apex/models/__init__.py
    - src/apex/strategies/__init__.py
    - src/apex/safety/__init__.py
    - src/apex/config.py
    - config.yaml
    - requirements.txt
    - pyproject.toml
    - Makefile
    - .env.example
    - .gitignore
  modified: []

key-decisions:
  - "Frozen dataclass for Settings ensures immutability and prevents accidental mutation of secrets at runtime"
  - "All secret access centralised in Settings class — no direct os.environ calls outside config.py"
  - "config.yaml holds static operational config (tickers, backtest params); .env holds runtime secrets"
  - "src-layout chosen for clean import isolation during development and packaging"

patterns-established:
  - "Settings pattern: frozen dataclass + load_dotenv() at module import time"
  - "Config pattern: load_config() returns raw dict; get_tickers() provides filtered views"
  - "Sub-package docstrings document which phase populates them — future-phase signposting"

requirements-completed: [INF-09]

# Metrics
duration: 2min
completed: 2026-04-06
---

# Phase 1 Plan 01: Project Scaffold Summary

**src-layout Python package with frozen Settings dataclass, 9-ticker config.yaml, and Makefile command runner forming the importable foundation for all Phase 1 plans**

## Performance

- **Duration:** 2 min
- **Started:** 2026-04-06T14:43:47Z
- **Completed:** 2026-04-06T14:45:21Z
- **Tasks:** 2
- **Files modified:** 14

## Accomplishments
- Established importable `apex` package with 7 layer-based sub-packages (data, infra, sentiment, models, strategies, safety), each docstring-labelled with the phase that populates it
- Created Settings frozen dataclass as the sole path to secrets (ALPACA keys, Telegram tokens, DB path) via python-dotenv — no raw os.environ calls outside config.py
- Loaded config.yaml with all 9 tickers correctly tagged (3 source: AAPL/MSFT/GOOG, 6 target: NVDA/TSLA/AMD/AVGO/META/ORCL) and backtest/session parameters
- Makefile exposes `make start`, `make ingest`, `make backtest`, `make test`, `make clean` targets

## Task Commits

Each task was committed atomically:

1. **Task 1: Create project layout and package stubs** - `4a47a96` (feat)
2. **Task 2: Create Settings class, config.yaml, Makefile, and .env.example** - `97c53dc` (feat)

**Plan metadata:** _(docs commit — see below)_

## Files Created/Modified
- `src/apex/__init__.py` - Package root with APEX docstring
- `src/apex/data/__init__.py` - Data layer stub (Phase 1)
- `src/apex/infra/__init__.py` - Infrastructure stub (Phase 1)
- `src/apex/sentiment/__init__.py` - Sentiment stub (Phase 2)
- `src/apex/models/__init__.py` - ML models stub (Phase 3)
- `src/apex/strategies/__init__.py` - Trading strategies stub (Phase 3)
- `src/apex/safety/__init__.py` - Safety layer stub (Phase 5)
- `src/apex/config.py` - Settings dataclass + load_config() + get_tickers() helpers
- `config.yaml` - 9 tickers with source/target roles, backtest params, session config
- `requirements.txt` - 15 Phase 1 pinned dependencies
- `pyproject.toml` - PEP 517 src-layout packaging config
- `Makefile` - start, ingest, backtest, test, clean targets
- `.env.example` - Documents all 7 required environment variables
- `.gitignore` - Excludes .env, logs/, data/*.duckdb, __pycache__, .venv, dist

## Decisions Made
- Frozen dataclass for Settings ensures immutability — secrets cannot be accidentally mutated at runtime
- All secret access centralised in Settings class (no direct os.environ calls outside config.py) — enforced by code review pattern, not runtime guard
- config.yaml holds static operational config; .env holds runtime secrets — clear separation of concerns
- src-layout chosen for clean import isolation during development and packaging (PEP 517 standard)

## Deviations from Plan
None - plan executed exactly as written.

## Issues Encountered
None — both tasks executed cleanly on first attempt.

## User Setup Required
**External services require manual configuration.**

Before running `make start` or instantiating `Settings()`, create a `.env` file based on `.env.example`:

```
ALPACA_API_KEY=<your Alpaca paper API key>
ALPACA_SECRET_KEY=<your Alpaca paper secret key>
TELEGRAM_BOT_TOKEN=<your Telegram bot token>
TELEGRAM_CHAT_ID=<your Telegram chat ID>
LOG_LEVEL=INFO
APEX_DB_PATH=data/apex.duckdb
PAPER_TRADING=true
```

Note: `Settings()` will raise `KeyError` at instantiation if ALPACA_API_KEY, ALPACA_SECRET_KEY, TELEGRAM_BOT_TOKEN, or TELEGRAM_CHAT_ID are missing. The `load_config()` and `get_tickers()` functions do not require .env and can be used independently.

## Self-Check: PASSED

All 15 files confirmed present on disk. Both task commits (4a47a96, 97c53dc) confirmed in git log.

## Next Phase Readiness
- All Phase 1 plans can now `import apex` and `from apex.config import load_config, get_tickers`
- Plan 01-02 (DuckDB schema) can import from `apex.infra` sub-package
- Plan 01-03 (data ingestion) can import from `apex.data` sub-package
- No blockers — scaffold is complete and importable

---
*Phase: 01-data-infrastructure*
*Completed: 2026-04-06*
