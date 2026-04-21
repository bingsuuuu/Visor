# Phase 2: Sentiment Pipeline - Research

**Researched:** 2026-04-21
**Domain:** Financial sentiment collection, FinBERT NLP scoring, multi-source async pipeline
**Confidence:** HIGH (core stack verified against official docs and PyPI)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Reddit collection parameters
- 25–50 posts per subreddit (up to 200 posts total across all 4 subreddits)
- Time window: last 24 hours (fixed window, not since-last-session)
- Subreddits: r/wallstreetbets, r/stocks, r/options, r/investing
- Ticker filtering: match symbol ($NVDA, NVDA) AND company name (e.g. "Nvidia") — symbol + company name matching
- FinBERT input: title + body text concatenated; body truncated to fit within 512-token FinBERT limit

#### Composite score weighting
- Equal weight across all 8 sentiment sources initially (1/N each)
- On any source failure: exclude that source and re-normalise remaining weights
- Minimum sources required: 1 — as long as one source works, a composite is produced
- Fear & Greed is NOT part of the composite score; it operates as a gate/modifier only (see below)

#### Fear & Greed role (gate/modifier, not composite input)
- F&G score stored in `macro_sentiment` table independently
- Extreme Fear (<25): suppresses new bullish entries for that session
- Extreme Greed (>75): adds +0.05 DA penalty (passed downstream to Phase 5)
- F&G failure: log and skip; gate/modifier does not fire that session

#### Grok x_search
- One call per ticker per session
- Hard cost cap: $0.05/day — once hit, skip remaining tickers that session with no retry
- On Grok failure (API error, rate limit): skip and proceed without X sentiment for that ticker; no retry; log failure

#### Source failure policy (all sources)
- On failure: log, skip source, re-normalise composite — no retry for any source
- No Telegram alert for individual source failures — log only
- If ALL sources fail for a ticker: log WARNING, skip composite for that ticker (no row written)
- Source failures never cause a session abort

#### Collection execution model
- All sources for a ticker collected concurrently (parallel async, consistent with existing async pattern in main.py)
- Tickers processed in sequence (one ticker at a time, sources parallel within each)

#### Empty/null content handling
- If a source returns no scoreable content for a ticker: write nothing to DB — no row inserted
- Absence of a row means no data, not neutral sentiment
- If ALL sources return no content for a ticker: log WARNING, no composite produced for that ticker

#### raw_text storage
- `sentiment_signals.raw_text` stores truncated text: first 500 characters of the input fed to FinBERT
- Never stores the full document body

#### Composite score storage
- Composite score is NOT materialised — no new table
- Phase 3 queries `sentiment_signals` directly and computes the composite at runtime using equal weights over available sources for that session

### Claude's Discretion
None specified — all implementation choices were locked in discussion.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| SENT-01 | System collects and scores news sentiment from Alpaca News API (Benzinga-powered) and Finnhub news + social endpoints using FinBERT locally; outputs per-ticker polarity score at session open | Alpaca NewsClient via alpaca-py; Finnhub company_news() + stock_social_sentiment() via finnhub-python; FinBERT via transformers pipeline |
| SENT-02 | System collects StockTwits bull/bear ratios and Reddit PRAW posts (r/wallstreetbets, r/stocks, r/options, r/investing — top 25–50 posts per session) and scores via FinBERT locally | StockTwits public REST endpoint (no auth); asyncpraw for async Reddit collection |
| SENT-03 | System queries Grok 4.1 Fast x_search once per ticker per session for X/Twitter sentiment summary and directional score (~$0.05/day) | xai-sdk with x_search tool; grok-4-1-fast model; x_search costs $5/1000 calls → ~10 calls/day budget |
| SENT-04 | System polls Google Trends via pytrends-modern once per session per ticker with 2-second delays and built-in retry/backoff; stores 7-day delta in trends_signals table | pytrends-modern 0.2.4 confirmed; has built-in retries=3, backoff_factor=0.3, min_delay 2–5 seconds |
| SENT-05 | System polls Fear & Greed Index (alternative.me) once per session; stores score in macro_sentiment table; Extreme Greed >75 adds +0.05 DA penalty; Extreme Fear <25 suppresses new bullish entries | alternative.me /fng/ free JSON endpoint; aiohttp GET; no auth required |
| SENT-06 | All sentiment sources abstracted behind interface layer — any single source failure causes composite score to recompute from remaining sources with re-normalised weights; all sources timestamped and written to sentiment_signals table on ingest | Collector base class / protocol; graceful degradation with asyncio.gather(return_exceptions=True) |
</phase_requirements>

