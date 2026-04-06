# STATE.md — APEX

## Project Reference

See: .planning/PROJECT.md (updated 2026-04-03)

**Core value:** Consistent, rules-enforced capital preservation — the system is the discipline, and every layer of ML complexity exists to produce one clean output: trade or no trade, and at what size.
**Current focus:** Phase 1 — Data Infrastructure (in progress, plan 01 complete)

## Current Status

**Milestone:** v1.0 — Full build
**Active phase:** Phase 1 — Data Infrastructure
**Current Plan:** 3 of 6
**Last action:** Completed 01-02 (DuckDB schema and repository layer)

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

**Stopped at:** Completed 01-02-PLAN.md (DuckDB schema and repository layer)
**Resume file:** .planning/phases/01-data-infrastructure/01-03-PLAN.md

## Next Action

Execute 01-03-PLAN.md — next plan in phase 1 data infrastructure.

## Decisions

- **[01-01]** Frozen dataclass for Settings ensures immutability; secrets cannot be accidentally mutated at runtime
- **[01-01]** All secret access centralised in Settings class — no direct os.environ calls outside config.py
- **[01-01]** config.yaml holds static operational config; .env holds runtime secrets — clean separation of concerns
- **[01-01]** src-layout (PEP 517) chosen for clean import isolation during development and packaging
- **[01-02]** SQL-92 types only (VARCHAR, TIMESTAMP, DOUBLE, BIGINT, BOOLEAN) ensures TimescaleDB migration is a connection-string swap
- **[01-02]** Single DuckDB connection per process (single-writer model) — all access routed through ApexRepository
- **[01-02]** INSERT OR IGNORE deduplication chosen over UPSERT to avoid unintentional overwrites of historical data
- **[01-02]** Repository pattern enforced — no raw conn.execute() outside schema.py and repository.py

## Performance Metrics

| Phase | Plan | Duration | Tasks | Files |
|-------|------|----------|-------|-------|
| 01 | 01 | 2min | 2 | 14 |
| 01 | 02 | 12min | 2 | 4 |

---
*Initialized: 2026-04-03*
*Last updated: 2026-04-06T15:00:00Z*
