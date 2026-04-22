"""Shared types and protocol for all sentiment collectors."""
from __future__ import annotations
from typing import Protocol, runtime_checkable

# Source names in the order used by pipeline.py orchestration.
# Google Trends and Fear & Greed are NOT in this list — they write to separate tables.
SOURCE_NAMES: list[str] = [
    "alpaca_news",
    "finnhub_news",
    "finnhub_social",
    "stocktwits",
    "reddit",
    "grok_xsearch",
]

@runtime_checkable
class SentimentCollector(Protocol):
    """Each collector implements this interface.

    Returns a tuple (score, raw_text) where:
        score: float in [-1, 1]
            +1.0 = maximally bullish
            -1.0 = maximally bearish
        raw_text: str — first 500 chars of the FinBERT input (CONTEXT.md decision)
            Used for DB storage in sentiment_signals.raw_text.
            For sources that do NOT use FinBERT (StockTwits, Grok), raw_text is
            a brief description of what was scored, also capped at 500 chars.

    Returns None if source failed, no data, or no scoreable content for this ticker.
    None signals the pipeline to exclude this source from the composite.
    Never return (0.0, ...) as a neutral placeholder — only return 0.0 if the model
    genuinely scores the text as neutral.
    """
    async def collect(self, ticker: str) -> tuple[float, str] | None: ...
