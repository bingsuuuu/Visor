"""Live data ingest for APEX. INF-03: Alpaca WebSocket with exponential backoff + yfinance fallback."""
from __future__ import annotations
import asyncio
import structlog
from typing import Callable, Awaitable, TYPE_CHECKING

import pandas as pd
from alpaca.data.live import StockDataStream
from alpaca.data.enums import DataFeed

if TYPE_CHECKING:
    from apex.data.repository import ApexRepository

log = structlog.get_logger()

INITIAL_BACKOFF: float = 1.0
MAX_BACKOFF: float = 60.0


class ReconnectingStream:
    """
    Wraps Alpaca StockDataStream with exponential backoff reconnect.

    Architecture: bar callbacks enqueue data into asyncio.Queue.
    A separate consumer coroutine (consume_bars) drains the queue and writes to DuckDB.
    This prevents DuckDB single-writer violation from background threads.
    """

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        tickers: list[str],
        bar_queue: asyncio.Queue,
        on_fallback: Callable[[], Awaitable[None]],
        on_disconnect_alert: Callable[[str], Awaitable[None]] | None = None,
        feed: DataFeed = DataFeed.IEX,  # IEX is free; SIP requires paid subscription
    ) -> None:
        self._api_key = api_key
        self._secret_key = secret_key
        self._tickers = tickers
        self._bar_queue = bar_queue
        self._on_fallback = on_fallback
        self._on_disconnect_alert = on_disconnect_alert
        self._feed = feed
        self._backoff = INITIAL_BACKOFF

    async def _bar_callback(self, bar) -> None:
        """Enqueue bar data. Never writes to DuckDB directly."""
        await self._bar_queue.put(bar)

    async def run(self) -> None:
        """Main reconnect loop with exponential backoff."""
        while True:
            try:
                stream = StockDataStream(
                    self._api_key, self._secret_key, feed=self._feed
                )
                stream.subscribe_bars(self._bar_callback, *self._tickers)
                log.info("websocket_connected", feed=self._feed.value, tickers=self._tickers)
                await stream.run()  # blocks until clean disconnect
                # Only reset backoff on clean (non-exception) disconnect
                self._backoff = INITIAL_BACKOFF
            except Exception as exc:
                log.warning("websocket_disconnected", error=str(exc), backoff=self._backoff)

                if self._on_disconnect_alert:
                    try:
                        await self._on_disconnect_alert(
                            f"Alpaca WebSocket disconnected. Backoff: {self._backoff}s. Error: {exc}"
                        )
                    except Exception:
                        pass  # alert failure must not crash the ingest loop

                if self._backoff >= MAX_BACKOFF:
                    log.critical("websocket_fallback_activated", reason="max_backoff_reached")
                    await self._on_fallback()
                    return  # hand off to yfinance fallback; this loop exits

                await asyncio.sleep(self._backoff)
                self._backoff = min(self._backoff * 2, MAX_BACKOFF)


async def consume_bars(
    bar_queue: asyncio.Queue,
    repo: "ApexRepository",
) -> None:
    """
    Single consumer that drains bar_queue and writes to DuckDB.
    Must run as a separate asyncio task alongside ReconnectingStream.run().
    """
    while True:
        bar = await bar_queue.get()
        try:
            df = pd.DataFrame([{
                "ticker": bar.symbol,
                "ts": pd.Timestamp(bar.timestamp).tz_localize(None).to_pydatetime(),
                "open": float(bar.open),
                "high": float(bar.high),
                "low": float(bar.low),
                "close": float(bar.close),
                "volume": int(bar.volume),
            }])
            repo.upsert_ohlcv(df)
        except Exception as exc:
            log.error("consume_bar_failed", error=str(exc))
        finally:
            bar_queue.task_done()
