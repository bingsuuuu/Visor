"""Tests for APEX Telegram alerting. Uses unittest.mock to avoid live Telegram calls."""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from apex.infra.alerting import (
    AlertLevel, send_alert, halt_handler, status_handler,
    build_bot, halt_event, create_scheduler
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
        build_bot("fake_token")
        assert mock_app.add_handler.call_count == 3  # /halt, /status, CallbackQueryHandler


def test_create_scheduler_registers_two_jobs():
    """create_scheduler() must register exactly 2 jobs without starting the scheduler."""
    bot = AsyncMock()
    scheduler = create_scheduler(bot, "123")
    assert len(scheduler.get_jobs()) == 2
    job_ids = {job.id for job in scheduler.get_jobs()}
    assert "daily_pnl" in job_ids
    assert "weekly_digest" in job_ids


def test_create_scheduler_daily_job_trigger():
    """Daily P&L job must be a CronTrigger targeting 16:05 ET Mon-Fri."""
    bot = AsyncMock()
    scheduler = create_scheduler(bot, "123")
    daily_job = next(j for j in scheduler.get_jobs() if j.id == "daily_pnl")
    trigger_repr = str(daily_job.trigger)
    assert "mon-fri" in trigger_repr
    assert "16" in trigger_repr
    assert "5" in trigger_repr


def test_create_scheduler_weekly_job_trigger():
    """Weekly digest job must be a CronTrigger targeting Sunday."""
    bot = AsyncMock()
    scheduler = create_scheduler(bot, "123")
    weekly_job = next(j for j in scheduler.get_jobs() if j.id == "weekly_digest")
    trigger_repr = str(weekly_job.trigger)
    assert "sun" in trigger_repr


@pytest.mark.asyncio
async def test_daily_pnl_job_calls_send_alert():
    """Daily P&L job function must call send_alert with AlertLevel.INFO."""
    bot = AsyncMock()
    chat_id = "456"
    scheduler = create_scheduler(bot, chat_id)
    daily_job = next(j for j in scheduler.get_jobs() if j.id == "daily_pnl")
    await daily_job.func()
    bot.send_message.assert_awaited_once()
    call_text = bot.send_message.call_args.kwargs["text"]
    assert call_text.startswith("[INFO]")
    assert "P&L" in call_text


@pytest.mark.asyncio
async def test_weekly_digest_job_calls_send_alert():
    """Weekly digest job function must call send_alert with AlertLevel.INFO."""
    bot = AsyncMock()
    chat_id = "456"
    scheduler = create_scheduler(bot, chat_id)
    weekly_job = next(j for j in scheduler.get_jobs() if j.id == "weekly_digest")
    await weekly_job.func()
    bot.send_message.assert_awaited_once()
    call_text = bot.send_message.call_args.kwargs["text"]
    assert call_text.startswith("[INFO]")
    assert "digest" in call_text.lower()
