# Phase 1: Data Infrastructure - Research

**Researched:** 2026-04-03
**Domain:** Python data pipeline — DuckDB, Alpaca WebSocket, yfinance, preprocessing, backtesting, secrets, Telegram alerting
**Confidence:** HIGH (core stack verified via PyPI + official docs; pattern details MEDIUM where only WebSearch available)

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Project Structure
- **Layout:** src/ layout — `src/apex/` as the package root
- **Module organisation:** Layer-based — `data/`, `sentiment/`, `models/`, `strategies/`, `safety/`, `infra/` mirrors the 4-phase build sequence; each layer is a sub-package
- **Dependency management:** venv + `requirements.txt` (single file for Phase 1; phase-specific requirements added later as needed)
- **Command runner:** Makefile with targets: `make ingest`, `make backtest`, `make test`, `make start` — self-documenting, standard

#### Watchlist Configuration
- **Tickers:** All 9 from day 1 — NVDA, AAPL, META, MSFT, GOOG, TSLA, AMD, AVGO, ORCL
- **Storage:** `config.yaml` file (version-controlled, human-editable, no DB required)
- **Source/target tagging:** AAPL, MSFT, GOOG flagged as `role: source` in config; TSLA, NVDA, AMD, AVGO, META, ORCL flagged as `role: target` — Phase 3 DTW reads the same config without migration
- **Crypto:** Equities only in Phase 1. No crypto stubs — add in Phase 3 when Alpaca crypto integration is built

#### Operational Entrypoint
- **Session startup:** Single `python -m apex.main` (or `make start`) — runs pre-session analysis, triggers ingest, outputs staged signals summary
- **Session output:** Console summary printed to stdout + rows persisted to DuckDB — confirms pipeline is working (tickers processed, rows written, any errors)
- **Dry-run:** `--dry-run` flag supported — validates connectivity and data flow without writing to DB; useful during development
- **Backtesting:** Standalone via `make backtest` (or `python -m apex.backtest`) — run on demand, not part of daily session startup

#### Logging
- **Format:** Structured JSON logs — `{"level": "INFO", "event": "ingest_complete", "ticker": "NVDA", "rows": 390, "ts": "..."}` — machine-readable, smooth transition to cloud in Phase 3
- **Destination:** File (`logs/apex.log`) + stdout — monitor live and review after; logs/ excluded from version control
- **Verbosity control:** `LOG_LEVEL` env var in `.env` — `DEBUG` for dev, `INFO` for prod; consistent with dotenv setup
- **FinBERT inference logging:** Full inference timing and per-ticker scores logged at DEBUG level — visible when validating pipeline, suppressed at INFO

### Claude's Discretion
- Internal entrypoint design (argparse vs click, etc.)
- Exact Makefile target naming beyond the four agreed
- Log rotation policy
- How to handle no-data scenarios (holiday, API outage) in the pipeline runner

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| INF-01 | DuckDB OLAP warehouse with Snowflake schema (internal_factors, external_factors, sentiment_signals, trends_signals, macro_sentiment, signal_log), SQL-92 types only | DuckDB 1.5.1 Python API — CREATE TABLE, TIMESTAMP, DOUBLE, BIGINT types confirmed |
| INF-02 | All DB access via repository abstraction layer; no raw SQL in strategy code; migration to TimescaleDB requires only connection string change | Repository pattern — thin class wrapping DuckDB connection; interface contract established in Phase 1 |
| INF-03 | Real-time US equity data via Alpaca WebSocket (SIP) with exponential-backoff reconnect and yfinance fallback on disconnect | alpaca-py 0.43.2 StockDataStream with DataFeed.SIP; built-in reconnect lacks backoff — must implement wrapper |
| INF-04 | Historical daily OHLCV via Alpaca (5+ years) + yfinance one-time backfill for pre-2020; stored in DuckDB, never re-fetched | alpaca-py StockHistoricalDataClient.get_stock_bars + yfinance 1.2.0 download; idempotency via INSERT OR IGNORE |
| INF-05 | Z-score normalisation; parameters fitted on training window, frozen for inference, refit each retraining cycle | scikit-learn StandardScaler with fit/transform pattern; scaler persisted via joblib |
| INF-06 | ICA + Wavelet denoising as batch preprocessing on training data only (not at inference time) | scikit-learn FastICA; PyWavelets 1.9.0 for wavelet denoising |
| INF-07 | VIF analysis + correlation thresholding to reduce feature multicollinearity before model training | statsmodels 0.14.6 variance_inflation_factor function |
| INF-08 | Walk-forward backtest: 252-day train, 63-day test, 21-day step, min 4 periods; aggregate metrics with 0.025% commission | Custom walk-forward loop (scikit-learn TimeSeriesSplit is expanding-window only; fixed-window requires manual implementation) |
| INF-09 | All secrets via python-dotenv; .env excluded from VCS; abstraction layer allows migration to AWS Secrets Manager without code changes | python-dotenv 1.2.2 + Settings class abstraction pattern |
| INF-10 | Informational PDT counter (rolling 5-day day trades) displayed in Mode 1 Advisory — display only, no enforcement | Simple counter stored in DuckDB signal_log; query at session open |
| ALRT-01 | Telegram CRITICAL alerts: circuit breaker, MDD halt, WebSocket disconnect, LLM API failure, Mode 2 error | python-telegram-bot 22.7 Bot.send_message with async pattern |
| ALRT-02 | Telegram WARNING alerts: sentiment T+60, regime shift, retraining, rollback, DA veto rate deviation | Same bot instance; severity router dispatches by alert level |
| ALRT-03 | Telegram INFO alerts: session open summary, daily P&L at 16:05 ET, weekly digest Sunday | Scheduled via APScheduler or asyncio tasks integrated with bot loop |
| ALRT-04 | /halt suspends all signal generation and order placement; /status returns positions, P&L, active mode | python-telegram-bot CommandHandler; /halt sets a global asyncio.Event flag; /status queries DuckDB |
</phase_requirements>