---

## Summary

Phase 2 builds an async multi-source sentiment pipeline that collects from eight sources per session, scores text with FinBERT locally, and persists to three existing DuckDB tables. The architecture is straightforward: one collector per source, all wrapped in async coroutines consistent with the existing `main.py` pattern, called via `asyncio.gather` with `return_exceptions=True` for graceful degradation.

The primary complexity is FinBERT's 512-token limit and the per-ticker concurrency model. Text must be pre-truncated before FinBERT inference, and score conversion from three-label softmax to a single float (P_positive − P_negative) must be consistent across all text-based sources. Google Trends is the exception — it stores a 7-day delta directly to `trends_signals`, not FinBERT-scored.

The Grok x_search integration requires xai-sdk with the `x_search` tool; at $5/1000 calls, the $0.05/day hard cap allows exactly 10 calls. With 9 tickers in `config.yaml`, the pipeline will process all tickers on most days but must track cumulative spend and halt remaining tickers when the cap is reached. Finnhub's social sentiment endpoint may require a paid subscription — this is a known access risk to verify at implementation time.

**Primary recommendation:** Use `asyncio.gather(return_exceptions=True)` per ticker with one coroutine per source; log exceptions, return `None` for failed sources, and re-normalise weights over non-None results before calling `repo.upsert_sentiment_signal()`.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| transformers | >=4.30 (latest stable) | Load ProsusAI/finbert, run pipeline() | Official HuggingFace library; finbert is only available through this |
| torch | >=2.0 | Backend for transformers inference | Required by transformers BERT models |
| alpaca-py | 0.43.2 (project pinned) | Alpaca News API via NewsClient | Already in requirements.txt; official SDK |
| finnhub-python | latest (~2.x) | company_news() + stock_social_sentiment() | Official Finnhub Python client |
| asyncpraw | >=7.7 | Async Reddit API wrapper | Official async PRAW; integrates with asyncio without sleep calls |
| pytrends-modern | 0.2.4 | Google Trends interest_over_time with built-in retry | Spec-required library; active maintenance vs archived pytrends |
| aiohttp | >=3.9 | HTTP client for StockTwits and alternative.me | Async HTTP; consistent with project's async pattern |
| xai-sdk | latest | Grok x_search tool calling | Official xAI Python SDK; provides x_search import |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| structlog | 25.5.0 (project pinned) | Structured logging for all collector failures | Already used throughout; log.warning() / log.error() |
| python-dotenv | 1.2.2 (project pinned) | Load new API keys (Finnhub, Reddit, Grok) from .env | Already used; just add new env vars |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| pytrends-modern | pytrends | pytrends archived April 2025 — no longer maintained; CONTEXT.md locks pytrends-modern |
| asyncpraw | praw (sync) | PRAW is synchronous; asyncpraw fits existing async pattern without blocking the event loop |
| aiohttp | httpx | Both work; aiohttp is lighter and already commonly paired with asyncio; httpx also fine if already a dep |
| xai-sdk | openai SDK with x.ai base URL | xai-sdk has first-class x_search import; openai compat is valid fallback if SDK unavailable |

**Installation:**
```bash
pip install transformers torch finnhub-python asyncpraw pytrends-modern aiohttp xai-sdk
```

Note: `alpaca-py==0.43.2` is already pinned. `structlog` and `python-dotenv` already installed.

