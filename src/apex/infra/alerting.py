"""Telegram alerting foundation for APEX. ALRT-01 through ALRT-04."""
from __future__ import annotations
import asyncio
import enum
import structlog
from typing import TYPE_CHECKING

from telegram import Bot, Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, Application
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

if TYPE_CHECKING:
    from apex.data.repository import ApexRepository

log = structlog.get_logger()

# Shared halt flag — set by /halt command, checked by main session loop
halt_event: asyncio.Event = asyncio.Event()


class AlertLevel(str, enum.Enum):
    CRITICAL = "CRITICAL"
    WARNING = "WARNING"
    INFO = "INFO"


async def send_alert(
    bot: Bot, chat_id: str, level: AlertLevel | str, message: str
) -> None:
    """Send a severity-tagged Telegram message. All alerts route through here."""
    level_str = level.value if isinstance(level, AlertLevel) else str(level).upper()
    text = f"[{level_str}] {message}"
    try:
        await bot.send_message(chat_id=chat_id, text=text)
        log.info("alert_sent", level=level_str, message=message[:80])
    except Exception as exc:
        log.error("alert_send_failed", level=level_str, error=str(exc))


async def halt_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/halt — suspend all signal generation and order placement."""
    halt_event.set()
    log.critical("halt_command_received", user=update.effective_user.username)
    await update.message.reply_text(
        "[CRITICAL] HALT received. All signal generation suspended. "
        "Existing positions are NOT closed."
    )


async def status_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/status — return open positions, daily P&L, and active mode."""
    repo: ApexRepository | None = context.bot_data.get("repo")
    if repo is None:
        await update.message.reply_text("Status: repository not connected.")
        return

    pdt_count = repo.get_pdt_count(days=5)
    halted = "HALTED" if halt_event.is_set() else "RUNNING"
    mode = "Mode 1 Advisory (paper)" if True else "Mode 2 Autonomous"
    status_text = (
        f"Status: {halted}\n"
        f"Mode: {mode}\n"
        f"PDT count (rolling 5d): {pdt_count}\n"
        f"Open positions: N/A (Phase 3+)\n"
        f"Daily P&L: N/A (Phase 3+)"
    )
    await update.message.reply_text(status_text)


def build_bot(token: str) -> Application:
    """Build and return the Telegram Application with /halt and /status registered."""
    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("halt", halt_handler))
    app.add_handler(CommandHandler("status", status_handler))
    log.info("telegram_bot_built")
    return app


def create_scheduler(bot: Bot, chat_id: str) -> AsyncIOScheduler:
    """Create and configure the APScheduler instance with ALRT-03 digest jobs.

    Jobs registered:
    - Daily P&L INFO alert at 16:05 ET Mon-Fri
    - Weekly performance digest INFO alert every Sunday

    Caller is responsible for scheduler.start() and scheduler.shutdown().
    """
    scheduler = AsyncIOScheduler()

    async def _daily_pnl_alert() -> None:
        await send_alert(bot, chat_id, AlertLevel.INFO, "Daily P&L digest: N/A (Phase 3+). Session active.")

    async def _weekly_digest_alert() -> None:
        await send_alert(bot, chat_id, AlertLevel.INFO, "Weekly performance digest: N/A (Phase 3+). System healthy.")

    scheduler.add_job(
        _daily_pnl_alert,
        CronTrigger(day_of_week="mon-fri", hour=16, minute=5, timezone="America/New_York"),
        id="daily_pnl",
        name="Daily P&L digest",
        replace_existing=True,
    )
    scheduler.add_job(
        _weekly_digest_alert,
        CronTrigger(day_of_week="sun", hour=20, minute=0, timezone="America/New_York"),
        id="weekly_digest",
        name="Weekly performance digest",
        replace_existing=True,
    )

    log.info("scheduler_configured", jobs=["daily_pnl", "weekly_digest"])
    return scheduler