---

## Summary

Phase 1 builds a greenfield Python data platform. The core stack is well-established: DuckDB 1.5.1 as the embedded OLAP warehouse, alpaca-py 0.43.2 for both historical and live market data, yfinance 1.2.0 as the offline fallback, scikit-learn + PyWavelets for preprocessing, and python-telegram-bot 22.7 for alerting. Every library is production-stable with active maintenance as of 2026-04.

The most critical architectural insight for this phase is that **alpaca-py's StockDataStream has no exponential backoff built in**. The reconnect loop fires immediately on disconnect — a production-grade wrapper with capped exponential backoff (1s → 2s → 4s → 60s max) must be hand-written around it. This is the single highest-risk implementation item. The yfinance fallback activation on disconnect is directly connected to this wrapper.

DuckDB's single-writer model is a design constraint, not a bug. Because all writes flow through a single Python process (the session runner), there is no multi-process write contention in Phase 1. The repository abstraction layer must use one shared connection object per process. The Snowflake schema (six tables as specified in INF-01) maps cleanly to DuckDB's columnar storage and benefits from the `INSERT OR IGNORE` pattern for idempotent upserts.

**Primary recommendation:** Use alpaca-py 0.43.2 + DuckDB 1.5.1 + python-telegram-bot 22.7 + structlog 25.5.0 as the Phase 1 stack. Implement the WebSocket reconnect wrapper first — it is the load-bearing piece everything else depends on.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| duckdb | 1.5.1 | Embedded OLAP warehouse, all data storage | Zero-server, columnar, SQL-92, single file; production-stable; replaces TimescaleDB cleanly via INF-02 abstraction |
| alpaca-py | 0.43.2 | Alpaca REST + WebSocket SDK (historical + live data) | Official Alpaca Python SDK; replaces deprecated alpaca-trade-api; Pydantic-typed responses |
| yfinance | 1.2.0 | Historical fallback + pre-2020 backfill | De-facto free Yahoo Finance client; bulk multi-ticker download; v1.0+ with official stable versioning |
| python-telegram-bot | 22.7 | Telegram bot for ALRT-01 through ALRT-04 | Fully async (asyncio-native), CommandHandler, Bot.send_message; supports all Telegram Bot API 9.5 features |
| python-dotenv | 1.2.2 | .env file loader, secrets abstraction base layer | 12-factor compatible; thin wrapper enabling cloud migration (INF-09); pairs with pydantic-settings |
| structlog | 25.5.0 | Structured JSON logging | Produces `{"level": ..., "event": ..., "ts": ...}` natively; LOG_LEVEL env var control; 40-70% lower CPU than stdlib logging |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| scikit-learn | >=1.5 | StandardScaler (INF-05), FastICA (INF-06), TimeSeriesSplit (INF-08) | All preprocessing and backtest split logic |
| PyWavelets | 1.9.0 | Wavelet denoising (INF-06) | Batch preprocessing on training data only |
| statsmodels | 0.14.6 | variance_inflation_factor for VIF analysis (INF-07) | Feature selection before model training |
| pandas | >=2.0 | DataFrame operations, time-indexed OHLCV | Data manipulation layer between API responses and DuckDB |
| numpy | >=1.26 | Numerical operations | Z-score calculations, correlation matrices |
| pyyaml | >=6.0 | config.yaml parsing | Watchlist and role config |
| joblib | >=1.3 | Scaler persistence (StandardScaler fitted parameters) | Freeze/reload Z-score parameters across retraining cycles |
| APScheduler | >=3.10 | Scheduled Telegram alerts (daily P&L at 16:05, weekly digest) | Cron-style jobs inside the async main loop |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| python-telegram-bot | aiogram | aiogram is faster and more ergonomic for complex bots, but python-telegram-bot has better documentation and the ALRT requirements are simple enough that its overhead doesn't matter |
| structlog | loguru | loguru is simpler to configure; structlog produces cleaner machine-readable JSON and is more production-aligned for cloud migration |
| APScheduler | asyncio.sleep loop | Hand-rolled scheduler works but loses cron expression support; APScheduler integrates cleanly with asyncio |
| yfinance | pandas-datareader | pandas-datareader is unmaintained; yfinance 1.2.0 is actively maintained and has the same Yahoo Finance data |

