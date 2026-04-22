"""Grok x_search sentiment collector.

Uses xai-sdk with x_search tool to query X/Twitter sentiment per ticker.
Cost: $5/1000 x_search calls → $0.005 per call.
Hard cap: $0.05/day = 10 calls maximum per UTC calendar day.

Key behaviours (CONTEXT.md):
- One call per ticker per session
- Cap accumulator keyed by UTC date — resets automatically at midnight UTC
- On cap reached: log warning, return None for this and all remaining tickers
- On API error or rate limit: log error, return None, no retry
- Grok returns a directional score directly (not raw text → no FinBERT needed)
- xai-sdk is synchronous — wrapped with asyncio.to_thread()

Returns tuple[float, str] | None:
    float: parsed score in [-1, 1]
    str:   brief description of the data scored (capped at 500 chars), e.g.
           "Grok x_search: ticker=NVDA raw_response=0.7"

Source name: "grok_xsearch"
"""
from __future__ import annotations
from datetime import date
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from apex.config import Settings

log = structlog.get_logger()

GROK_DAILY_CAP = 0.05      # $0.05/day
COST_PER_CALL = 0.005      # $5/1000 calls
GROK_MODEL = "grok-4-1-fast"

# Cost accumulator keyed by UTC date string "YYYY-MM-DD"
# This prevents carry-over across calendar days if the process runs continuously.
_grok_spend: dict[str, float] = {}


def _today_key() -> str:
    return date.today().isoformat()


def _get_today_spend() -> float:
    return _grok_spend.get(_today_key(), 0.0)


def _add_spend(amount: float) -> None:
    key = _today_key()
    _grok_spend[key] = round(_grok_spend.get(key, 0.0) + amount, 6)


class GrokXSearchCollector:
    """Collect X/Twitter directional sentiment via Grok x_search tool.

    Returns (score, raw_text) tuple where score is in [-1, 1] and raw_text
    is a brief description of the data point.
    Returns None if daily cap reached, API error, or parse failure.
    """

    def __init__(self, settings: "Settings") -> None:
        if not settings.grok_api_key:
            raise ValueError("GROK_API_KEY not configured in .env")
        self._api_key = settings.grok_api_key

    async def collect(self, ticker: str) -> tuple[float, str] | None:
        """Query Grok x_search for ticker sentiment; enforce $0.05/day cap.

        On cap: returns None immediately, logs warning.
        On success: parses first float in response, increments accumulator,
                    returns (score, description[:500]).
        xai-sdk chat.stream() is synchronous — run via asyncio.to_thread().
        """
        import asyncio
        import re

        current_spend = _get_today_spend()
        if current_spend >= GROK_DAILY_CAP:
            log.warning(
                "grok_cap_reached",
                ticker=ticker,
                spend_today=current_spend,
                cap=GROK_DAILY_CAP,
            )
            return None

        def _call_grok() -> str | None:
            """Synchronous Grok call — executed in thread pool."""
            try:
                from xai_sdk import Client
                from xai_sdk.chat import user as xai_user
                from xai_sdk.tools import x_search

                client = Client(api_key=self._api_key)
                chat = client.chat.create(model=GROK_MODEL, tools=[x_search()])
                chat.append(xai_user(
                    f"Search X/Twitter for very recent posts about {ticker} stock. "
                    f"Based on the sentiment in those posts, reply with ONLY a single "
                    f"number between -1.0 (very bearish) and 1.0 (very bullish). "
                    f"No explanation — just the number."
                ))
                # chat.stream() is a synchronous generator
                full_text = ""
                for chunk in chat.stream():
                    if hasattr(chunk, "content") and chunk.content:
                        full_text += chunk.content
                return full_text.strip()
            except Exception as exc:
                log.error("grok_call_failed", ticker=ticker, error=str(exc))
                return None

        try:
            response_text = await asyncio.to_thread(_call_grok)
        except Exception as exc:
            log.error("grok_thread_failed", ticker=ticker, error=str(exc))
            return None

        if response_text is None:
            return None

        # Parse first float from response (e.g. "0.7" or "-0.3" or "Score: 0.8")
        match = re.search(r"-?\d+\.?\d*", response_text)
        if not match:
            log.warning("grok_parse_failed", ticker=ticker, response=response_text[:100])
            return None

        raw_score = float(match.group())
        # Clamp to [-1, 1]
        score = max(-1.0, min(1.0, raw_score))
        _add_spend(COST_PER_CALL)
        log.info(
            "grok_collected",
            ticker=ticker,
            score=score,
            spend_today=_get_today_spend(),
        )
        # raw_text: brief description of the scored data (no FinBERT text to store)
        raw_text = f"Grok x_search: ticker={ticker} raw_response={response_text[:200]}"[:500]
        return (round(score, 4), raw_text)
