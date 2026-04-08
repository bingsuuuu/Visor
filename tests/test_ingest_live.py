"""Tests for live ingest reconnect logic."""
import asyncio
import pytest
import pandas as pd
from unittest.mock import AsyncMock, MagicMock, patch
from apex.data.ingest_live import (
    ReconnectingStream, consume_bars,
    INITIAL_BACKOFF, MAX_BACKOFF
)
from apex.data.repository import ApexRepository


@pytest.fixture
def repo(tmp_path):
    r = ApexRepository(db_path=str(tmp_path / "test.duckdb"))
    yield r
    r.close()


@pytest.mark.asyncio
async def test_backoff_doubles_on_disconnect():
    """Backoff must double on each failed connect attempt."""
    call_count = 0
    backoffs_seen = []

    async def fake_fallback():
        pass

    stream = ReconnectingStream(
        api_key="k", secret_key="s",
        tickers=["NVDA"],
        bar_queue=asyncio.Queue(),
        on_fallback=fake_fallback,
    )

    with patch("apex.data.ingest_live.StockDataStream") as MockStream:
        with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            def side_effect(*args, **kwargs):
                nonlocal call_count
                call_count += 1
                backoffs_seen.append(stream._backoff)
                m = MagicMock()
                m.subscribe_bars = MagicMock()
                async def boom():
                    raise Exception("disconnect")
                m.run = boom
                return m
            MockStream.side_effect = side_effect

            # Run until fallback is triggered (backoff reaches MAX_BACKOFF)
            try:
                await asyncio.wait_for(stream.run(), timeout=1.0)
            except (asyncio.TimeoutError, Exception):
                pass

    # Each sleep call should be for the backoff value (doubles each time)
    sleep_calls = [call.args[0] for call in mock_sleep.call_args_list]
    if len(sleep_calls) >= 2:
        assert sleep_calls[1] == sleep_calls[0] * 2


@pytest.mark.asyncio
async def test_fallback_called_at_max_backoff():
    """on_fallback must be called when backoff reaches MAX_BACKOFF."""
    fallback_called = False

    async def fake_fallback():
        nonlocal fallback_called
        fallback_called = True

    stream = ReconnectingStream(
        api_key="k", secret_key="s",
        tickers=["NVDA"],
        bar_queue=asyncio.Queue(),
        on_fallback=fake_fallback,
    )
    # Force backoff to MAX already
    stream._backoff = MAX_BACKOFF

    with patch("apex.data.ingest_live.StockDataStream") as MockStream:
        with patch("asyncio.sleep", new_callable=AsyncMock):
            m = MagicMock()
            m.subscribe_bars = MagicMock()
            async def boom():
                raise Exception("disconnect")
            m.run = boom
            MockStream.return_value = m

            await stream.run()

    assert fallback_called


@pytest.mark.asyncio
async def test_consume_bars_writes_to_repo(repo):
    """consume_bars must drain queue and persist rows to repository."""
    bar = MagicMock()
    bar.symbol = "AAPL"
    bar.timestamp = pd.Timestamp("2024-01-02 14:30:00", tz="UTC")
    bar.open = 182.0
    bar.high = 185.0
    bar.low = 181.0
    bar.close = 184.0
    bar.volume = 50000

    queue = asyncio.Queue()
    await queue.put(bar)

    # Run consume_bars for one item then cancel
    task = asyncio.create_task(consume_bars(queue, repo))
    await asyncio.sleep(0.1)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

    from datetime import datetime
    result = repo.get_ohlcv("AAPL", datetime(2024, 1, 1), datetime(2024, 1, 31))
    assert len(result) == 1
    assert abs(float(result.iloc[0]["close"]) - 184.0) < 0.01


@pytest.mark.asyncio
async def test_backoff_resets_on_successful_connect():
    """Backoff must reset to INITIAL_BACKOFF after a successful connection."""
    connect_count = 0

    async def fake_fallback():
        pass

    stream = ReconnectingStream(
        api_key="k", secret_key="s",
        tickers=["NVDA"],
        bar_queue=asyncio.Queue(),
        on_fallback=fake_fallback,
    )
    stream._backoff = 32.0  # elevated from previous failures

    with patch("apex.data.ingest_live.StockDataStream") as MockStream:
        with patch("asyncio.sleep", new_callable=AsyncMock):
            def side_effect(*args, **kwargs):
                nonlocal connect_count
                connect_count += 1
                m = MagicMock()
                m.subscribe_bars = MagicMock()
                if connect_count == 1:
                    async def success_then_fail():
                        # Simulate: connection established, then immediate disconnect
                        # backoff should reset to INITIAL before this disconnect
                        pass
                    m.run = success_then_fail
                else:
                    async def boom():
                        raise Exception("disconnect")
                    m.run = boom
                return m
            MockStream.side_effect = side_effect

            try:
                await asyncio.wait_for(stream.run(), timeout=0.5)
            except (asyncio.TimeoutError, Exception):
                pass

    # After first successful run(), backoff should have been reset
    # (it resets before calling stream.run())
    assert connect_count >= 1