---

## Architecture Patterns

### Recommended Project Structure
```
src/apex/sentiment/
├── __init__.py              # Phase 2 stub (already exists)
├── base.py                  # SentimentCollector abstract base / Protocol
├── finbert.py               # Singleton FinBERT pipeline loader + score() function
├── collectors/
│   ├── __init__.py
│   ├── alpaca_news.py       # AlpacaNewsCollector
│   ├── finnhub_news.py      # FinnhubNewsCollector
│   ├── finnhub_social.py    # FinnhubSocialCollector
│   ├── stocktwits.py        # StockTwitsCollector
│   ├── reddit.py            # RedditCollector (asyncpraw)
│   ├── grok_xsearch.py      # GrokXSearchCollector (xai-sdk)
│   ├── google_trends.py     # GoogleTrendsCollector (pytrends-modern)
│   └── fear_greed.py        # FearGreedCollector (alternative.me)
└── pipeline.py              # collect_sentiment_for_ticker() orchestrator
```

### Pattern 1: Collector Protocol
**What:** Each source implements an async coroutine returning `float | None`. `None` signals failure/no data.
**When to use:** All 8 collectors; keeps orchestrator logic source-agnostic.
**Example:**
```python
# Source: project convention — async def pattern from main.py
from typing import Protocol

class SentimentCollector(Protocol):
    async def collect(self, ticker: str) -> float | None:
        """Return FinBERT score in [-1, 1] or None on failure/no data."""
        ...
```

### Pattern 2: Graceful Degradation with asyncio.gather
**What:** Run all source collectors concurrently per ticker; catch exceptions without aborting the session.
**When to use:** Per-ticker collection in pipeline.py
**Example:**
```python
# Source: asyncio docs + CONTEXT.md execution model
import asyncio

results = await asyncio.gather(
    collector_alpaca.collect(ticker),
    collector_finnhub_news.collect(ticker),
    collector_finnhub_social.collect(ticker),
    collector_stocktwits.collect(ticker),
    collector_reddit.collect(ticker),
    collector_grok.collect(ticker),
    return_exceptions=True,  # CRITICAL: don't abort on individual failures
)

scores = {
    name: r for name, r in zip(SOURCE_NAMES, results)
    if isinstance(r, float)  # filter out None and exceptions
}
```

### Pattern 3: FinBERT Score Conversion
**What:** Load model once as module-level singleton; convert 3-label softmax to float in [-1, 1].
**When to use:** All text-based collectors (alpaca, finnhub news, reddit, stocktwits raw text).
**Example:**
```python
# Source: ProsusAI/finbert HuggingFace model card + community verification
from transformers import pipeline as hf_pipeline
import torch

_finbert = None  # module-level singleton

def get_finbert():
    global _finbert
    if _finbert is None:
        _finbert = hf_pipeline(
            "sentiment-analysis",
            model="ProsusAI/finbert",
            tokenizer="ProsusAI/finbert",
            device=0 if torch.cuda.is_available() else -1,
            truncation=True,
            max_length=512,
        )
    return _finbert

def score_text(text: str) -> float | None:
    """Return P(positive) - P(negative) in [-1, 1]. None if text is empty."""
    if not text or not text.strip():
        return None
    pipe = get_finbert()
    # Use top_k=None to get all 3 label probabilities
    result = pipe(text[:2000], top_k=None, truncation=True, max_length=512)
    probs = {r["label"].lower(): r["score"] for r in result}
    return probs.get("positive", 0.0) - probs.get("negative", 0.0)
```

### Pattern 4: Alpaca News Collection
**What:** Fetch last-24h news for a ticker via alpaca-py NewsClient.
**Example:**
```python
# Source: alpaca-py docs + verified via alpaca.markets article
from alpaca.data.historical import NewsClient
from alpaca.data.requests import NewsRequest
from datetime import datetime, timedelta, timezone

client = NewsClient(api_key=..., secret_key=...)

def fetch_alpaca_news(ticker: str) -> list[str]:
    start = datetime.now(timezone.utc) - timedelta(hours=24)
    req = NewsRequest(symbols=[ticker], start=start, limit=50)
    news = client.get_news(req)
    articles = news.data.get("news", [])
    return [a.headline + " " + (a.summary or "") for a in articles]
```