**Installation:**
```bash
pip install duckdb==1.5.1 alpaca-py==0.43.2 yfinance==1.2.0 python-telegram-bot==22.7 \
    python-dotenv==1.2.2 structlog==25.5.0 scikit-learn PyWavelets==1.9.0 \
    statsmodels==0.14.6 pandas numpy pyyaml joblib APScheduler
```

---

## Architecture Patterns

### Recommended Project Structure

```
src/
└── apex/
    ├── __init__.py
    ├── main.py              # entrypoint: python -m apex.main
    ├── backtest.py          # entrypoint: python -m apex.backtest
    ├── config.py            # Settings class wrapping python-dotenv + config.yaml
    ├── data/                # INF-01 through INF-07 — all data layer
    │   ├── __init__.py
    │   ├── repository.py    # INF-02: repository abstraction, one DuckDB connection
    │   ├── schema.py        # INF-01: CREATE TABLE statements for all 6 tables
    │   ├── ingest_live.py   # INF-03: Alpaca WebSocket with reconnect wrapper
    │   ├── ingest_historical.py  # INF-04: Alpaca REST + yfinance backfill
    │   ├── preprocessing.py # INF-05/06/07: StandardScaler, FastICA, Wavelet, VIF
    │   └── pdt_counter.py   # INF-10: rolling 5-day PDT query
    ├── infra/               # cross-cutting concerns (Phase 1 establishes these)
    │   ├── __init__.py
    │   ├── alerting.py      # ALRT-01 through ALRT-04: Telegram bot
    │   └── secrets.py       # INF-09: Settings abstraction layer
    ├── sentiment/           # empty stub — Phase 2
    ├── models/              # empty stub — Phase 3
    ├── strategies/          # empty stub — Phase 3
    └── safety/              # empty stub — Phase 5
config.yaml                  # watchlist, ticker roles, thresholds
.env                         # secrets (gitignored)
requirements.txt
Makefile
logs/                        # gitignored
data/
└── apex.duckdb             # DuckDB file (gitignored or explicitly excluded from VCS)
```

### Pattern 1: Repository Abstraction (INF-02)

**What:** A single class wraps the DuckDB connection. All read/write operations are methods on this class. No raw SQL appears outside this module.

**When to use:** Every data access, everywhere. No exceptions.

**Example:**
```python
# src/apex/data/repository.py
import duckdb
from pathlib import Path

class ApexRepository:
    """Single DuckDB connection for the process lifetime."""

    def __init__(self, db_path: str = "data/apex.duckdb"):
        self._conn = duckdb.connect(db_path)

    def upsert_ohlcv(self, df) -> int:
        """Insert OHLCV rows, skip duplicates. Returns rows written."""
        self._conn.execute("""
            INSERT OR IGNORE INTO internal_factors
            SELECT * FROM df
        """)
        return self._conn.fetchone()[0]

    def get_ohlcv(self, ticker: str, start, end):
        return self._conn.execute(
            "SELECT * FROM internal_factors WHERE ticker = ? AND ts BETWEEN ? AND ?",
            [ticker, start, end]
        ).df()

    def close(self):
        self._conn.close()
```

### Pattern 2: DuckDB Snowflake Schema (INF-01)

**What:** Six tables with SQL-92 types only (TIMESTAMP, DOUBLE, BIGINT, VARCHAR). No DuckDB-specific types that would break a TimescaleDB migration.

**When to use:** Schema creation on first run; idempotent (CREATE TABLE IF NOT EXISTS).

