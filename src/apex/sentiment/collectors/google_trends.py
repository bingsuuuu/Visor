"""Google Trends 7-day delta collector.

Uses pytrends-modern (NOT the archived pytrends package).
Import path is `from pytrends.request import TrendReq` — pytrends-modern uses
the same import path as the original pytrends for drop-in compatibility.

Key behaviours (CONTEXT.md + SENT-04):
- 2-second min delay built into pytrends-modern (retries=3, backoff_factor=0.3)
- Stores 7-day delta = interest_over_time().iloc[-1] - interest_over_time().iloc[0]
- Writes to trends_signals table (NOT sentiment_signals)
- pytrends-modern TrendReq is blocking — run in asyncio.to_thread()
- Returns float | None (None if no trend data for ticker)

NOTE: This collector does NOT implement SentimentCollector Protocol — it uses
collect_delta() not collect(), and writes to a different table.
"""
from __future__ import annotations
import structlog

log = structlog.get_logger()


class GoogleTrendsCollector:
    """Collect Google Trends 7-day interest delta for a ticker.

    This collector does NOT implement SentimentCollector Protocol — it writes
    to a different table (trends_signals) and is called separately by the
    pipeline orchestrator, not via asyncio.gather with the six composite sources.
    """

    def __init__(self) -> None:
        pass  # No credentials needed; pytrends-modern uses anonymous requests

    async def collect_delta(self, ticker: str) -> float | None:
        """Return 7-day search interest delta for ticker.

        Delta = last data point - first data point from 7-day interest_over_time().
        Returns None if no data returned or ticker column missing.
        Runs blocking TrendReq in thread pool via asyncio.to_thread().
        """
        import asyncio

        return await asyncio.to_thread(self._fetch_delta, ticker)

    def _fetch_delta(self, ticker: str) -> float | None:
        """Synchronous implementation — called via asyncio.to_thread()."""
        try:
            from pytrends.request import TrendReq  # pytrends-modern uses same import

            # retries=3, backoff_factor=0.3 built into pytrends-modern (SENT-04)
            pt = TrendReq(hl="en-US", tz=360, retries=3, backoff_factor=0.3)
            pt.build_payload([ticker], timeframe="now 7-d")
            df = pt.interest_over_time()
        except Exception as exc:
            log.error("google_trends_fetch_failed", ticker=ticker, error=str(exc))
            return None

        if df is None or df.empty or ticker not in df.columns:
            log.warning("google_trends_no_data", ticker=ticker)
            return None

        series = df[ticker].dropna()
        if len(series) < 2:
            log.warning("google_trends_insufficient_points", ticker=ticker, points=len(series))
            return None

        delta = float(series.iloc[-1] - series.iloc[0])
        log.info("google_trends_collected", ticker=ticker, delta=delta)
        return delta