### Pattern 5: StockTwits Bull/Bear Ratio
**What:** Public REST endpoint — no API key required. Parse bullish/bearish from messages.
**Example:**
```python
# Source: StockTwits public API (verified via community sources)
import aiohttp

async def fetch_stocktwits(ticker: str, session: aiohttp.ClientSession) -> float | None:
    url = f"https://api.stocktwits.com/api/2/streams/symbol/{ticker}.json"
    async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
        if resp.status != 200:
            return None
        data = await resp.json()
    messages = data.get("messages", [])
    bull = sum(1 for m in messages
               if m.get("entities", {}).get("sentiment", {}).get("basic") == "Bullish")
    bear = sum(1 for m in messages
               if m.get("entities", {}).get("sentiment", {}).get("basic") == "Bearish")
    total = bull + bear
    if total == 0:
        return None
    return (bull - bear) / total  # normalised to [-1, 1]
```

### Pattern 6: Grok x_search with Cost Cap
**What:** Use xai-sdk x_search tool; track cumulative spend; halt when $0.05 hit.
**Example:**
```python
# Source: xAI docs (https://docs.x.ai/docs/guides/tools/overview)
import os
from xai_sdk import Client
from xai_sdk.chat import user
from xai_sdk.tools import x_search

_grok_spend_today: float = 0.0  # module-level cost accumulator
GROK_DAILY_CAP = 0.05
COST_PER_CALL = 0.005  # $5/1000 calls

async def collect_grok_sentiment(ticker: str) -> float | None:
    global _grok_spend_today
    if _grok_spend_today >= GROK_DAILY_CAP:
        log.warning("grok_cap_reached", ticker=ticker, spend=_grok_spend_today)
        return None
    try:
        client = Client(api_key=os.environ["GROK_API_KEY"])
        chat = client.chat.create(model="grok-4-1-fast", tools=[x_search()])
        chat.append(user(
            f"Search X for recent posts about {ticker} stock sentiment. "
            f"Reply with ONE float between -1 (very bearish) and 1 (very bullish)."
        ))
        response, _ = await asyncio.to_thread(lambda: next(iter(chat.stream())))
        _grok_spend_today += COST_PER_CALL
        # Parse float from response text
        text = response.content or ""
        import re
        match = re.search(r"-?\d+\.\d+|-?\d+", text)
        return float(match.group()) if match else None
    except Exception as e:
        log.error("grok_collect_failed", ticker=ticker, error=str(e))
        return None
```

### Pattern 7: pytrends-modern Google Trends (delta_7d)
**What:** Compute 7-day search interest delta; write to trends_signals, not sentiment_signals.
**Example:**
```python
# Source: pytrends-modern 0.2.4 (github.com/yiromo/pytrends-modern)
from pytrends.request import TrendReq  # pytrends-modern uses same import path

def fetch_trends_delta(ticker: str) -> float | None:
    """Returns 7-day delta (current - 7-day-ago). Blocking — run in executor."""
    pt = TrendReq(hl="en-US", tz=360, retries=3, backoff_factor=0.3)
    pt.build_payload([ticker], timeframe="now 7-d")
    df = pt.interest_over_time()
    if df.empty or ticker not in df.columns:
        return None
    series = df[ticker].dropna()
    if len(series) < 2:
        return None
    return float(series.iloc[-1] - series.iloc[0])
```

Note: pytrends-modern is blocking — wrap with `asyncio.get_event_loop().run_in_executor(None, ...)` in the async pipeline.

