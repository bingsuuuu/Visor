# Phase 2: Sentiment Pipeline - Context

**Gathered:** 2026-04-21
**Status:** Ready for planning

<domain>
## Phase Boundary

All eight sentiment sources are collected, scored by FinBERT locally, and persisted to the DuckDB warehouse each session. The composite score degrades gracefully when any source fails. Phase 3 (Logic Engine) consumes the output — strategy signals are out of scope here.

Sources: Alpaca News, Finnhub news, Finnhub social, StockTwits, Reddit PRAW, Grok x_search, Google Trends, Fear & Greed Index.

</domain>

<decisions>
## Implementation Decisions

### Reddit collection parameters
- 25–50 posts per subreddit (up to 200 posts total across all 4 subreddits)
- Time window: last 24 hours (fixed window, not since-last-session)
- Subreddits: r/wallstreetbets, r/stocks, r/options, r/investing
- Ticker filtering: match symbol ($NVDA, NVDA) AND company name (e.g. "Nvidia") — symbol + company name matching
- FinBERT input: title + body text concatenated; body truncated to fit within 512-token FinBERT limit

### Composite score weighting
- Equal weight across all 8 sentiment sources initially (1/N each)
- On any source failure: exclude that source and re-normalise remaining weights
- Minimum sources required: 1 — as long as one source works, a composite is produced
- Fear & Greed is NOT part of the composite score; it operates as a gate/modifier only (see below)

### Fear & Greed role (gate/modifier, not composite input)
- F&G score stored in `macro_sentiment` table independently
- Extreme Fear (<25): suppresses new bullish entries for that session
- Extreme Greed (>75): adds +0.05 DA penalty (passed downstream to Phase 5)
- F&G failure: log and skip; gate/modifier does not fire that session

### Grok x_search
- One call per ticker per session
- Hard cost cap: $0.05/day — once hit, skip remaining tickers that session with no retry
- On Grok failure (API error, rate limit): skip and proceed without X sentiment for that ticker; no retry; log failure

### Source failure policy (all sources)
- On failure: log, skip source, re-normalise composite — no retry for any source
- No Telegram alert for individual source failures — log only
- If ALL sources fail for a ticker: log WARNING, skip composite for that ticker (no row written)
- Source failures never cause a session abort

### Collection execution model
- All sources for a ticker collected concurrently (parallel async, consistent with existing async pattern in main.py)
- Tickers processed in sequence (one ticker at a time, sources parallel within each)

### Empty/null content handling
- If a source returns no scoreable content for a ticker (no articles, no matching posts): write nothing to DB — no row inserted
- Absence of a row means no data, not neutral sentiment
- If ALL sources return no content for a ticker: log WARNING, no composite produced for that ticker

### raw_text storage
- `sentiment_signals.raw_text` stores truncated text: first 500 characters of the input fed to FinBERT
- Never stores the full document body

### Composite score storage
- Composite score is NOT materialised — no new table
- Phase 3 queries `sentiment_signals` directly and computes the composite at runtime using equal weights over available sources for that session

</decisions>

<specifics>
## Specific Ideas

- The "1 source minimum" resilience policy means the pipeline is maximally tolerant — even a nearly-dead API day produces a signal. Phase 3 must therefore be aware that a composite produced from 1 source is low-confidence.
- Google Trends uses pytrends-modern with 2-second delays and built-in retry/backoff (per SENT-04) — this is the one source with its own retry logic baked into the library.
- Grok x_search directional score is a single float per ticker per session, not a set of raw texts. It goes directly into `sentiment_signals` like other sources.

</specifics>

<code_context>
## Existing Code Insights

### Reusable Assets
- `ApexRepository.upsert_sentiment_signal(ticker, ts, source, score, raw_text)` — already implemented; all 5 standard sources write here
- `ApexRepository.upsert_trends_signal(ticker, ts, delta_7d)` — already implemented for Google Trends
- `ApexRepository.upsert_macro_sentiment(ts, fg_score)` — already implemented for F&G
- `send_alert(bot, chat_id, level, message)` — use for WARNING when all sources empty for a ticker

### Established Patterns
- Async coroutines wired in `main.py` via `asyncio` — all new sentiment collection should follow the same `async def` pattern
- `get_tickers(cfg)` in `config.py` — returns the ticker list; sentiment pipeline iterates this list
- `structlog` used throughout — use `log.warning(...)` / `log.error(...)` for failure logging

### Integration Points
- `run_session()` in `main.py` is where sentiment collection hooks in — runs at session open before Phase 3 logic
- `sentiment_signals` schema: `(ticker, ts, source, score, raw_text)` — source field distinguishes each of the 8 collectors
- `trends_signals` schema: `(ticker, ts, delta_7d)` — Google Trends writes here, not sentiment_signals
- `macro_sentiment` schema: `(ts, fg_score)` — F&G writes here, not sentiment_signals
- `Settings` dataclass in `config.py` will need new keys: Finnhub API key, Reddit client ID/secret, Grok API key — add to `.env` and `secrets.py`

</code_context>

<deferred>
## Deferred Ideas

- None — discussion stayed within phase scope

</deferred>

---

*Phase: 02-sentiment-pipeline*
*Context gathered: 2026-04-21*
