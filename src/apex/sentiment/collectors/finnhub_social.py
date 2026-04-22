"""Finnhub social sentiment collector.

NOTE: stock_social_sentiment() may return HTTP 403 on free-tier Finnhub accounts
(GitHub issue #557). This collector handles 403 gracefully by returning None —
the pipeline re-normalises without this source. Test against live API at session
startup to determine if this source is available for the project's API key.
Source name: "finnhub_social"

Returns tuple[float, str] | None:
    float: score derived from bullishPercent, in [-1, 1]
    str:   brief description of the data scored (capped at 500 chars)
           e.g. "Finnhub social: bullishPercent=63.5 (reddit sub-score)"
"""
from __future__ import annotations
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from apex.config import Settings

log = structlog.get_logger()


class FinnhubSocialCollector:
    """Fetch pre-computed Finnhub social sentiment score for a ticker.

    Finnhub's social sentiment endpoint provides pre-computed bullish/bearish
    scores — no FinBERT needed. Score is derived from bullishPercent.

    Returns (float, str) in [-1, 1] with a description raw_text.
    Returns None on 403 (paid tier required) or any other error.
    """

    def __init__(self, settings: "Settings") -> None:
        import finnhub
        if not settings.finnhub_api_key:
            raise ValueError("FINNHUB_API_KEY not configured")
        self._client = finnhub.Client(api_key=settings.finnhub_api_key)

    async def collect(self, ticker: str) -> tuple[float, str] | None:
        """Return (normalised social sentiment score, raw_text description).

        Converts Finnhub's bullishPercent (0-100) to [-1, 1] scale.
        Returns None if endpoint unavailable (403), empty response, or error.
        """
        import asyncio
        import finnhub

        try:
            data = await asyncio.to_thread(
                self._client.stock_social_sentiment, ticker
            )
        except finnhub.FinnhubAPIException as exc:
            # 403 = paid tier required; treat as unavailable source, not fatal
            log.warning(
                "finnhub_social_unavailable",
                ticker=ticker,
                status=getattr(exc, "status_code", None),
                error=str(exc),
            )
            return None
        except Exception as exc:
            log.error("finnhub_social_fetch_failed", ticker=ticker, error=str(exc))
            return None

        # data structure: {"reddit": {"mention": ..., "positiveScore": ..., "bullishPercent": ...}, ...}
        # Use Reddit sub-score if available; fall back to overall
        reddit = (data or {}).get("reddit", {})
        bullish_pct = reddit.get("bullishPercent") if reddit else None

        if bullish_pct is None:
            return None

        # Convert 0-100 → [-1, 1]: (pct/100 * 2) - 1
        score = round((float(bullish_pct) / 100.0) * 2.0 - 1.0, 4)
        # raw_text: human-readable description of the data point (no FinBERT text)
        raw_text = f"Finnhub social: bullishPercent={bullish_pct} (reddit sub-score) ticker={ticker}"[:500]
        return (score, raw_text)