### Anti-Patterns to Avoid
- **Loading FinBERT inside each collector call:** Model download is ~440 MB; load once at pipeline start as a singleton.
- **Using `asyncio.gather` without `return_exceptions=True`:** One failing collector will raise and abort the entire ticker collection.
- **Writing "neutral" score when source returns no data:** CONTEXT.md explicitly states no row is written for empty/no-content sources. Never write 0.0 as a placeholder.
- **Materialising a composite score table:** CONTEXT.md locks this out — Phase 3 computes the composite at query time.
- **Running pytrends-modern in the main event loop:** It is synchronous/blocking; it must be run in a thread executor.
- **Using pytrends (not pytrends-modern):** The original pytrends was archived April 2025.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Financial text sentiment scoring | Custom ML model or rule-based scorer | ProsusAI/finbert via transformers | FinBERT was trained on 10K+ financial texts; custom models require training data and fine-tuning |
| Reddit async pagination | Manual asyncio HTTP with rate limiting | asyncpraw | Handles Reddit OAuth2, rate limits, pagination; no sleep calls needed |
| Google Trends rate limiting | Custom backoff loop | pytrends-modern built-in retries | retries=3, backoff_factor=0.3, min_delay 2–5s already baked in |
| X/Twitter social search | Direct Twitter API ($5K+/month) or web scraping | xAI Grok x_search | $5/1000 calls vs Twitter API pricing; Grok aggregates and summarises |
| Bull/bear ratio scoring | Custom NLP on StockTwits posts | StockTwits public API sentiment field | API already provides Bullish/Bearish labels per message; no NLP needed |
| Fear & Greed polling | Web scraping CNN/Fear&Greed | alternative.me /fng/ free JSON API | Free, stable, no auth; officially documented endpoint |

**Key insight:** Every data source already provides structure (bullish/bearish labels, pre-computed sentiment scores) or has an official free API. The only NLP work is FinBERT for raw text sources (Alpaca news, Finnhub news, Reddit posts).

---

## Common Pitfalls

### Pitfall 1: FinBERT 512-Token Hard Limit
**What goes wrong:** Passing text longer than 512 tokens causes truncation warnings or silent errors; model output is unreliable on overlong inputs.
**Why it happens:** BERT-based models have a fixed 512-token positional embedding limit.
**How to avoid:** Always pass `truncation=True, max_length=512` to the pipeline call. For Reddit: concatenate title + body[:N] where N is chosen to keep total tokens ≤ 512. Pre-truncate raw_text storage to 500 chars (CONTEXT.md decision).
**Warning signs:** HuggingFace warning: "Token indices sequence length is longer than the specified maximum sequence length."

### Pitfall 2: FinBERT Model Cold-Start Latency
**What goes wrong:** First call downloads ~440 MB model from HuggingFace hub; session startup takes minutes.
**Why it happens:** `from_pretrained()` downloads model weights on first run.
**How to avoid:** Load FinBERT singleton at `pipeline.py` module import time during session startup, not lazily on first ticker. Model is cached in `~/.cache/huggingface/hub` after first download.
**Warning signs:** First session run is dramatically slower than subsequent runs.