**Example:**
```python
# src/apex/data/schema.py
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS internal_factors (
    ticker    VARCHAR NOT NULL,
    ts        TIMESTAMP NOT NULL,
    open      DOUBLE,
    high      DOUBLE,
    low       DOUBLE,
    close     DOUBLE,
    volume    BIGINT,
    PRIMARY KEY (ticker, ts)
);

CREATE TABLE IF NOT EXISTS external_factors (
    ticker    VARCHAR NOT NULL,
    ts        TIMESTAMP NOT NULL,
    feature   VARCHAR NOT NULL,
    value     DOUBLE,
    PRIMARY KEY (ticker, ts, feature)
);

CREATE TABLE IF NOT EXISTS sentiment_signals (
    ticker    VARCHAR NOT NULL,
    ts        TIMESTAMP NOT NULL,
    source    VARCHAR NOT NULL,
    score     DOUBLE,
    PRIMARY KEY (ticker, ts, source)
);

CREATE TABLE IF NOT EXISTS trends_signals (
    ticker    VARCHAR NOT NULL,
    ts        TIMESTAMP NOT NULL,
    delta_7d  DOUBLE,
    PRIMARY KEY (ticker, ts)
);

CREATE TABLE IF NOT EXISTS macro_sentiment (
    ts        TIMESTAMP NOT NULL PRIMARY KEY,
    fg_score  DOUBLE
);

CREATE TABLE IF NOT EXISTS signal_log (
    signal_id       VARCHAR NOT NULL PRIMARY KEY,
    ts              TIMESTAMP NOT NULL,
    ticker          VARCHAR NOT NULL,
    strategy_type   VARCHAR,
    regime_state    VARCHAR,
    da_penalty      DOUBLE,
    veto_decision   BOOLEAN,
    operator_confirmed BOOLEAN,
    pnl_usd         DOUBLE
);
"""
```

### Pattern 3: WebSocket Reconnect Wrapper (INF-03)

**What:** alpaca-py's StockDataStream has no exponential backoff. Its internal reconnect loop fires immediately on disconnect. Wrap it with a supervisor that tracks disconnect events and applies capped backoff before restarting.

**When to use:** Always. The bare StockDataStream must never be used directly in production.

**Example:**
```python
# src/apex/data/ingest_live.py
import asyncio
import structlog
from alpaca.data.live import StockDataStream
from alpaca.data.enums import DataFeed

log = structlog.get_logger()

class ReconnectingStream:
    """Wraps StockDataStream with exponential backoff + yfinance fallback."""

    MAX_BACKOFF = 60
    INITIAL_BACKOFF = 1

    def __init__(self, api_key, secret_key, on_bar, tickers, on_fallback):
        self._api_key = api_key
        self._secret_key = secret_key
        self._on_bar = on_bar
        self._tickers = tickers
        self._on_fallback = on_fallback  # called when disconnect > MAX_BACKOFF
        self._backoff = self.INITIAL_BACKOFF

    async def run(self):
        while True:
            try:
                stream = StockDataStream(
                    self._api_key, self._secret_key, feed=DataFeed.SIP
                )
                stream.subscribe_bars(self._on_bar, *self._tickers)
                self._backoff = self.INITIAL_BACKOFF  # reset on successful connect
                log.info("websocket_connected", feed="SIP")
                await stream._run_forever()  # blocks until disconnect
            except Exception as e:
                log.warning("websocket_disconnected", error=str(e), backoff=self._backoff)
                if self._backoff >= self.MAX_BACKOFF:
                    log.critical("websocket_fallback_activated")
                    await self._on_fallback()
                await asyncio.sleep(self._backoff)
                self._backoff = min(self._backoff * 2, self.MAX_BACKOFF)
```

**Note:** `_run_forever` is an internal method. If alpaca-py changes internals, use `stream.run()` in a thread via `asyncio.to_thread()` instead.

### Pattern 4: Secrets Abstraction (INF-09)

**What:** A Settings class reads from .env via python-dotenv. All code imports Settings, never `os.environ` directly. Migrating to AWS Secrets Manager means only changing Settings internals.

**Example:**
```python
# src/apex/infra/secrets.py
from dataclasses import dataclass
from dotenv import load_dotenv
import os

load_dotenv()

@dataclass(frozen=True)
class Settings:
    alpaca_api_key: str = os.environ["ALPACA_API_KEY"]
    alpaca_secret_key: str = os.environ["ALPACA_SECRET_KEY"]
    telegram_bot_token: str = os.environ["TELEGRAM_BOT_TOKEN"]
    telegram_chat_id: str = os.environ["TELEGRAM_CHAT_ID"]
    log_level: str = os.environ.get("LOG_LEVEL", "INFO")
    db_path: str = os.environ.get("APEX_DB_PATH", "data/apex.duckdb")

settings = Settings()
```

### Pattern 5: Telegram Bot with /halt and /status (ALRT-01 to ALRT-04)

**What:** python-telegram-bot 22.7 runs in a separate asyncio task alongside the ingest loop. A shared asyncio.Event called `halt_event` coordinates between the bot handler and the main trading loop.

**Example:**
```python
# src/apex/infra/alerting.py
import asyncio
from telegram import Bot, Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes
import structlog

log = structlog.get_logger()
halt_event = asyncio.Event()

async def send_alert(bot: Bot, chat_id: str, level: str, message: str):
    prefix = {"CRITICAL": "CRITICAL", "WARNING": "WARNING", "INFO": "INFO"}.get(level, "INFO")
    await bot.send_message(chat_id=chat_id, text=f"[{prefix}] {message}")

async def halt_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    halt_event.set()
    log.critical("halt_command_received")
    await update.message.reply_text("HALT: All signal generation suspended.")

async def status_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # query DuckDB via repository, format status string
    await update.message.reply_text("Status: [positions / P&L / mode here]")

def build_bot(token: str):
    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("halt", halt_handler))
    app.add_handler(CommandHandler("status", status_handler))
    return app
```

