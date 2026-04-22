"""Reddit PRAW sentiment collector using asyncpraw + FinBERT.

Collects posts from r/wallstreetbets, r/stocks, r/options, r/investing.
Filters posts mentioning the ticker ($SYMBOL, SYMBOL word, or company name).
Scores concatenated title+body via FinBERT.
Source name: "reddit"

Locked parameters (CONTEXT.md):
- 25-50 posts per subreddit (limit=50 per sub), up to 200 total across all 4
- Time window: last 24 hours (filter by created_utc)
- Ticker match: $SYMBOL, or word-boundary SYMBOL, or company name — case-insensitive
- FinBERT input: title + body truncated so combined is <=1500 chars
- asyncpraw context manager used for proper session cleanup

Returns tuple[float, str] | None:
    float: FinBERT score in [-1, 1]
    str:   first 500 chars of the combined FinBERT input (CONTEXT.md decision)
"""
from __future__ import annotations
import re
import time
from typing import TYPE_CHECKING

import structlog

from apex.sentiment.finbert import score_text

if TYPE_CHECKING:
    from apex.config import Settings

log = structlog.get_logger()

_SUBREDDITS = ["wallstreetbets", "stocks", "options", "investing"]
_MAX_POSTS_PER_SUB = 50
_MAX_POSTS_TOTAL = 200
_24H_SECONDS = 86400


class RedditCollector:
    """Collect and FinBERT-score Reddit posts mentioning a ticker.

    Requires REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET in Settings.
    Uses asyncpraw for non-blocking Reddit API calls.
    """

    def __init__(self, settings: "Settings", company_names: dict[str, str] | None = None) -> None:
        """
        Args:
            settings: Settings dataclass with reddit_client_id and reddit_client_secret.
            company_names: Optional mapping of ticker -> company name for text matching.
                           E.g. {"NVDA": "Nvidia", "TSLA": "Tesla"}
        """
        if not settings.reddit_client_id or not settings.reddit_client_secret:
            raise ValueError("REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET must be set in .env")
        self._client_id = settings.reddit_client_id
        self._client_secret = settings.reddit_client_secret
        self._company_names = company_names or {}

    def _build_pattern(self, ticker: str) -> re.Pattern:
        """Build regex matching $TICKER, word-boundary TICKER, or company name."""
        company = self._company_names.get(ticker, "")
        parts = [
            rf"\${re.escape(ticker)}",       # $NVDA
            rf"\b{re.escape(ticker)}\b",     # NVDA (word boundary)
        ]
        if company:
            parts.append(rf"\b{re.escape(company)}\b")  # Nvidia
        return re.compile("|".join(parts), re.IGNORECASE)

    async def collect(self, ticker: str) -> tuple[float, str] | None:
        """Return (FinBERT score, raw_text[:500]) for Reddit posts mentioning this ticker (last 24h).

        Returns None if no matching posts found or FinBERT returns None.
        Uses async with context manager to ensure asyncpraw session is closed.
        """
        import asyncpraw

        pattern = self._build_pattern(ticker)
        cutoff = time.time() - _24H_SECONDS
        collected_texts: list[str] = []

        try:
            async with asyncpraw.Reddit(
                client_id=self._client_id,
                client_secret=self._client_secret,
                user_agent="apex-sentiment/2.0 (by apex-operator)",
            ) as reddit:
                for sub_name in _SUBREDDITS:
                    if len(collected_texts) >= _MAX_POSTS_TOTAL:
                        break
                    try:
                        sub = await reddit.subreddit(sub_name)
                        count = 0
                        async for post in sub.new(limit=_MAX_POSTS_PER_SUB):
                            # Filter: last 24 hours only
                            if post.created_utc < cutoff:
                                break  # sub.new() is reverse-chronological — stop early
                            if count >= _MAX_POSTS_PER_SUB:
                                break
                            text = (post.title or "") + " " + (post.selftext or "")
                            if pattern.search(text):
                                # FinBERT input: title + body, capped so combined <= 1500 chars
                                body_snippet = (post.selftext or "")[:400]
                                finbert_input = (post.title or "") + " " + body_snippet
                                collected_texts.append(finbert_input[:1500])
                                count += 1
                            if len(collected_texts) >= _MAX_POSTS_TOTAL:
                                break
                    except Exception as sub_exc:
                        log.warning(
                            "reddit_subreddit_failed",
                            subreddit=sub_name,
                            ticker=ticker,
                            error=str(sub_exc),
                        )
                        continue  # Skip this subreddit, continue with others
        except Exception as exc:
            log.error("reddit_collect_failed", ticker=ticker, error=str(exc))
            return None

        if not collected_texts:
            return None

        # Concatenate all matching post texts; truncate combined to 1500 chars for FinBERT
        combined = " | ".join(collected_texts)[:1500]
        score = score_text(combined)
        if score is None:
            return None

        # raw_text: first 500 chars of the FinBERT input (CONTEXT.md decision)
        raw_text = combined[:500]
        return (score, raw_text)
