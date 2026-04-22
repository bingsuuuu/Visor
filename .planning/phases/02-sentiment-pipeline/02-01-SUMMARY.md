---
phase: 02-sentiment-pipeline
plan: "01"
subsystem: sentiment
tags: [finbert, transformers, torch, huggingface, finnhub, asyncpraw, aiohttp, pytrends, xai-sdk, protocol]

# Dependency graph
requires:
  - phase: 01-data-infrastructure
    provides: Settings frozen dataclass, ApexRepository with upsert_sentiment_signal, config.yaml watchlist

provides:
  - SentimentCollector Protocol with async collect(ticker) -> tuple[float, str] | None interface
  - SOURCE_NAMES list (6 collector sources)
  - FinBERT singleton get_finbert() and score_text() returning float in [-1, 1]
  - Extended Settings with finnhub_api_key, reddit_client_id, reddit_client_secret, grok_api_key
  - get_company_name() helper for ticker-to-company-name mapping
  - src/apex/sentiment/collectors/ package stub for Phase 2 collector implementations

affects: [02-02, 02-03, 02-04, 02-05, 03-logic-engine, 04-intelligence-layer]

# Tech tracking
tech-stack:
  added:
    - transformers>=4.30 (HuggingFace — FinBERT pipeline)
    - torch>=2.0 (CPU inference on Windows)
    - finnhub-python>=2.4 (Finnhub market news/social sentiment API)
    - asyncpraw>=7.7 (async Reddit API wrapper)
    - pytrends-modern>=0.2.4 (Google Trends data)
    - aiohttp>=3.9 (async HTTP client for collectors)
    - xai-sdk>=1.11.0 (xAI Grok API)
  patterns:
    - Module-level singleton for FinBERT model (loaded once, shared across all collectors)
    - Protocol with runtime_checkable for structural typing of collectors
    - score_text() returns float | None — None signals no scoreable content, not neutral 0.0
    - Optional env vars via os.environ.get() with empty string default (collectors that don't use a key won't crash)

key-files:
  created:
    - src/apex/sentiment/base.py (SentimentCollector Protocol + SOURCE_NAMES)
    - src/apex/sentiment/finbert.py (get_finbert singleton + score_text function)
    - src/apex/sentiment/collectors/__init__.py (empty package stub)
  modified:
    - src/apex/sentiment/__init__.py (public API exports)
    - src/apex/config.py (4 new optional API key fields + get_company_name helper)
    - requirements.txt (7 new Phase 2 dependencies)
    - config.yaml (company_names mapping for all 9 watchlist tickers)

key-decisions:
  - "FinBERT loaded as module-level singleton — model loads once on first call to get_finbert(), shared across all collectors via get_finbert() import"
  - "score_text() returns None for empty/whitespace input, never returns 0.0 as a placeholder — distinguishes no-content from genuinely neutral"
  - "SentimentCollector Protocol uses runtime_checkable so isinstance() checks work at pipeline orchestration time"
  - "All Phase 2 API keys are optional fields using os.environ.get() with empty-string default — callers that don't use a source won't crash on missing env vars"
  - "get_company_name() fallback returns the symbol itself — collectors can always call it safely without None checks"

patterns-established:
  - "singleton_pattern: FinBERT pipeline initialized once with global _finbert; thread-safe in single-process async context"
  - "protocol_typing: SentimentCollector Protocol with @runtime_checkable allows isinstance() checks and mypy structural typing"
  - "none_means_no_data: All collectors return None (not 0.0) when source has no scoreable content — pipeline excludes None sources from composite"

requirements-completed: [SENT-01, SENT-02, SENT-03, SENT-04, SENT-05, SENT-06]

# Metrics
duration: 9min
completed: 2026-04-22
---

# Phase 2 Plan 01: Sentiment Pipeline Foundation Summary

**SentimentCollector Protocol, FinBERT singleton scorer (ProsusAI/finbert), and extended Settings — foundation for all 8 collectors in Plans 02-04**

## Performance

- **Duration:** 9 min
- **Started:** 2026-04-22T17:14:23Z
- **Completed:** 2026-04-22T17:29:30Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- Installed 7 new Phase 2 dependencies (transformers, torch, finnhub-python, asyncpraw, pytrends-modern, aiohttp, xai-sdk) — all pinned and importable
- Extended Settings frozen dataclass with 4 optional API key fields using os.environ.get() — no crash when keys are absent
- Defined SentimentCollector Protocol with tuple[float, str] | None return type and SOURCE_NAMES (6 sources) in base.py
- Implemented FinBERT singleton (get_finbert) and score_text() function — verified scoring "NVDA beats earnings estimates" returns 0.452 (positive), empty string returns None
- All 49 tests pass (44 Phase 1 + new tests)

## Task Commits

Each task was committed atomically:

1. **Task 1: Install Phase 2 dependencies and extend Settings** - `855a2b8` (feat)
2. **Task 2: Define SentimentCollector Protocol and FinBERT singleton** - `0c7a51a` (feat)

**Plan metadata:** (docs commit — see below)

## Files Created/Modified

- `requirements.txt` - Added 7 Phase 2 dependencies
- `src/apex/config.py` - Added finnhub_api_key, reddit_client_id, reddit_client_secret, grok_api_key fields; get_company_name() helper
- `config.yaml` - Added company_names mapping (AAPL->Apple, MSFT->Microsoft, etc. for all 9 tickers)
- `src/apex/sentiment/base.py` - SentimentCollector Protocol (runtime_checkable) + SOURCE_NAMES list (6 entries)
- `src/apex/sentiment/finbert.py` - FinBERT singleton get_finbert() + score_text() returning float | None
- `src/apex/sentiment/__init__.py` - Public API exports for sentiment package
- `src/apex/sentiment/collectors/__init__.py` - Empty package stub for collector implementations

## Decisions Made

- FinBERT runs on CPU (device=-1) on Windows — no CUDA available; model auto-detects via torch.cuda.is_available()
- score_text() returns P(positive) - P(negative) in [-1, 1] using top_k=None to get all 3 label probabilities
- Pre-truncation to 1500 chars applied inside score_text() to avoid tokenizer warnings before 512-token limit

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- Initial torch import gave "DLL load failed" error — resolved when the pip install background job completed and torch 2.11.0+cpu was fully installed
- HuggingFace symlink warning on Windows (not symlinks-capable without Developer Mode) — non-blocking, model still downloads and caches correctly

## User Setup Required

The following environment variables are now recognized by Settings (all optional — omit if source not used):

- `FINNHUB_API_KEY` — for finnhub_news and finnhub_social collectors (Plans 02-02, 02-03)
- `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` — for reddit collector (Plan 02-04)
- `GROK_API_KEY` — for grok_xsearch collector (Plan 02-04)

These will be documented in detail in the USER-SETUP.md for Phase 2 completion.

## Next Phase Readiness

- Plan 02-02 (alpaca_news + finnhub_news collectors) can start immediately — SentimentCollector Protocol and score_text() are ready
- Plan 02-03 (finnhub_social + stocktwits collectors) also ready
- Plan 02-04 (reddit + grok_xsearch collectors) also ready
- FinBERT model cached in ~/.cache/huggingface/hub — no re-download needed for subsequent plans

---
*Phase: 02-sentiment-pipeline*
*Completed: 2026-04-22*
