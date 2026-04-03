# Phase 1: Data Infrastructure - Context

**Gathered:** 2026-04-03
**Status:** Ready for planning

<domain>
## Phase Boundary

Build the complete local data foundation: DuckDB warehouse with full schema, Alpaca WebSocket live ingest, historical data pipeline, Z-score normalisation + ICA/Wavelet denoising + MRM preprocessing, walk-forward backtesting harness, secrets management, informational PDT display, and Telegram alerting. No trading logic, no ML models, no sentiment scoring — pure infrastructure verified end-to-end in paper trading.

</domain>

<decisions>
## Implementation Decisions

### Project Structure
- **Layout:** src/ layout — `src/apex/` as the package root
- **Module organisation:** Layer-based — `data/`, `sentiment/`, `models/`, `strategies/`, `safety/`, `infra/` mirrors the 4-phase build sequence; each layer is a sub-package
- **Dependency management:** venv + `requirements.txt` (single file for Phase 1; phase-specific requirements added later as needed)
- **Command runner:** Makefile with targets: `make ingest`, `make backtest`, `make test`, `make start` — self-documenting, standard

### Watchlist Configuration
- **Tickers:** All 9 from day 1 — NVDA, AAPL, META, MSFT, GOOG, TSLA, AMD, AVGO, ORCL
- **Storage:** `config.yaml` file (version-controlled, human-editable, no DB required)
- **Source/target tagging:** AAPL, MSFT, GOOG flagged as `role: source` in config; TSLA, NVDA, AMD, AVGO, META, ORCL flagged as `role: target` — Phase 3 DTW reads the same config without migration
- **Crypto:** Equities only in Phase 1. No crypto stubs — add in Phase 3 when Alpaca crypto integration is built

### Operational Entrypoint
- **Session startup:** Single `python -m apex.main` (or `make start`) — runs pre-session analysis, triggers ingest, outputs staged signals summary
- **Session output:** Console summary printed to stdout + rows persisted to DuckDB — confirms pipeline is working (tickers processed, rows written, any errors)
- **Dry-run:** `--dry-run` flag supported — validates connectivity and data flow without writing to DB; useful during development
- **Backtesting:** Standalone via `make backtest` (or `python -m apex.backtest`) — run on demand, not part of daily session startup

### Logging
- **Format:** Structured JSON logs — `{"level": "INFO", "event": "ingest_complete", "ticker": "NVDA", "rows": 390, "ts": "..."}` — machine-readable, smooth transition to cloud in Phase 3
- **Destination:** File (`logs/apex.log`) + stdout — monitor live and review after; logs/ excluded from version control
- **Verbosity control:** `LOG_LEVEL` env var in `.env` — `DEBUG` for dev, `INFO` for prod; consistent with dotenv setup
- **FinBERT inference logging:** Full inference timing and per-ticker scores logged at DEBUG level — visible when validating pipeline, suppressed at INFO

### Claude's Discretion
- Internal entrypoint design (argparse vs click, etc.)
- Exact Makefile target naming beyond the four agreed
- Log rotation policy
- How to handle no-data scenarios (holiday, API outage) in the pipeline runner

</decisions>

<specifics>
## Specific Ideas

- The layer-based module structure (data/, sentiment/, models/, strategies/, safety/, infra/) should mirror the PRD's 4-phase build order — makes it obvious where Phase 2, 3, 4 code will live even though those modules are empty stubs in Phase 1
- `config.yaml` should include the source/target ticker roles from day 1 so Phase 3 ML doesn't need a config migration
- Dry-run mode is a dev ergonomics requirement — the pipeline should be runnable without API keys or a live Alpaca connection for CI/testing purposes

</specifics>

<code_context>
## Existing Code Insights

### Reusable Assets
- None — greenfield project, no existing code

### Established Patterns
- None yet — Phase 1 establishes the patterns all future phases will follow

### Integration Points
- DuckDB warehouse is the central integration point for all future phases
- `config.yaml` watchlist config is read by every future phase
- Repository abstraction layer (INF-010) is the DB integration contract for Phases 2–6
- `.env` / `config.yaml` pattern established here is reused by all future phases

</code_context>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 01-data-infrastructure*
*Context gathered: 2026-04-03*
