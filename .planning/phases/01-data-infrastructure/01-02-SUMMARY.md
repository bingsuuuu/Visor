---
phase: 01-data-infrastructure
plan: "02"
subsystem: database
tags: [duckdb, schema, repository, sql92, ohlcv]

# Dependency graph
requires:
  - phase: 01-01
    provides: Settings class with db_path for DuckDB connection path
provides:
  - Six-table DuckDB warehouse schema (internal_factors, external_factors, sentiment_signals, trends_signals, macro_sentiment, signal_log)
  - ApexRepository class — single connection, all CRUD as methods, zero raw SQL outside repository.py
  - Idempotent schema initialisation via init_schema(conn)
affects:
  - All future phases that persist or read data — all writes route through ApexRepository

# Tech tracking
tech-stack:
  added: [duckdb, pandas, pytest]
  patterns: [repository-pattern, tdd-red-green, sql92-portability, parameterised-queries]

key-files:
  created:
    - src/apex/data/schema.py
    - src/apex/data/repository.py
    - tests/test_schema.py
    - tests/test_repository.py
  modified: []

key-decisions:
  - "SQL-92 types only (VARCHAR, TIMESTAMP, DOUBLE, BIGINT, BOOLEAN) ensures TimescaleDB migration is a connection-string swap"
  - "Single DuckDB connection per process (single-writer model) — all access routed through ApexRepository.__init__"
  - "INSERT OR IGNORE deduplication strategy chosen over UPSERT to avoid unintentional overwrites of historical data"
  - "DuckDB DataFrame binding (SELECT ... FROM df) used in upsert_ohlcv to avoid row-by-row inserts"

patterns-established:
  - "Repository pattern: all data access in repository.py — no raw conn.execute() outside this file and schema.py"
  - "Idempotent init: init_schema() called on every ApexRepository construction; safe to re-run on restart"
  - "Parameterised queries: ? placeholders throughout — no f-string SQL"

requirements-completed: [INF-01, INF-02]

# Metrics
duration: 12min
completed: 2026-04-06
---

# Phase 1 Plan 2: DuckDB Schema and Repository Summary

**Six-table DuckDB Snowflake schema with SQL-92 types and ApexRepository encapsulating all read/write access behind parameterised methods**

## Performance

- **Duration:** 12 min
- **Started:** 2026-04-06T14:48:05Z
- **Completed:** 2026-04-06T15:00:00Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- 6-table warehouse schema created with IF NOT EXISTS idempotency and SQL-92 types only (TimescaleDB-portable)
- ApexRepository wraps all DuckDB access — zero raw SQL in any other module
- INSERT OR IGNORE deduplication verified by TDD tests for both OHLCV and signal_log tables
- 9 tests passing across test_schema.py (4) and test_repository.py (5)

## Task Commits

Each task was committed atomically:

1. **Task 1: DuckDB schema — 6 tables, SQL-92 types, idempotent** - `95ee4a5` (feat)
2. **Task 2: Repository abstraction layer — single connection, all CRUD as methods** - `f855d73` (feat)

_Note: TDD tasks followed RED (failing import) → GREEN (implementation) → auto-fix (timezone deprecation) flow_

## Files Created/Modified
- `src/apex/data/schema.py` - SCHEMA_SQL constant and init_schema() for all 6 tables
- `src/apex/data/repository.py` - ApexRepository with upsert/get methods for all table types
- `tests/test_schema.py` - 4 tests: table creation, idempotency, PK deduplication, SQL-92 type check
- `tests/test_repository.py` - 5 tests: OHLCV insert/dedup/get, signal_log upsert/get, PDT count

## Decisions Made
- SQL-92 types only ensures future TimescaleDB migration requires only a connection string change, not schema rewrite
- Single DuckDB connection per process aligns with DuckDB's single-writer model; all writes route through ApexRepository
- INSERT OR IGNORE chosen over UPSERT to prevent accidental overwriting of historical OHLCV data
- DuckDB's automatic DataFrame binding (`SELECT ... FROM df`) used in upsert_ohlcv for efficient bulk insert

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed datetime.utcnow() deprecation warning**
- **Found during:** Task 2 (repository implementation)
- **Issue:** `datetime.utcnow()` deprecated in Python 3.12+ and scheduled for removal; produces DeprecationWarning
- **Fix:** Changed to `datetime.now(timezone.utc)` with `timezone` imported from datetime module
- **Files modified:** src/apex/data/repository.py
- **Verification:** 9/9 tests pass with no warnings after fix
- **Committed in:** f855d73 (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 bug/deprecation)
**Impact on plan:** Necessary correctness fix for Python 3.14 compatibility. No scope creep.

## Issues Encountered
- pytest and duckdb/pandas not yet installed — installed via pip before RED phase (Rule 3: blocking dependency). No code impact.

## User Setup Required
None — no external service configuration required.

## Next Phase Readiness
- DuckDB schema and repository are ready; all future plans write through ApexRepository
- Phase 1, Plan 3 (data ingestion) can connect to ApexRepository directly
- No blockers

## Self-Check: PASSED

All files present: schema.py, repository.py, test_schema.py, test_repository.py
All commits present: 95ee4a5, f855d73

---
*Phase: 01-data-infrastructure*
*Completed: 2026-04-06*