### Pattern 6: Walk-Forward Backtest (INF-08)

**What:** scikit-learn's TimeSeriesSplit uses an expanding training window — not a fixed 252-day window. INF-08 requires a fixed 252-day train + 63-day test + 21-day step. Implement this manually.

**When to use:** `make backtest` target only. Never in the live session path.

**Example:**
```python
# src/apex/backtest.py
import pandas as pd
import numpy as np

def walk_forward_windows(df: pd.DataFrame, train_days=252, test_days=63, step_days=21):
    """Yields (train_df, test_df) tuples for walk-forward validation."""
    n = len(df)
    start = 0
    windows = []
    while start + train_days + test_days <= n:
        train = df.iloc[start:start + train_days]
        test = df.iloc[start + train_days:start + train_days + test_days]
        windows.append((train, test))
        start += step_days
    assert len(windows) >= 4, f"Need >=4 test periods, got {len(windows)}"
    return windows

COMMISSION = 0.00025  # 0.025%

def apply_commission(returns: np.ndarray) -> np.ndarray:
    return returns - COMMISSION
```

### Anti-Patterns to Avoid

- **Raw SQL outside repository.py:** Any `conn.execute("SELECT ...")` outside the repository class breaks the INF-02 contract. If it's in a strategy or model file, it's wrong.
- **Using TimeSeriesSplit for walk-forward:** TimeSeriesSplit expands the training window cumulatively. INF-08 requires a fixed 252-day rolling window. Use the manual `walk_forward_windows()` function above.
- **Direct os.environ access:** Never `os.environ["ALPACA_API_KEY"]` in strategy code. Import `settings` from `apex.infra.secrets` instead.
- **Bare StockDataStream in production:** Always use the `ReconnectingStream` wrapper. The bare stream silently drops reconnects with no backoff.
- **DuckDB multi-process writes:** Never open the same .duckdb file from two processes simultaneously. DuckDB 1.5.1 supports one writer process. All writes go through the single session runner.
- **yfinance without rate-limiting:** Bulk-fetching all 9 tickers in a tight loop will trigger Yahoo rate limits. Use `yf.download(tickers, group_by='ticker')` for multi-ticker batches.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Structured JSON logging | Custom dict formatter | structlog 25.5.0 | Handles timestamps, levels, context binding, exception serialization, dual output (file + stdout) |
| WebSocket client | Raw websockets loop | alpaca-py StockDataStream | Handles auth handshake, subscription protocol, Alpaca-specific message parsing |
| Historical data pagination | Manual API cursor loop | alpaca-py get_stock_bars with auto-pagination | Alpaca API paginates internally; SDK handles transparently |
| .env parsing | Manual file reader | python-dotenv 1.2.2 | Handles quoting, interpolation, override logic, multi-env file loading |
| Wavelet threshold selection | Visu-shrink math | PyWavelets threshold_abs/threshold_rel | VisuShrink and BayesShrink are non-trivial statistical estimators |
| VIF iteration | Manual regression loop | statsmodels variance_inflation_factor | Handles numerical stability, collinear matrix edge cases |
| Telegram message sending | Raw HTTP requests to Telegram API | python-telegram-bot Bot.send_message | Handles rate limits, retries, HTML/Markdown parsing modes, async |
| Scaler persistence | Pickle of numpy arrays | joblib.dump / joblib.load with StandardScaler | joblib handles numpy's memory-mapped arrays correctly; pickle does not guarantee cross-version compatibility |

**Key insight:** Every problem in this phase has a maintained, battle-tested library. The only "build" work is the WebSocket reconnect supervisor and the fixed-window walk-forward loop — those are the only two things the standard stack does not provide.

---

## Common Pitfalls

### Pitfall 1: alpaca-py StockDataStream has no exponential backoff

**What goes wrong:** On disconnect, the internal loop restarts immediately with no delay. If the Alpaca endpoint is down, the client hammers the server with reconnect attempts, burns through rate limits, and generates log noise. The yfinance fallback never activates because there is no "give up after N attempts" logic.

**Why it happens:** The `DataStream._run_forever()` method catches exceptions and loops with `await asyncio.sleep(0)` — effectively no delay.

**How to avoid:** Use the `ReconnectingStream` wrapper (see Code Examples). Track backoff state externally. Activate the yfinance fallback when backoff exceeds MAX_BACKOFF.

**Warning signs:** Logs showing rapid-fire `"websocket_disconnected"` entries with no gaps between timestamps.

### Pitfall 2: DuckDB single-writer violated by background thread

**What goes wrong:** If the Alpaca WebSocket callback writes to DuckDB in a background thread while the main thread also queries, you get `TransactionContext Error: cannot start a transaction within a transaction` or silent data corruption.

