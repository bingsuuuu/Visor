"""Alpaca News (Benzinga-powered) sentiment collector."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

import structlog

from apex.sentiment.finbert import score_text

if TYPE_CHECKING:
    from apex.config import Settings

log = structlog.get_logger()


class AlpacaNewsCollector:
    """Fetch last-24h news for a ticker from Alpaca News API and score via FinBERT.

    Uses alpaca-py NewsClient (already in requirements.txt).
    Source name: "alpaca_news"

    Returns tuple[float, str] | None:
        float: FinBERT score in [-1, 1]
        str:   first 500 chars of the concatenated FinBERT input (CONTEXT.md decision)
    """

    def __init__(self, settings: "Settings") -> None:
        from alpaca.data.historical import NewsClient
        self._client = NewsClient(
            api_key=settings.alpaca_api_key,
            secret_key=settings.alpaca_secret_key,
        )

    async def collect(self, ticker: str) -> tuple[float, str] | None:
        """Return (FinBERT score, raw_text[:500]) for Alpaca News over last 24h.

        Returns None if no articles found or all texts empty.
        Runs NewsClient synchronously via asyncio.to_thread (blocking HTTP client).
        """
        import asyncio
        from alpaca.data.requests import NewsRequest

        try:
            start = datetime.now(timezone.utc) - timedelta(hours=24)
            req = NewsRequest(symbols=[ticker], start=start, limit=50)
            response = await asyncio.to_thread(self._client.get_news, req)
            articles = response.data.get("news", [])
        except Exception as exc:
            log.error("alpaca_news_fetch_failed", ticker=ticker, error=str(exc))
            return None

        texts = [
            (a.headline or "") + ". " + (a.summary or "")
            for a in articles
            if a.headline
        ]
        if not texts:
            return None

        # Concatenate all article texts; pre-truncate to 1500 chars for FinBERT
        combined = " | ".join(texts)[:1500]
        score = score_text(combined)
        if score is None:
            return None

        # raw_text: first 500 chars of the FinBERT input (CONTEXT.md decision)
        raw_text = combined[:500]
        return (score, raw_text)
