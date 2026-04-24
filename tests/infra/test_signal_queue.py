"""TDD tests for signal_queue.py — stage_signals, send_signal_cards, _expire_signal.

RED phase: these tests fail before implementation is written.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from apex.strategies.base import StrategySignal


def _make_signal(da_penalty: float = 0.0, ticker: str = "TSLA") -> StrategySignal:
    return StrategySignal(
        signal_id=str(uuid.uuid4()),
        ts=datetime.utcnow(),
        ticker=ticker,
        strategy_type="B&R",
        regime_state="Trending-Bullish",
        entry_price=100.0,
        stop_loss=99.0,
        target_price=102.0,
        position_size_usd=1000.0,
        da_penalty=da_penalty,
    )


# ---------------------------------------------------------------------------
# stage_signals
# ---------------------------------------------------------------------------

class TestStageSignals:
    def test_sorts_by_da_penalty_ascending(self):
        """stage_signals returns signals sorted by da_penalty ascending."""
        from apex.infra.signal_queue import stage_signals

        repo = MagicMock()
        s1 = _make_signal(da_penalty=0.20)
        s2 = _make_signal(da_penalty=0.00)
        s3 = _make_signal(da_penalty=0.10)

        result = stage_signals([s1, s2, s3], repo)

        assert [sig.da_penalty for sig in result] == [0.00, 0.10, 0.20]

    def test_calls_upsert_signal_log_for_each_signal(self):
        """stage_signals calls repo.upsert_signal_log for every signal."""
        from apex.infra.signal_queue import stage_signals

        repo = MagicMock()
        signals = [_make_signal(0.0), _make_signal(0.05), _make_signal(0.10)]
        stage_signals(signals, repo)

        assert repo.upsert_signal_log.call_count == 3

    def test_returns_sorted_list(self):
        """stage_signals returns the sorted list (not None or empty)."""
        from apex.infra.signal_queue import stage_signals

        repo = MagicMock()
        signals = [_make_signal(0.10), _make_signal(0.0)]
        result = stage_signals(signals, repo)

        assert len(result) == 2
        assert result[0].da_penalty == 0.0
        assert result[1].da_penalty == 0.10

    def test_empty_list_returns_empty(self):
        """stage_signals handles empty input gracefully."""
        from apex.infra.signal_queue import stage_signals

        repo = MagicMock()
        result = stage_signals([], repo)

        assert result == []
        repo.upsert_signal_log.assert_not_called()


# ---------------------------------------------------------------------------
# _expire_signal
# ---------------------------------------------------------------------------

class TestExpireSignal:
    def test_skips_update_when_operator_already_confirmed(self):
        """_expire_signal returns early when get_signal_confirmed returns non-None."""
        from apex.infra.signal_queue import _expire_signal

        repo = MagicMock()
        repo.get_signal_confirmed.return_value = True  # operator already confirmed

        bot = AsyncMock()
        signal_id = str(uuid.uuid4())

        asyncio.run(_expire_signal(
            bot=bot,
            chat_id="12345",
            message_id=99,
            signal_id=signal_id,
            repo=repo,
            delay_seconds=0,  # no sleep in test
        ))

        # Must check confirmation state
        repo.get_signal_confirmed.assert_called_once_with(signal_id)
        # Must NOT update expired when operator acted
        repo.update_signal_expired.assert_not_called()
        # Must NOT edit message (already resolved by operator)
        bot.edit_message_text.assert_not_called()

    def test_skips_update_when_operator_rejected(self):
        """_expire_signal returns early when operator rejected (False, not None)."""
        from apex.infra.signal_queue import _expire_signal

        repo = MagicMock()
        repo.get_signal_confirmed.return_value = False  # operator rejected

        bot = AsyncMock()
        signal_id = str(uuid.uuid4())

        asyncio.run(_expire_signal(
            bot=bot,
            chat_id="12345",
            message_id=99,
            signal_id=signal_id,
            repo=repo,
            delay_seconds=0,
        ))

        repo.update_signal_expired.assert_not_called()
        bot.edit_message_text.assert_not_called()

    def test_updates_expired_and_edits_message_when_no_action(self):
        """_expire_signal calls update_signal_expired and edits message when still pending."""
        from apex.infra.signal_queue import _expire_signal

        repo = MagicMock()
        repo.get_signal_confirmed.return_value = None  # still pending

        bot = AsyncMock()
        signal_id = str(uuid.uuid4())

        asyncio.run(_expire_signal(
            bot=bot,
            chat_id="12345",
            message_id=99,
            signal_id=signal_id,
            repo=repo,
            delay_seconds=0,
        ))

        repo.get_signal_confirmed.assert_called_once_with(signal_id)
        repo.update_signal_expired.assert_called_once_with(signal_id)
        bot.edit_message_text.assert_called_once()
        # Verify message content
        call_kwargs = bot.edit_message_text.call_args
        assert "[EXPIRED]" in str(call_kwargs)

    def test_telegram_error_suppressed_on_edit(self):
        """_expire_signal suppresses exceptions from edit_message_text."""
        from apex.infra.signal_queue import _expire_signal

        repo = MagicMock()
        repo.get_signal_confirmed.return_value = None

        bot = AsyncMock()
        bot.edit_message_text.side_effect = Exception("TelegramError")

        signal_id = str(uuid.uuid4())

        # Should not raise
        asyncio.run(_expire_signal(
            bot=bot,
            chat_id="12345",
            message_id=99,
            signal_id=signal_id,
            repo=repo,
            delay_seconds=0,
        ))

        # update_signal_expired must still be called before the suppressed edit
        repo.update_signal_expired.assert_called_once_with(signal_id)


# ---------------------------------------------------------------------------
# send_signal_cards
# ---------------------------------------------------------------------------

class TestSendSignalCards:
    def test_sends_one_message_per_signal(self):
        """send_signal_cards sends exactly one Telegram message per signal."""
        from apex.infra.signal_queue import send_signal_cards

        repo = MagicMock()
        bot = AsyncMock()
        mock_msg = MagicMock()
        mock_msg.message_id = 1
        bot.send_message.return_value = mock_msg

        signals = [_make_signal(0.0), _make_signal(0.05)]

        asyncio.run(send_signal_cards(signals, bot, "12345", repo))

        assert bot.send_message.call_count == 2

    def test_message_contains_signal_fields(self):
        """send_signal_cards formats message with ticker, strategy, entry, stop, target."""
        from apex.infra.signal_queue import send_signal_cards

        repo = MagicMock()
        bot = AsyncMock()
        mock_msg = MagicMock()
        mock_msg.message_id = 42
        bot.send_message.return_value = mock_msg

        sig = _make_signal(da_penalty=0.0, ticker="NVDA")
        sig.strategy_type = "SDM"
        sig.regime_state = "Trending-Bullish"
        sig.entry_price = 123.45
        sig.stop_loss = 120.00
        sig.target_price = 130.00

        asyncio.run(send_signal_cards([sig], bot, "99999", repo))

        call_kwargs = bot.send_message.call_args
        text = str(call_kwargs)
        assert "NVDA" in text
        assert "SDM" in text
        assert "[SIGNAL]" in text