**Why it happens:** DuckDB's Python connection object is not thread-safe across threads. The WebSocket handler runs in its own asyncio event loop but can be called from a thread pool executor if `asyncio.to_thread` is used.

**How to avoid:** All DuckDB writes must go through a single asyncio queue. The WebSocket handler puts data into an `asyncio.Queue`; a single async consumer task drains the queue and calls the repository. No direct DuckDB writes from callbacks.

**Warning signs:** `TransactionContext` exceptions in logs, or rows sporadically missing from DuckDB after an ingest session.

### Pitfall 3: TimeSeriesSplit does not implement INF-08 correctly

**What goes wrong:** Using `sklearn.model_selection.TimeSeriesSplit(n_splits=4)` produces an expanding training window where each fold adds all previous data. INF-08 requires a fixed 252-day window.

**Why it happens:** TimeSeriesSplit's documentation uses the word "walk-forward" but its default behavior is expanding, not rolling.

**How to avoid:** Use the manual `walk_forward_windows()` function. Verify the minimum 4 test periods assertion fires during development.

**Warning signs:** First fold has 63 training rows, last fold has 1500+ training rows — that is TimeSeriesSplit behavior, not INF-08 behavior.

### Pitfall 4: yfinance rate limiting on bulk backfill

**What goes wrong:** Fetching 9 tickers individually in a for-loop with `yf.Ticker(t).history()` triggers Yahoo Finance rate limiting after 5-10 requests. The backfill job fails silently mid-way through.

**Why it happens:** yfinance uses Yahoo's undocumented API. Rapid sequential requests from the same IP hit the rate limit.

**How to avoid:** Use `yf.download(tickers=TICKERS_LIST, period="max", group_by='ticker', threads=True)` to batch-fetch all tickers in one call. Add a check that the returned DataFrame has data before writing to DuckDB.

**Warning signs:** Only 3 of 9 tickers have historical data in DuckDB after a backfill run.

### Pitfall 5: INSERT OR IGNORE requires a PRIMARY KEY defined on the table

**What goes wrong:** `INSERT OR IGNORE` silently inserts duplicates if there is no PRIMARY KEY or UNIQUE constraint on the table.

**Why it happens:** DuckDB's INSERT OR IGNORE only skips rows that violate a constraint. Without a constraint, all rows are inserted.

**How to avoid:** Define `PRIMARY KEY (ticker, ts)` on the internal_factors table (and equivalent composite PKs on others). Verify with `SHOW TABLES` + `DESCRIBE internal_factors` after schema creation.

**Warning signs:** Row count grows without bound; querying for a specific (ticker, ts) pair returns duplicates.

### Pitfall 6: python-telegram-bot v22 requires Python 3.10+

**What goes wrong:** Installing python-telegram-bot 22.7 on Python 3.9 fails with dependency errors.

**Why it happens:** The library adopted Python 3.10+ features (match statements, union type hints) starting from v20.

**How to avoid:** Create the venv with Python 3.11+. PyWavelets 1.9.0 also requires Python >=3.11.

**Warning signs:** `pip install` errors on import of `telegram.ext`.

### Pitfall 7: Alpaca SIP feed requires a paid subscription

**What goes wrong:** `StockDataStream(api_key, secret_key, feed=DataFeed.SIP)` raises HTTP 403 on a free Alpaca account.

**Why it happens:** SIP (Securities Information Processor) consolidated feed requires an Alpaca Unlimited subscription. Free accounts get the IEX feed (DataFeed.IEX).

**How to avoid:** Confirm subscription tier before coding. If using paper trading with a free account, use `DataFeed.IEX` for development and switch to `DataFeed.SIP` when upgraded. The feed parameter is the only change.

**Warning signs:** `403 Forbidden` or `insufficient subscription` error on WebSocket connect.

---

## Code Examples

Verified patterns from official sources:

### DuckDB — Connect and Create Schema
```python
# Source: https://duckdb.org/docs/current/connect/concurrency
import duckdb

conn = duckdb.connect("data/apex.duckdb")
conn.execute(SCHEMA_SQL)  # CREATE TABLE IF NOT EXISTS for all 6 tables
```

### Alpaca Historical Bars — Multi-Ticker
```python
# Source: https://alpaca.markets/sdks/python/api_reference/data/stock/historical.html
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from datetime import datetime

client = StockHistoricalDataClient(api_key, secret_key)
request = StockBarsRequest(
    symbol_or_symbols=["NVDA", "AAPL", "META"],
    timeframe=TimeFrame.Day,
    start=datetime(2019, 1, 1),
    end=datetime.now()
)
bars = client.get_stock_bars(request)
df = bars.df  # multi-index DataFrame (symbol, timestamp)
```

