"""Sentiment pipeline orchestrator — Phase 2.

Entry point: collect_all_sentiment(tickers, repo, settings, cfg)

Architecture (per CONTEXT.md):
- Tickers processed sequentially (one at a time)
- All 6 composite sources collected concurrently per ticker via asyncio.gather()
- Google Trends collected per ticker (trends_signals table)
- Fear & Greed collected ONCE per session (macro_sentiment table)
- Failures: logged only; no Telegram alert; composite re-normalised automatically
- Composite score NOT materialised — Phase 3 queries sentiment_signals directly
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import TYPE_CHECKING

import structlog

from apex.sentiment.base import SOURCE_NAMES
from apex.sentiment.collectors import (
    AlpacaNewsCollector,
    FinnhubNewsCollector,
    FinnhubSocialCollector,
    StockTwitsCollector,
    RedditCollector,
    GrokXSearchCollector,
    GoogleTrendsCollector,
    FearGreedCollector,
)

if TYPE_CHECKING:
    from apex.config import Settings
    from apex.data.repository import ApexRepository

log = structlog.get_logger()


def _build_collectors(settings: "Settings", cfg: dict) -> dict:
    """Instantiate all collectors. Collectors that require missing API keys are skipped.

    Returns a dict mapping source_name -> collector instance.
    Only the 6 SOURCE_NAMES collectors are included here.
    Google Trends and Fear & Greed are handled separately.
    """
    from apex.config import get_company_name

    # Safe ticker list extraction — handles both str list and dict list formats,
    # and guards against empty list with [0] IndexError (checker issue fixed).
    tickers_list = cfg.get("watchlist", {}).get("tickers", [])
    if not tickers_list:
        company_names: dict[str, str] = {}
    elif isinstance(tickers_list[0], str):
        company_names = {t: get_company_name(cfg, t) for t in tickers_list if isinstance(t, str)}
    else:
        company_names = {
            t["symbol"]: get_company_name(cfg, t["symbol"])
            for t in tickers_list
            if isinstance(t, dict) and "symbol" in t
        }

    collectors: dict = {}

    # AlpacaNewsCollector — always available (alpaca keys always present)
    try:
        collectors["alpaca_news"] = AlpacaNewsCollector(settings)
    except Exception as exc:
        log.warning("collector_init_failed", source="alpaca_news", error=str(exc))

    # FinnhubNewsCollector — requires FINNHUB_API_KEY
    if settings.finnhub_api_key:
        try:
            collectors["finnhub_news"] = FinnhubNewsCollector(settings)
        except Exception as exc:
            log.warning("collector_init_failed", source="finnhub_news", error=str(exc))
    else:
        log.warning("collector_skipped", source="finnhub_news", reason="FINNHUB_API_KEY not set")

    # FinnhubSocialCollector — requires FINNHUB_API_KEY; may return None on 403
    if settings.finnhub_api_key:
        try:
            collectors["finnhub_social"] = FinnhubSocialCollector(settings)
        except Exception as exc:
            log.warning("collector_init_failed", source="finnhub_social", error=str(exc))
    else:
        log.warning("collector_skipped", source="finnhub_social", reason="FINNHUB_API_KEY not set")

    # StockTwitsCollector — no auth required
    try:
        collectors["stocktwits"] = StockTwitsCollector()
    except Exception as exc:
        log.warning("collector_init_failed", source="stocktwits", error=str(exc))

    # RedditCollector — requires REDDIT_CLIENT_ID + REDDIT_CLIENT_SECRET
    if settings.reddit_client_id and settings.reddit_client_secret:
        try:
            collectors["reddit"] = RedditCollector(settings, company_names)
        except Exception as exc:
            log.warning("collector_init_failed", source="reddit", error=str(exc))
    else:
        log.warning("collector_skipped", source="reddit", reason="REDDIT_CLIENT_ID/SECRET not set")

    # GrokXSearchCollector — requires GROK_API_KEY
    if settings.grok_api_key:
        try:
            collectors["grok_xsearch"] = GrokXSearchCollector(settings)
        except Exception as exc:
            log.warning("collector_init_failed", source="grok_xsearch", error=str(exc))
    else:
        log.warning("collector_skipped", source="grok_xsearch", reason="GROK_API_KEY not set")

    return collectors


async def _collect_ticker(
    ticker: str,
    collectors: dict,
    trends_collector: GoogleTrendsCollector,
    repo: "ApexRepository",
    ts: datetime,
) -> None:
    """Collect all sources for one ticker concurrently. Write non-None scores to DB.

    Sources in collectors run in parallel via asyncio.gather(return_exceptions=True).
    Each source returns tuple[float, str] | None where str is raw_text.
    Google Trends runs concurrently alongside the sentiment sources.
    """
    source_names_available = list(collectors.keys())
    source_tasks = [collectors[name].collect(ticker) for name in source_names_available]
    trends_task = trends_collector.collect_delta(ticker)

    # Run all sources + trends concurrently
    all_results = await asyncio.gather(
        *source_tasks,
        trends_task,
        return_exceptions=True,
    )

    sentiment_results = all_results[:-1]
    trends_result = all_results[-1]

    # Process sentiment_signals — unpack (score, raw_text) tuple from each collector
    written = 0
    for source_name, result in zip(source_names_available, sentiment_results):
        if isinstance(result, Exception):
            log.error(
                "collector_exception",
                source=source_name,
                ticker=ticker,
                error=str(result),
            )
            continue
        if result is None:
            continue  # No content — CONTEXT.md: do not write a row

        # Unpack the (score, raw_text) tuple returned by all SentimentCollector implementations
        score, raw_text = result
        try:
            repo.upsert_sentiment_signal(ticker, ts, source_name, float(score), raw_text=raw_text)
            written += 1
        except Exception as exc:
            log.error("sentiment_write_failed", ticker=ticker, source=source_name, error=str(exc))

    if written == 0:
        log.warning("all_sources_empty_or_failed", ticker=ticker, attempted=source_names_available)

    # Process trends_signals
    if isinstance(trends_result, Exception):
        log.error("google_trends_exception", ticker=ticker, error=str(trends_result))
    elif trends_result is not None:
        try:
            repo.upsert_trends_signal(ticker, ts, float(trends_result))
        except Exception as exc:
            log.error("trends_write_failed", ticker=ticker, error=str(exc))


async def collect_all_sentiment(
    tickers: list[str],
    repo: "ApexRepository",
    settings: "Settings",
    cfg: dict,
) -> dict:
    """Main entry point — collect sentiment from all sources for all tickers.

    Called once at session open from main.py run_session().

    Processing order (per CONTEXT.md):
    1. Collect Fear & Greed once per session (writes to macro_sentiment)
    2. For each ticker (sequential): collect all 6 sentiment sources + Google Trends
       concurrently (asyncio.gather per ticker)

    Returns a dict with session metadata:
        {
            "tickers_processed": int,
            "fg_score": float | None,
            "fg_extreme_fear": bool,
            "fg_extreme_greed": bool,
        }
    """
    ts = datetime.now(timezone.utc)
    log.info("sentiment_collection_start", tickers=tickers, n_tickers=len(tickers))

    # Step 1: Collect Fear & Greed once per session
    fg_collector = FearGreedCollector()
    fg_score: float | None = None
    fg_extreme_fear = False
    fg_extreme_greed = False

    try:
        fg_score = await fg_collector.collect_score()
        if fg_score is not None:
            repo.upsert_macro_sentiment(ts, fg_score)
            fg_extreme_fear = fg_collector.is_extreme_fear(fg_score)
            fg_extreme_greed = fg_collector.is_extreme_greed(fg_score)
            log.info(
                "fear_greed_stored",
                score=fg_score,
                extreme_fear=fg_extreme_fear,
                extreme_greed=fg_extreme_greed,
            )
        else:
            log.warning("fear_greed_unavailable", reason="collect_score() returned None")
    except Exception as exc:
        log.error("fear_greed_collection_failed", error=str(exc))

    # Step 2: Build collectors (skip collectors with missing API keys)
    collectors = _build_collectors(settings, cfg)
    trends_collector = GoogleTrendsCollector()

    if not collectors:
        log.warning("no_collectors_available", reason="All API keys missing or all collectors failed init")

    # Step 3: Collect per ticker sequentially (sources within each ticker run concurrently)
    for ticker in tickers:
        try:
            await _collect_ticker(ticker, collectors, trends_collector, repo, ts)
        except Exception as exc:
            log.error("ticker_collection_failed", ticker=ticker, error=str(exc))
            # Continue with next ticker — source failures never abort session

    log.info(
        "sentiment_collection_complete",
        tickers_processed=len(tickers),
        fg_score=fg_score,
        fg_extreme_fear=fg_extreme_fear,
        fg_extreme_greed=fg_extreme_greed,
    )

    return {
        "tickers_processed": len(tickers),
        "fg_score": fg_score,
        "fg_extreme_fear": fg_extreme_fear,
        "fg_extreme_greed": fg_extreme_greed,
    }
