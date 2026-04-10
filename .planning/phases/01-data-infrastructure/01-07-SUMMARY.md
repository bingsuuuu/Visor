---
phase: 01-data-infrastructure
plan: "07"
subsystem: infra
tags: [apscheduler, telegram, alerting, cron, asyncio]

# Dependency graph
requires:
  - phase: 01-data-infrastructure
    provides: alerting.py with send_alert(), build_bot(), halt_event — scheduler jobs route through send_alert()
provides:
  - APScheduler AsyncIOScheduler integration in alerting.py via create_scheduler()
  - Daily P&L INFO alert job at 16:05 ET Mon-Fri (CronTrigger)
  - Weekly performance digest INFO alert job every Sunday 20:00 ET (CronTrigger)
  - Scheduler lifecycle wired into main.py session block (start/shutdown)
affects: [phase-02-sentiment-pipeline, phase-03-logic-engine]

# Tech tracking
tech-stack:
  added: [apscheduler (AsyncIOScheduler, CronTrigger) — already in requirements.txt, now used]
  patterns: [Scheduler created and returned by factory function; caller owns lifecycle; all job functions route through send_alert()]

key-files:
  created: []
  modified:
    - src/apex/infra/alerting.py
    - src/apex/main.py
    - tests/test_alerting.py

key-decisions:
  - "create_scheduler() is a pure factory — no scheduler.start() inside; caller owns lifecycle to avoid event loop coupling"
  - "scheduler.shutdown(wait=False) placed before bot_app.stop() so APScheduler releases asyncio handles before event loop exits"
  - "Job functions are async closures capturing bot and chat_id — no global state needed"

patterns-established:
  - "All scheduled alert jobs must route through send_alert() — never call bot.send_message() directly from job functions"
  - "Scheduler factory pattern: create_scheduler(bot, chat_id) returns configured but not-yet-started scheduler"

requirements-completed: [ALRT-03]

# Metrics
duration: 4min
completed: 2026-04-11
---

# Phase 01 Plan 07: APScheduler Scheduled Alerts Summary

**APScheduler AsyncIOScheduler wired into alerting.py with daily 16:05 ET P&L job and Sunday weekly digest job, both routing through send_alert(), scheduler lifecycle managed in main.py session block**

## Performance

- **Duration:** ~4 min
- **Started:** 2026-04-10T16:18:48Z
- **Completed:** 2026-04-10T16:20:30Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments

- Implemented `create_scheduler(bot, chat_id)` factory in alerting.py registering 2 CronTrigger jobs (ALRT-03)
- Daily P&L job fires at 16:05 ET Mon-Fri; weekly digest job fires Sunday 20:00 ET — both via `send_alert()`
- Scheduler start/stop wired into `run_session()` in main.py with clean shutdown before bot stop
- 5 new scheduler tests added; all 12 alerting tests pass (7 existing + 5 new)

## Task Commits

Each task was committed atomically:

1. **Task 1: Add APScheduler jobs to alerting.py and tests** - `aa4a991` (feat)
2. **Task 2: Wire scheduler start/stop into main.py session block** - `8048294` (feat)

**Plan metadata:** (docs commit — see below)

_Note: Task 1 used TDD — RED (import error), GREEN (create_scheduler implemented), all 12 tests pass_

## Files Created/Modified

- `src/apex/infra/alerting.py` - Added AsyncIOScheduler + CronTrigger imports; appended create_scheduler() factory with daily_pnl and weekly_digest jobs
- `src/apex/main.py` - Imported create_scheduler; added scheduler.start() after bot_app.start(), scheduler.shutdown(wait=False) before bot_app.stop()
- `tests/test_alerting.py` - Updated import to include create_scheduler; appended 5 scheduler tests

## Decisions Made

- `create_scheduler()` does not call `scheduler.start()` internally — the caller (main.py) owns the lifecycle to avoid binding the scheduler to the wrong event loop context
- `scheduler.shutdown(wait=False)` is placed before `bot_app.stop()` so APScheduler releases all asyncio handles cleanly before the event loop exits
- Job functions are async closures that close over `bot` and `chat_id` — avoids global state and keeps the factory pure

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- ALRT-03 fully satisfied: session-open alert (already in main.py from 01-06) + scheduled daily P&L + scheduled weekly digest
- Phase 1 gap closure complete — all planned ALRT requirements implemented
- Ready to begin Phase 2 — Sentiment Pipeline

---
*Phase: 01-data-infrastructure*
*Completed: 2026-04-11*