### yfinance Bulk Backfill (pre-2020)
```python
# Source: https://github.com/ranaroussi/yfinance
import yfinance as yf

TICKERS = ["NVDA", "AAPL", "META", "MSFT", "GOOG", "TSLA", "AMD", "AVGO", "ORCL"]
df = yf.download(
    tickers=TICKERS,
    start="2015-01-01",
    end="2019-12-31",
    group_by="ticker",
    auto_adjust=True,
    threads=True
)
```

### Telegram Bot — Send Alert
```python
# Source: https://python-telegram-bot.org/ (v22.7)
from telegram import Bot

async def send_critical(bot: Bot, chat_id: str, message: str):
    await bot.send_message(
        chat_id=chat_id,
        text=f"[CRITICAL] {message}",
        parse_mode="HTML"
    )
```

### Telegram Bot — /halt and /status commands
```python
# Source: https://docs.python-telegram-bot.org/en/stable/telegram.ext.application.html
from telegram.ext import ApplicationBuilder, CommandHandler

async def halt_handler(update, context):
    halt_event.set()  # asyncio.Event shared with main loop
    await update.message.reply_text("HALT activated.")

app = ApplicationBuilder().token(token).build()
app.add_handler(CommandHandler("halt", halt_handler))
app.add_handler(CommandHandler("status", status_handler))
app.run_polling()  # blocks; or run_polling(close_loop=False) for asyncio integration
```

### scikit-learn — Z-score Normalisation (INF-05)
```python
# Source: https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.StandardScaler.html
from sklearn.preprocessing import StandardScaler
import joblib

# Fit on training window only
scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)
joblib.dump(scaler, "models/scaler.joblib")

# Inference: load frozen scaler
scaler = joblib.load("models/scaler.joblib")
X_inference_scaled = scaler.transform(X_inference)
```

### FastICA + PyWavelets — Batch Preprocessing (INF-06)
```python
# Sources: sklearn.decomposition.FastICA, PyWavelets pywt.wavedec
from sklearn.decomposition import FastICA
import pywt
import numpy as np

# ICA
ica = FastICA(n_components=X_train.shape[1], whiten='unit-variance', random_state=42)
X_ica = ica.fit_transform(X_train)

# Wavelet denoising per component
def wavelet_denoise(signal, wavelet='db4', level=1):
    coeffs = pywt.wavedec(signal, wavelet, mode='per', level=level)
    sigma = np.median(np.abs(coeffs[-1])) / 0.6745
    uthresh = sigma * np.sqrt(2 * np.log(len(signal)))
    coeffs[1:] = [pywt.threshold(c, uthresh, mode='soft') for c in coeffs[1:]]
    return pywt.waverec(coeffs, wavelet, mode='per')

X_denoised = np.apply_along_axis(wavelet_denoise, 0, X_ica)
```

### VIF Feature Selection (INF-07)
```python
# Source: https://www.statsmodels.org/dev/generated/statsmodels.stats.outliers_influence.variance_inflation_factor.html
from statsmodels.stats.outliers_influence import variance_inflation_factor
import pandas as pd

def drop_high_vif(df: pd.DataFrame, threshold: float = 5.0) -> pd.DataFrame:
    while True:
        vifs = pd.Series(
            [variance_inflation_factor(df.values, i) for i in range(df.shape[1])],
            index=df.columns
        )
        max_vif = vifs.max()
        if max_vif < threshold:
            break
        df = df.drop(columns=[vifs.idxmax()])
    return df
```

