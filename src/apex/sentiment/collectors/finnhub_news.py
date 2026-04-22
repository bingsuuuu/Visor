"""Finnhub company news sentiment collector."""
from __future__ import annotations
from datetime import date, timedelta
from typing import TYPE_CHECKING

import structlog

from apex.sentiment.finbert import score_text

if TYPE_CHECKING:
    from apex.config import Settings

log = structlog.get_logger()


class FinnhubNewsCollector:
    """Fetch last-24h company news for a ticker from Finnhub and score via FinBERT.

    Uses finnhub-python client.
    Source name: "finnhub_news"

    Returns tuple[float, str] | None:
        float: FinBERT score in [-1, 1]
        str:   first 500 chars of the concatenated FinBERT input (CONTEXT.md decision)
    """

    def __init__(self, settings: "Settings") -> None:
        import finnhub
        if not settings.finnhub_api_key:
            raise ValueError("FINNHUB_API_KEY not configured")
        self._client = finnhub.Client(api_key=settings.finnhub_api_key)

    async def collect(self, ticker: str) -> tuple[float, str] | None:
        """Return (FinBERT score, raw_text[:500]) for Finnhub news over last 24h.

        Returns None if no articles found, API error, or empty text.
        finnhub-python is synchronous — run in thread executor.
        """
        import asyncio

        try:
            today = date.today().isoformat()
            yesterday = (date.today() - timedelta(days=1)).isoformat()
            articles = await asyncio.to_thread(
                self._client.company_news, ticker, _from=yesterday, to=today
            )
        except Exception as exc:
            log.error("finnhub_news_fetch_failed", ticker=ticker, error=str(exc))
            return None

        texts = [
            (a.get("headline", "") + ". " + a.get("summary", ""))
            for a in (articles or [])
            if a.get("headline")
        ]
        if not texts:
            return None

        combined = " | ".join(texts)[:1500]
        score = score_text(combined)
        if score is None:
            return None

        # raw_text: first 500 chars of the FinBERT input (CONTEXT.md decision)
        raw_text = combined[:500]
        return (score, raw_text)