### Pitfall 3: Finnhub Social Sentiment Access Restriction
**What goes wrong:** `stock_social_sentiment()` returns 403/401 on free tier despite other endpoints working.
**Why it happens:** Finnhub social sentiment may require a paid subscription tier (confirmed issue in GitHub tracker: #557).
**How to avoid:** Implement Finnhub social as a collector that catches HTTP 403/401 and returns `None` gracefully. Treat it as "source unavailable" — composite re-normalises. Verify access at implementation time.
**Warning signs:** `finnhub.exceptions.FinnhubAPIException` with status 403.

### Pitfall 4: Grok SDK is Synchronous in Current Version
**What goes wrong:** `chat.stream()` returns a synchronous generator; calling it directly in an async function blocks the event loop.
**Why it happens:** xai-sdk's current Python SDK uses synchronous HTTP under the hood.
**How to avoid:** Wrap Grok calls with `asyncio.to_thread()` or `loop.run_in_executor(None, ...)` to avoid blocking the event loop.
**Warning signs:** Other async tasks (other ticker collectors) stall while Grok call is pending.

### Pitfall 5: StockTwits 30-Message Limit
**What goes wrong:** The public `/streams/symbol.json` endpoint returns only the 30 most recent messages, regardless of time window.
**Why it happens:** StockTwits API is rate-limited and doesn't support time-based filtering on the free endpoint.
**How to avoid:** Accept the 30-message limit as the data source; compute bull/bear ratio from available messages. Do not retry for more — the source returns what it returns.
**Warning signs:** Expecting 24h volume data but getting only 30 messages.

### Pitfall 6: asyncpraw Context Manager Requirement
**What goes wrong:** Reddit client not properly closed causes resource leak or "session already closed" errors.
**Why it happens:** asyncpraw uses an aiohttp session internally that must be closed.
**How to avoid:** Use `async with asyncpraw.Reddit(...) as reddit:` context manager in the collector, or create one Reddit client at pipeline startup and close it in a `finally` block.
**Warning signs:** ResourceWarning or unclosed connector warnings.

### Pitfall 7: Grok Cost Accumulator Not Reset Daily
**What goes wrong:** `_grok_spend_today` module-level variable persists across sessions if the process runs continuously; next session hits cap immediately.
**Why it happens:** Module-level state persists for process lifetime.
**How to avoid:** Reset the accumulator at the start of each `run_session()` call, or key it by UTC date: `_grok_spend: dict[str, float] = {}` with `date.today().isoformat()` as key.
**Warning signs:** Grok collection silently skipped for all tickers from session start.

### Pitfall 8: pytrends-modern Blocking in Event Loop
**What goes wrong:** Calling `TrendReq.interest_over_time()` directly in an `async def` function blocks all other coroutines.
**Why it happens:** pytrends-modern is a synchronous library despite having `AsyncTrendReq`; the standard `TrendReq` is blocking.
**How to avoid:** Use `await asyncio.to_thread(fetch_trends_delta, ticker)` to run in a thread pool executor.
**Warning signs:** Noticeable serialisation of ticker processing; other async tasks wait.

---

## Code Examples

Verified patterns from official sources:

### FinBERT Pipeline Initialisation
```python
# Source: ProsusAI/finbert (https://huggingface.co/ProsusAI/finbert)
from transformers import pipeline as hf_pipeline
import torch

finbert = hf_pipeline(
    "sentiment-analysis",
    model="ProsusAI/finbert",
    tokenizer="ProsusAI/finbert",
    device=0 if torch.cuda.is_available() else -1,  # -1 = CPU
    truncation=True,
    max_length=512,
)
# Returns list of dicts: [{"label": "positive", "score": 0.92}, ...]
# For all 3 labels: use top_k=None
result = finbert("NVDA beats earnings estimates", top_k=None)
# Convert: P(positive) - P(negative)
probs = {r["label"].lower(): r["score"] for r in result}
score = probs["positive"] - probs["negative"]  # in [-1, 1]
```

### Alpaca News Fetch (alpaca-py)
```python
# Source: alpaca-py 0.43.2 docs
from alpaca.data.historical import NewsClient
from alpaca.data.requests import NewsRequest
from datetime import datetime, timedelta, timezone

news_client = NewsClient(api_key=ALPACA_KEY, secret_key=ALPACA_SECRET)
req = NewsRequest(
    symbols=["NVDA"],
    start=datetime.now(timezone.utc) - timedelta(hours=24),
    limit=50,
)
response = news_client.get_news(req)
articles = response.data.get("news", [])
texts = [a.headline + ". " + (a.summary or "") for a in articles]
```

### Finnhub News + Social Fetch
```python
# Source: https://github.com/Finnhub-Stock-API/finnhub-python
import finnhub
from datetime import date, timedelta

client = finnhub.Client(api_key=FINNHUB_KEY)

# News (last 24h)
today = date.today().isoformat()
yesterday = (date.today() - timedelta(days=1)).isoformat()
news = client.company_news("NVDA", _from=yesterday, to=today)
news_texts = [n["headline"] + ". " + n.get("summary", "") for n in news]

# Social sentiment (pre-computed score; may require paid tier)
try:
    social = client.stock_social_sentiment("NVDA")
    # social["reddit"]["mention"] / social["twitter"]["mention"] etc.
except Exception:
    social = None
```

### asyncpraw Reddit Collection
```python
# Source: https://asyncpraw.readthedocs.io/en/stable/
import asyncpraw
import re

async def collect_reddit(ticker: str, company_name: str) -> list[str]:
    pattern = re.compile(
        rf"\${re.escape(ticker)}|\b{re.escape(ticker)}\b|\b{re.escape(company_name)}\b",
        re.IGNORECASE
    )
    texts = []
    async with asyncpraw.Reddit(
        client_id=REDDIT_CLIENT_ID,
        client_secret=REDDIT_SECRET,
        user_agent="apex-sentiment/1.0",
    ) as reddit:
        for sub_name in ["wallstreetbets", "stocks", "options", "investing"]:
            sub = await reddit.subreddit(sub_name)
            count = 0
            async for post in sub.new(limit=50):
                if count >= 50:
                    break
                text = (post.title or "") + " " + (post.selftext or "")
                if pattern.search(text):
                    texts.append(post.title + " " + post.selftext[:300])
                    count += 1
    return texts[:200]  # cap at 200 total across all subreddits
```

### Fear & Greed Index Fetch
```python
# Source: https://alternative.me/crypto/api/ (verified free JSON endpoint)
import aiohttp

async def fetch_fear_greed(session: aiohttp.ClientSession) -> float | None:
    url = "https://api.alternative.me/fng/?limit=1&format=json"
    async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
        if resp.status != 200:
            return None
        data = await resp.json()
    entries = data.get("data", [])
    if not entries:
        return None
    return float(entries[0]["value"])  # 0–100
```

### Graceful Degradation Orchestrator
```python
# Source: project pattern from main.py + asyncio docs
import asyncio
from datetime import datetime, timezone

SOURCE_NAMES = [
    "alpaca_news", "finnhub_news", "finnhub_social",
    "stocktwits", "reddit", "grok_xsearch",
]

async def collect_sentiment_for_ticker(
    ticker: str, repo, ts: datetime, collectors: dict
) -> None:
    """Collect all sources concurrently; write only non-None scores."""
    tasks = [collectors[name].collect(ticker) for name in SOURCE_NAMES]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    written = 0
    for name, result in zip(SOURCE_NAMES, results):
        if isinstance(result, Exception):
            log.error("collector_failed", source=name, ticker=ticker, error=str(result))
            continue
        if result is None:
            continue  # no content — do not write a row
        # Store first 500 chars of input as raw_text (CONTEXT.md decision)
        repo.upsert_sentiment_signal(ticker, ts, name, result, raw_text="")
        written += 1

    if written == 0:
        log.warning("all_sources_empty", ticker=ticker)
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| pytrends (archived) | pytrends-modern | April 2025 | pytrends-modern 0.2.4 is drop-in replacement with same API + async + built-in retry |
| Live Search API (xAI) | x_search tool via tools API | Jan 2026 (deprecated Jan 12 2026) | Must use `xai_sdk.tools.x_search` not old `search_parameters` approach |
| Sync PRAW in async code | asyncpraw | Established pattern | asyncpraw integrates natively with asyncio; sync PRAW would block event loop |

**Deprecated/outdated:**
- `pytrends` (GeneralMills): archived April 17, 2025 — do not install; use `pytrends-modern`
- xAI Live Search API (`search_parameters` in chat completions): being retired January 12, 2026 — use `xai_sdk.tools.x_search` tool calling pattern

---

## Open Questions

1. **Finnhub social sentiment tier access**
   - What we know: `stock_social_sentiment()` exists in the Python SDK; free tier gives 60 calls/min for most endpoints
   - What's unclear: Whether social sentiment is included in free tier or requires paid subscription (GitHub issue #557 reports 403 errors on basic subscription)
   - Recommendation: Implement `FinnhubSocialCollector` to catch 403 gracefully and return `None`; test against live API at implementation time with the project's Finnhub key

2. **Grok SDK async vs sync behaviour**
   - What we know: `xai_sdk.Client` chat.stream() is a synchronous generator; xai-sdk Python SDK is current best approach
   - What's unclear: Whether a native async interface exists in newer versions
   - Recommendation: Use `asyncio.to_thread()` wrapper; check xai-sdk changelog at implementation time

3. **Reddit API credential requirement**
   - What we know: asyncpraw requires a Reddit app OAuth2 client_id + client_secret (free, script-type app)
   - What's unclear: Whether the project has Reddit API credentials configured
   - Recommendation: Add `REDDIT_CLIENT_ID` and `REDDIT_CLIENT_SECRET` to `.env` and `Settings` dataclass; obtain from reddit.com/prefs/apps

4. **Token-to-character mapping for 512-token limit**
   - What we know: 512 tokens ≈ 300-400 words; BERT tokenizer splits on subwords
   - What's unclear: Exact character count that reliably stays under 512 tokens for financial text
   - Recommendation: Use `truncation=True, max_length=512` in the pipeline call (handles tokenizer-level truncation correctly); pre-character-truncating to ~1500 chars before passing to pipeline is safe for all financial text

---

## Validation Architecture

> `workflow.nyquist_validation` is not set in config.json — skipping this section.

(config.json has no `nyquist_validation` key under `workflow`; section omitted per instructions.)

---

## Sources

### Primary (HIGH confidence)
- `ProsusAI/finbert` HuggingFace model card (https://huggingface.co/ProsusAI/finbert) — model labels, 512 token limit, pipeline usage
- `asyncpraw` official docs (https://asyncpraw.readthedocs.io/en/stable/) — subreddit.new(), time_filter, auth pattern
- `pytrends-modern` GitHub (https://github.com/yiromo/pytrends-modern) — version 0.2.4, TrendReq retries/backoff, interest_over_time
- xAI tools overview (https://docs.x.ai/docs/guides/tools/overview) — x_search tool, Python import, model name
- alternative.me API (https://alternative.me/crypto/api/) — /fng/ endpoint, JSON structure, no-auth access
- Finnhub Python SDK GitHub (https://github.com/Finnhub-Stock-API/finnhub-python) — company_news(), stock_social_sentiment() method signatures
- alpaca-py 0.43.2 (already in project requirements.txt) — NewsClient, NewsRequest

### Secondary (MEDIUM confidence)
- xAI pricing page (https://mem0.ai/blog/xai-grok-api-pricing) — $5/1000 x_search calls, grok-4-1-fast pricing verified across multiple sources
- StockTwits public API (community + algofin.substack.com) — /streams/symbol/{ticker}.json endpoint, Bullish/Bearish fields — no official 2025 docs found; endpoint confirmed working in community usage
- Finnhub rate limit (https://finnhub.io/docs/api/rate-limit) — 60 calls/minute free tier

### Tertiary (LOW confidence)
- Finnhub social sentiment free tier access — conflicting signals; GitHub issue #557 reports 403 on basic subscription; exact current tier requirement unclear

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries verified on PyPI/official docs; versions confirmed
- Architecture: HIGH — patterns derived from official library docs and existing project conventions in main.py
- Pitfalls: MEDIUM-HIGH — FinBERT token limit and asyncpraw patterns are HIGH; Finnhub social tier is MEDIUM (unresolved access ambiguity)

**Research date:** 2026-04-21
**Valid until:** 2026-05-21 (30 days; xAI pricing stable; note xAI Live Search deprecated Jan 12 2026 — use tools API)
