"""StockTwits bull/bear sentiment collector.

Uses the public StockTwits REST API — no authentication required.
Endpoint returns the 30 most recent messages with optional Bullish/Bearish labels.
Source name: "stocktwits"

No FinBERT needed — StockTwits labels are pre-computed. Score is:
    (bullish_count - bearish_count) / total_labeled_count
Returns None if no labeled messages in the batch.

Returns tuple[float, str] | None:
    float: normalised bull/bear ratio in [-1, 1]
    str:   brief description of the data (capped at 500 chars), e.g.
           "StockTwits: bull=12 bear=5 total_labeled=17 ticker=NVDA"
"""
from __future__ import annotations
import structlog

log = structlog.get_logger()

_STOCKTWITS_URL = "https://api.stocktwits.com/api/2/streams/symbol/{ticker}.json"


class StockTwitsCollector:
    """Collect StockTwits bull/bear ratio for a ticker via public REST API.

    Note: The public endpoint returns only the 30 most recent messages regardless
    of time window. This is accepted (CONTEXT.md). No retries — source returns
    what it has or we skip it.
    """

    def __init__(self) -> None:
        # No credentials needed for public StockTwits endpoint
        pass

    async def collect(self, ticker: str) -> tuple[float, str] | None:
        """Return (normalised bull/bear ratio in [-1, 1], raw_text description).

        Returns None if:
        - HTTP response is not 200
        - No messages with Bullish/Bearish labels in the batch
        - Any network error
        """
        import aiohttp

        url = _STOCKTWITS_URL.format(ticker=ticker)
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    url, timeout=aiohttp.ClientTimeout(total=10)
                ) as resp:
                    if resp.status != 200:
                        log.warning(
                            "stocktwits_non_200",
                            ticker=ticker,
                            status=resp.status,
                        )
                        return None
                    data = await resp.json()
        except Exception as exc:
            log.error("stocktwits_fetch_failed", ticker=ticker, error=str(exc))
            return None

        messages = data.get("messages", [])
        bull = sum(
            1 for m in messages
            if m.get("entities", {}).get("sentiment", {}).get("basic") == "Bullish"
        )
        bear = sum(
            1 for m in messages
            if m.get("entities", {}).get("sentiment", {}).get("basic") == "Bearish"
        )
        total = bull + bear
        if total == 0:
            return None  # No labeled messages — do not write neutral placeholder

        # Normalised to [-1, 1]: +1 = all bullish, -1 = all bearish
        score = round((bull - bear) / total, 4)
        raw_text = f"StockTwits: bull={bull} bear={bear} total_labeled={total} ticker={ticker}"[:500]
        return (score, raw_text)
