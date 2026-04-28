# Phase 4: Intelligence Layer - Context

**Gathered:** 2026-04-28
**Status:** Ready for planning

<domain>
## Phase Boundary

Phase 4 delivers two parallel tracks:
1. **LLM intelligence** — signal narration, Benzinga event severity classification, sentiment alpha decay enforcement, and LLM API cost metering
2. **Cloud infrastructure** — persistent VPS (Hetzner) provisioning, IB Gateway in Docker, IBKR paper-trading connection, TimescaleDB migration, AWS Secrets Manager migration

Nothing autonomously executes orders. Mode 1 Advisory (paper) remains the operating mode throughout this phase.

</domain>

<decisions>
## Implementation Decisions

### LLM Provider & Narration
- **Provider:** Claude Haiku 4.5 via `anthropic` Python SDK (already part of the stack)
- **Format:** Plain prose, 3–5 sentences: what the model saw, why it triggered, macro context, primary risk
- **Placement:** Narrative injected into Telegram confirmation card (signal_queue.py → send_signal_cards) and written to audit log / signal_log
- **StrategySignal:** Add `llm_narrative: Optional[str]` field to StrategySignal dataclass

### LLM Cache & Cost Metering
- **Cache storage:** New DuckDB table — `llm_cache(signal_key TEXT, response_text TEXT, generated_at TIMESTAMP)` — cache key = `ticker + regime_state + strategy_type`
- **Cache TTL:** 24-hour window; reuse cached narrative if key matches within TTL
- **Cost tracking:** Estimate spend via token count × published price per call; accumulate in-session; suspend narration + Grok x_search when $5/day cap is reached; notify operator via Telegram WARNING

### Benzinga Event Classification
- **Polling timing:** Session-open only — LLM classifies news items already collected by `alpaca_news.py` at session start; no additional intraday polling loop
- **Severity levels:** Low (log only), Medium (log + INFO alert), High (block new signals for affected ticker), Halt (freeze all new signals + CRITICAL alert)
- **High gate scope:** Ticker-specific — only the affected ticker's signals are blocked; other tickers proceed normally
- **Gate clearance:** New `/review {ticker}` Telegram command added alongside existing `/halt` and `/status`; operator sends `/review TSLA` to acknowledge the High event and re-enable signals for that ticker
- **Halt behavior:** All new signal generation frozen for the session (existing positions unaffected); Telegram CRITICAL alert fired; operator restarts session to resume

### Sentiment Alpha Decay Enforcement
- **T reference point:** `signal.ts` (signal generation timestamp) — consistent with existing T+30 expiry mechanism in `signal_queue.py`
- **T+60 advisory:** Telegram WARNING alert — e.g. "TSLA ORB signal ({id}) is 60 min old. Sentiment alpha may be fading — consider closing if thesis has changed."
- **T+108 auto-close instruction:** Telegram CRITICAL alert — e.g. "Signal {id} reached T+108. Sentiment alpha expired — close position now." Mode 1 paper context: alert only, no automated order; operator acts manually
- **Strategy scope:** All three strategies (ORB, B&R, SDM) — uniform decay rule; STR-03's existing T+108 hard-kill logic in SDM is superseded/absorbed by this LLM-03 enforcement layer

### VPS Deployment
- **Provider:** Hetzner (CX22 or equivalent — 2 vCPU, 4 GB RAM)
- **Docker topology:** Single `docker-compose.yml` — IB Gateway container + APEX container on a shared Docker network; `restart: always` on both services
- **IBKR connection:** Paper trading mode — IB Gateway port 4002; live port 4001 not activated until Phase 5 safety layer is complete
- **IBKR library:** `ib_insync`; heartbeat monitor checks IB Gateway connectivity every 60 seconds; Telegram CRITICAL on disconnect
- **TimescaleDB migration:** Activate on VPS only — `INF-02` abstraction already built; migration = one connection string change in config; no local migration needed
- **AWS Secrets Manager migration:** Activate on VPS only — `INF-09` abstraction already built; migration = one config change; no local migration needed

### Claude's Discretion
- Docker base image and compose file structure (IB Gateway official image or ibgateway community image)
- Heartbeat monitor implementation detail (asyncio background task or APScheduler job)
- TimescaleDB schema (hypertable partitioning key, chunk interval — default 1 day appropriate for tick data)
- Specific AWS IAM policy scope for Secrets Manager access

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `StrategySignal` (`src/apex/strategies/base.py`): Needs `llm_narrative: Optional[str]` field added; `to_signal_log_record()` will include it automatically once added
- `send_signal_cards()` (`src/apex/infra/signal_queue.py`): The `text` string is built per-signal — LLM narrative appended as a new line before sending
- `ApexRepository` (`src/apex/data/repository.py`): `upsert_signal_log()` abstraction means the new `llm_narrative` column flows through without strategy code changes
- `Settings` (`src/apex/config.py`): Add `anthropic_api_key`, `ibkr_host`, `ibkr_port` fields — follows existing pattern
- `build_bot()` / `send_alert()` (`src/apex/infra/alerting.py`): Existing CRITICAL/WARNING/INFO levels; `/review` command handler follows same pattern as `/halt` and `/status`
- `alpaca_news.py` (`src/apex/sentiment/collectors/alpaca_news.py`): Already collects Benzinga-powered news at session open — Benzinga event classification layer reads from these already-fetched items

### Established Patterns
- Secrets via `os.environ` in `Settings` dataclass — AWS SM swap = swap `os.environ[...]` for `boto3.client('secretsmanager').get_secret_value(...)` in one place
- DB via `ApexRepository` abstraction — TimescaleDB swap = change connection string + swap `duckdb.connect()` for `psycopg2.connect()` in one place
- Telegram command handlers registered in `build_bot()` — `/review` added alongside existing `/halt` and `/status`
- Async task pattern in `main.py` — decay enforcement timers (T+60, T+108) follow same `asyncio.create_task(_expire_signal(...))` pattern already used in signal_queue.py

### Integration Points
- `run_session()` in `main.py`: LLM narration runs between strategy evaluation and `send_signal_cards()`; Benzinga classification runs at session open after sentiment collection
- `stage_signals()` → `send_signal_cards()` pipeline: narrative already attached to each `StrategySignal` before staging; no pipeline restructuring needed
- `_expire_signal()` in signal_queue.py: Decay timers (T+60, T+108) launch as asyncio tasks at the same time as the T+30 expiry task per signal

</code_context>

<specifics>
## Specific Requirements

- Telegram CRITICAL alert text for Halt: "APEX HALT: Benzinga Halt-severity event detected. All new signal generation suspended. Restart session to resume."
- Telegram CRITICAL text for T+108: "Signal {signal_id} ({ticker} {strategy_type}) reached T+108. Sentiment alpha expired — close position now."
- Telegram WARNING text for T+60: "{ticker} {strategy_type} signal ({signal_id}) is 60 min old. Sentiment alpha may be fading — consider closing if thesis has changed."
- IB Gateway heartbeat: asyncio background task checking every 60 seconds; 3 consecutive failures trigger Telegram CRITICAL
- LLM narrative prompt must include: regime state, strategy type, key model features that fired, composite sentiment score, macro context (VIX level), and primary risk

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 04-intelligence-layer*
*Context gathered: 2026-04-28*
