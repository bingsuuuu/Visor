---
phase: "01"
plan: "03"
subsystem: infra
tags: [telegram, alerting, secrets, asyncio, tdd]
dependency_graph:
  requires: ["01-01"]
  provides: ["apex.infra.secrets", "apex.infra.alerting"]
  affects: ["apex.main (halt_event import)", "all future modules needing send_alert"]
tech_stack:
  added: ["python-telegram-bot==22.7", "pytest-asyncio>=0.23"]
  patterns: ["module-level asyncio.Event for cross-module halt coordination", "severity-tagged alert routing", "dry-run-safe lazy singleton for secrets"]
key_files:
  created:
    - src/apex/infra/secrets.py
    - src/apex/infra/alerting.py
    - tests/test_alerting.py
  modified:
    - requirements.txt
    - pyproject.toml
decisions:
  - "secrets.py re-exports Settings from config.py — single source of truth, no duplication"
  - "halt_event is module-level asyncio.Event so any importer can check is_set() without coupling to the bot"
  - "send_alert() swallows all Telegram exceptions — alert failures must never crash the main trading loop"
  - "dry-run safety: get_settings() singleton allows import without .env; settings=None on KeyError"
metrics:
  duration: "5m 21s"
  completed_date: "2026-04-06"
  tasks_completed: 2
  files_changed: 5
---

# Phase 1 Plan 03: Telegram Alerting Foundation Summary

**One-liner:** Severity-routed Telegram alerts via send_alert() with module-level halt_event for cross-module halt coordination, backed by a dry-run-safe secrets abstraction.

## What Was Built

**Task 1 — Secrets abstraction layer (`src/apex/infra/secrets.py`)**

Thin re-export of `Settings`, `load_config`, and `get_tickers` from `apex.config`. Provides a lazy singleton via `get_settings()` that defers instantiation until first call — allowing import in dry-run/CI environments where `.env` is absent. On `KeyError` (missing env vars), `settings` is set to `None` rather than crashing.

**Task 2 — Telegram alerting (`src/apex/infra/alerting.py`, TDD)**

Full Telegram bot foundation with:
- `AlertLevel` enum: `CRITICAL`, `WARNING`, `INFO`
- `send_alert(bot, chat_id, level, message)` — prefixes every message with `[LEVEL]`, swallows all Telegram exceptions to protect the main loop
- `halt_event` — module-level `asyncio.Event`; set by `/halt` command; importable by `apex.main` session loop for pre-trade checks
- `halt_handler` — sets `halt_event` and sends confirmation reply
- `status_handler` — returns current state string (positions/P&L stubbed for Phase 3+)
- `build_bot(token)` — returns `Application` with `/halt` and `/status` handlers registered

## Test Results

All 7 tests pass via `tests/test_alerting.py`:
- `test_send_alert_critical_prefixes_correctly` — PASSED
- `test_send_alert_warning_prefix` — PASSED
- `test_send_alert_info_prefix` — PASSED
- `test_send_alert_swallows_telegram_exception` — PASSED
- `test_halt_handler_sets_halt_event` — PASSED
- `test_halt_handler_sends_reply` — PASSED
- `test_build_bot_registers_handlers` — PASSED

## Commits

| Hash | Message |
|------|---------|
| ed6e6e2 | feat(01-03): add secrets abstraction layer |
| 787683b | test(01-03): add failing tests for Telegram alerting |
| bb5ad72 | feat(01-03): implement Telegram alerting foundation |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Added pytest configuration to pyproject.toml**
- **Found during:** Task 2 (TDD RED phase)
- **Issue:** `apex` package not on `sys.path` — pytest could not import test modules. No `conftest.py` or `pythonpath` configuration existed.
- **Fix:** Added `[tool.pytest.ini_options]` section to `pyproject.toml` with `pythonpath = ["src"]` and `asyncio_mode = "auto"`.
- **Files modified:** `pyproject.toml`
- **Commit:** 787683b (included in RED commit)

**2. [Rule 3 - Blocking] Installed missing runtime dependencies**
- **Found during:** Task 2 (TDD GREEN phase)
- **Issue:** `structlog` and `python-telegram-bot` not installed in the active Python environment despite being in `requirements.txt`.
- **Fix:** Ran `pip install structlog python-telegram-bot` to make tests runnable. Root cause is the package not being installed in editable mode — deferred to a future chore task.
- **Files modified:** None (environment only)

## User Setup Required

Before `alerting.py` can connect to a live Telegram bot, these env vars must be set in `.env`:

```
TELEGRAM_BOT_TOKEN=<from @BotFather on Telegram — /newbot>
TELEGRAM_CHAT_ID=<send a message to your bot, call https://api.telegram.org/bot<TOKEN>/getUpdates>
```

## Self-Check: PASSED
