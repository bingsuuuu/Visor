---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
current_plan: 5 of 6
status: unknown
stopped_at: Completed 01-04-PLAN.md (data ingest pipelines — Alpaca WebSocket live stream + historical bulk loader)
last_updated: "2026-04-08T15:29:59.210Z"
progress:
  total_phases: 1
  completed_phases: 0
  total_plans: 6
  completed_plans: 5
---

# STATE.md — APEX

## Project Reference

See: .planning/PROJECT.md (updated 2026-04-03)

**Core value:** Consistent, rules-enforced capital preservation — the system is the discipline, and every layer of ML complexity exists to produce one clean output: trade or no trade, and at what size.
**Current focus:** Phase 1 — Data Infrastructure (in progress, plan 01 complete)

## Current Status

**Milestone:** v1.0 — Full build
**Active phase:** Phase 1 — Data Infrastructure
**Current Plan:** 5 of 6
**Last action:** Completed 01-05 (preprocessing pipeline — Z-score normalisation, ICA+Wavelet denoising, VIF feature selection)

## Phase Progress

| Phase | Status | Started | Completed |
|-------|--------|---------|-----------|
| 1. Data Infrastructure | In Progress | 2026-04-06 | - |
| 2. Sentiment Pipeline | Not started | - | - |
| 3. Logic Engine | Not started | - | - |
| 4. Intelligence Layer | Not started | - | - |
| 5. Safety Layer | Not started | - | - |
| 6. Autonomous Unlock | Not started | - | - |

## Last Session

**Stopped at:** Completed 01-04-PLAN.md (data ingest pipelines — Alpaca WebSocket live stream + historical bulk loader)
**Resume file:** None

## Next Action

Execute 01-06-PLAN.md — next plan in phase 1 data infrastructure.

## Decisions

- **[01-01]** Frozen dataclass for Settings ensures immutability; secrets cannot be accidentally mutated at runtime
- **[01-01]** All secret access centralised in Settings class — no direct os.environ calls outside config.py
- **[01-01]** config.yaml holds static operational config; .env holds runtime secrets — clean separation of concerns
- **[01-01]** src-layout (PEP 517) chosen for clean import isolation during development and packaging
- **[01-02]** SQL-92 types only (VARCHAR, TIMESTAMP, DOUBLE, BIGINT, BOOLEAN) ensures TimescaleDB migration is a connection-string swap
- **[01-02]** Single DuckDB connection per process (single-writer model) — all access routed through ApexRepository
- **[01-02]** INSERT OR IGNORE deduplication chosen over UPSERT to avoid unintentional overwrites of historical data
- **[01-02]** Repository pattern enforced — no raw conn.execute() outside schema.py and repository.py
- [Phase 01-03]: secrets.py re-exports Settings from config.py — single source of truth, no duplication
- [Phase 01-03]: halt_event is module-level asyncio.Event so any importer can check is_set() without coupling to the bot
- [Phase 01-03]: send_alert() swallows all Telegram exceptions — alert failures must never crash the main trading loop
- **[01-04]** Backoff resets only after clean stream.run() return — not on connection attempt — ensures doubling persists through rapid reconnects
- **[01-04]** asyncio.Queue pattern: all DuckDB writes from WebSocket callbacks go through queue drained by single consumer coroutine
- **[01-04]** yfinance_backfill uses one batched yf.download() call for all tickers — not a per-ticker loop
- [Phase 01-05]: Scaler fit-once-freeze: StandardScaler fitted on training window only; inference always uses load_scaler() + transform_features() to prevent data leakage
- [Phase 01-05]: ICA batch guard: ValueError raised when row count < 2 * n_components to prevent silent ICA failure on small inference batches
- [Phase 01-05]: All preprocessing functions are pure (copy-on-write) — no DataFrame mutation, enabling safe reuse in any context

## Performance Metrics

| Phase | Plan | Duration | Tasks | Files |
|-------|------|----------|-------|-------|
| 01 | 01 | 2min | 2 | 14 |
| 01 | 02 | 12min | 2 | 4 |

---
*Initialized: 2026-04-03*
*Last updated: 2026-04-06T15:00:00Z*
| Phase 01 P03 | 321s | 2 tasks | 5 files |
| 01 | 04 | 12min | 2 | 4 |
| Phase 01 P05 | 8 | 2 tasks | 2 files |

