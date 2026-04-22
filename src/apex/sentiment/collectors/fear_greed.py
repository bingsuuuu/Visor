"""Fear & Greed Index collector.

Polls alternative.me/fng/ free JSON endpoint. No authentication required.
Stores raw score (0-100) in macro_sentiment table (NOT sentiment_signals).
Fear & Greed is NOT part of the composite score — it operates as a session-level
gate/modifier only (CONTEXT.md):
  - Score < 25 (Extreme Fear): suppresses new bullish entries
  - Score > 75 (Extreme Greed): adds +0.05 DA penalty (downstream Phase 5)

This collector does NOT implement the SentimentCollector Protocol — it is called
once per session (not per ticker) and writes to a different table.
"""
from __future__ import annotations
import structlog

log = structlog.get_logger()

_FNG_URL = "https://api.alternative.me/fng/?limit=1&format=json"

EXTREME_FEAR_THRESHOLD = 25.0
EXTREME_GREED_THRESHOLD = 75.0
GREED_DA_PENALTY = 0.05


class FearGreedCollector:
    """Collect current Fear & Greed Index from alternative.me.

    Called once per session, not per ticker.
    Returns the raw score as float (0-100), or None on failure.
    """

    async def collect_score(self) -> float | None:
        """Fetch current Fear & Greed score.

        Returns float in [0, 100]:
            0-24: Extreme Fear
            25-49: Fear
            50: Neutral
            51-74: Greed
            75-100: Extreme Greed
        Returns None if HTTP request fails or response is malformed.
        """
        import aiohttp

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    _FNG_URL, timeout=aiohttp.ClientTimeout(total=10)
                ) as resp:
                    if resp.status != 200:
                        log.warning(
                            "fear_greed_non_200",
                            status=resp.status,
                        )
                        return None
                    data = await resp.json(content_type=None)
        except Exception as exc:
            log.error("fear_greed_fetch_failed", error=str(exc))
            return None

        entries = (data or {}).get("data", [])
        if not entries:
            log.warning("fear_greed_empty_response")
            return None

        try:
            score = float(entries[0]["value"])
        except (KeyError, ValueError, TypeError) as exc:
            log.error("fear_greed_parse_failed", error=str(exc))
            return None

        log.info(
            "fear_greed_collected",
            score=score,
            classification=entries[0].get("value_classification", "unknown"),
        )
        return score

    def is_extreme_fear(self, score: float) -> bool:
        return score < EXTREME_FEAR_THRESHOLD

    def is_extreme_greed(self, score: float) -> bool:
        return score > EXTREME_GREED_THRESHOLD