### structlog — JSON Logger Setup
```python
# Source: https://www.structlog.org/en/stable/logging-best-practices.html
import structlog
import logging
import os

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")

structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.stdlib.add_log_level,
        structlog.processors.JSONRenderer()
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    logger_factory=structlog.stdlib.LoggerFactory(),
)
logging.basicConfig(level=LOG_LEVEL)

log = structlog.get_logger()
log.info("ingest_complete", ticker="NVDA", rows=390)
# Output: {"event": "ingest_complete", "level": "info", "ticker": "NVDA", "rows": 390, "timestamp": "..."}
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| alpaca-trade-api-python | alpaca-py 0.43.2 | 2022–2023 | Old SDK deprecated; alpaca-py is the official replacement with Pydantic-typed responses |
| pandas-datareader | yfinance 1.2.0 | 2020+ | pandas-datareader Yahoo Finance backend broken; yfinance is the maintained replacement |
| python-telegram-bot v13 sync API | python-telegram-bot v22 async | 2022 (v20) | Complete rewrite to asyncio; all handlers must be async; ApplicationBuilder replaces Updater |
| logging stdlib only | structlog | Ongoing | stdlib logging requires manual JSON formatting; structlog is native structured |
| DuckDB 0.x | DuckDB 1.5.1 | 2024–2026 | Stable 1.x API; MERGE statement added in 1.4; INSERT OR REPLACE stable; production-ready |

**Deprecated/outdated:**
- `alpaca-trade-api`: Do not use. Deprecated. Only alpaca-py is supported.
- `python-telegram-bot` v13 `Updater` pattern: Replaced by `ApplicationBuilder` in v20+. v22 requires Python 3.10+.
- `pandas-datareader` for Yahoo Finance: Backend is broken/unmaintained. Use yfinance.
- `sklearn.model_selection.TimeSeriesSplit` as a walk-forward backtest: Expanding window only — does not implement a fixed-window rolling backtest.

---

## Open Questions

1. **SIP feed subscription tier**
   - What we know: SIP feed requires a paid Alpaca subscription; free accounts only get IEX
   - What's unclear: Whether the operator's Alpaca account has an Unlimited subscription
   - Recommendation: Confirm before Phase 1 implementation. Use `DataFeed.IEX` for development; switch feed parameter when confirmed. The code change is one line.

2. **alpaca-py internal WebSocket reconnect API stability**
   - What we know: The reconnect wrapper calls `stream._run_forever()` which is an internal method. The official `stream.run()` blocks the thread.
   - What's unclear: Whether `_run_forever` (prefixed with `_`) is stable across alpaca-py minor versions
   - Recommendation: Use `asyncio.to_thread(stream.run)` as the safer alternative — wraps the blocking `run()` in a thread executor, avoids relying on internal APIs. Slightly more complex but forward-compatible.

3. **DuckDB file location and gitignore policy**
   - What we know: The .duckdb file grows with data; should not be in VCS
   - What's unclear: Whether to put the file in `data/` (new directory) or project root
   - Recommendation: `data/apex.duckdb` in a `data/` directory that is gitignored. Keep `data/` directory tracked but contents gitignored via `data/*.duckdb` in .gitignore.

4. **APScheduler vs asyncio task for scheduled Telegram alerts**
   - What we know: ALRT-03 requires daily P&L at 16:05 ET and weekly Sunday digest
   - What's unclear: Whether APScheduler 3.x integrates cleanly with python-telegram-bot v22's asyncio event loop
   - Recommendation: For Phase 1, use `asyncio.create_task` with `asyncio.sleep` for the scheduled alerts — simpler, zero additional dependency, sufficient for two scheduled events. APScheduler is justified only if the schedule grows complex.

---

## Sources

### Primary (HIGH confidence)
- https://pypi.org/project/duckdb/ — DuckDB 1.5.1 confirmed current version
- https://pypi.org/project/alpaca-py/ — alpaca-py 0.43.2 confirmed current version
- https://pypi.org/project/python-telegram-bot/ — python-telegram-bot 22.7, Python 3.10+ requirement
- https://pypi.org/project/yfinance/ — yfinance 1.2.0 confirmed, v1.0 milestone Dec 2025
- https://pypi.org/project/python-dotenv/ — python-dotenv 1.2.2 confirmed
- https://pypi.org/project/structlog/ — structlog 25.5.0 confirmed
- https://pypi.org/project/PyWavelets/ — PyWavelets 1.9.0, requires Python >=3.11
- https://pypi.org/project/statsmodels/ — statsmodels 0.14.6 confirmed
- https://duckdb.org/docs/current/connect/concurrency — single-writer model confirmed
- https://alpaca.markets/sdks/python/api_reference/data/stock/live.html — StockDataStream API, DataFeed.SIP parameter confirmed
- https://github.com/alpacahq/alpaca-py/blob/master/alpaca/data/live/websocket.py — reconnect has no exponential backoff confirmed

### Secondary (MEDIUM confidence)
- https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html — TimeSeriesSplit is expanding window, verified
- https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.FastICA.html — FastICA API confirmed
- https://www.statsmodels.org/dev/generated/statsmodels.stats.outliers_influence.variance_inflation_factor.html — VIF function confirmed
- https://www.structlog.org/en/stable/logging-best-practices.html — structlog JSON config pattern confirmed
- https://docs.python-telegram-bot.org/en/stable/telegram.ext.application.html — ApplicationBuilder + CommandHandler pattern confirmed

### Tertiary (LOW confidence)
- WebSearch finding: Alpaca SIP feed requires paid subscription — verified via multiple forum posts but not from an official Alpaca pricing page
- WebSearch finding: yfinance rate limiting with sequential per-ticker requests — from community guidance, not official docs

---

## Metadata

**Confidence breakdown:**
- Standard stack (versions): HIGH — all versions verified via PyPI
- Architecture patterns: HIGH — DuckDB single-writer, alpaca-py API, PTB v22 ApplicationBuilder all confirmed from official sources
- WebSocket reconnect behavior: HIGH — confirmed by reading alpaca-py source code directly
- Walk-forward backtest pattern: HIGH — scikit-learn TimeSeriesSplit behavior verified from official docs; fixed-window manual implementation is established practice
- Pitfalls: MEDIUM — most derived from official source verification; SIP subscription tier is LOW (forum-only)

**Research date:** 2026-04-03
**Valid until:** 2026-05-03 (30 days — stack is stable; alpaca-py versions move faster, re-verify if >60 days)
