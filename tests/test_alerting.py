"""Tests for APEX Telegram alerting. Uses unittest.mock to avoid live Telegram calls."""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from apex.infra.alerting import (
    AlertLevel, send_alert, halt_handler, status_handler,
    build_bot, halt_event
)


@pytest.fixture(autouse=True)
def reset_halt_event():
    """Reset halt_event before each test to avoid state leakage."""
    halt_event.clear()
    yield
    halt_event.clear()


@pytest.mark.asyncio
async def test_send_alert_critical_prefixes_correctly():
    bot = AsyncMock()
    await send_alert(bot, "123", AlertLevel.CRITICAL, "circuit breaker triggered")
    bot.send_message.assert_awaited_once()
    call_text = bot.send_message.call_args.kwargs["text"]
    assert call_text.startswith("[CRITICAL]")
    assert "circuit breaker triggered" in call_text


@pytest.mark.asyncio
async def test_send_alert_warning_prefix():
    bot = AsyncMock()
    await send_alert(bot, "123", AlertLevel.WARNING, "regime shift detected")
    call_text = bot.send_message.call_args.kwargs["text"]
    assert call_text.startswith("[WARNING]")


@pytest.mark.asyncio
async def test_send_alert_info_prefix():
    bot = AsyncMock()
    await send_alert(bot, "123", AlertLevel.INFO, "session open: 3 signals staged")
    call_text = bot.send_message.call_args.kwargs["text"]
    assert call_text.startswith("[INFO]")


@pytest.mark.asyncio
async def test_send_alert_swallows_telegram_exception():
    """Alert failures must not crash the main loop."""
    bot = AsyncMock()
    bot.send_message.side_effect = Exception("network error")
    # Should not raise
    await send_alert(bot, "123", AlertLevel.CRITICAL, "test")


@pytest.mark.asyncio
async def test_halt_handler_sets_halt_event():
    update = MagicMock()
    update.message.reply_text = AsyncMock()
    update.effective_user.username = "testuser"
    context = MagicMock()
    assert not halt_event.is_set()
    await halt_handler(update, context)
    assert halt_event.is_set()


@pytest.mark.asyncio
async def test_halt_handler_sends_reply():
    update = MagicMock()
    update.message.reply_text = AsyncMock()
    update.effective_user.username = "testuser"
    context = MagicMock()
    await halt_handler(update, context)
    update.message.reply_text.assert_awaited_once()


def test_build_bot_registers_handlers():
    """build_bot must register /halt and /status without calling Telegram API."""
    with patch("apex.infra.alerting.ApplicationBuilder") as mock_builder:
        mock_app = MagicMock()
        mock_builder.return_value.token.return_value.build.return_value = mock_app
        result = build_bot("fake_token")
        assert mock_app.add_handler.call_count == 2
