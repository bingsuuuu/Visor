"""APEX session entrypoint. python -m apex.main [--dry-run] [--ingest-only]

Session startup:
  1. Load config and settings
  2. Initialise repository (creates DB + schema if absent)
  3. Run historical ingest if DB is sparsely populated (first run)
  4. Run preprocessing on most recent training window
  5. Display PDT counter (informational)
  6. Start Telegram bot in background asyncio task
  7. Print session summary JSON to stdout

Flags:
  --dry-run       Validate imports, config, and connectivity. No DB writes, no API calls.
  --ingest-only   Run historical ingest only, then exit.
"""
from __future__ import annotations
import argparse
import asyncio
import sys

import structlog

log = structlog.get_logger()


def _configure_logging(log_level: str) -> None:
    import logging
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.stdlib.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.PrintLoggerFactory(),
    )
    logging.basicConfig(level=getattr(logging, log_level.upper(), logging.INFO))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="APEX session runner")
    parser.add_argument("--dry-run", action="store_true", help="Validate only, no DB writes")
    parser.add_argument("--ingest-only", action="store_true", help="Run historical ingest and exit")
    return parser.parse_args()


async def run_session(dry_run: bool = False, ingest_only: bool = False) -> None:
    """Main session coroutine. All Phase 1 components wired here."""
    from apex.config import load_config, get_tickers

    # Load config (always safe — no network calls)
    try:
        cfg = load_config()
        tickers = get_tickers(cfg)
        log.info("config_loaded", tickers=tickers, n_tickers=len(tickers))
    except Exception as exc:
        log.error("config_load_failed", error=str(exc))
        sys.exit(1)

    if dry_run:
        # Dry-run: verify imports and config only. No DB, no network.
        log.info("dry_run_complete", status="ok", tickers=tickers, n_tickers=len(tickers))
        print('{"event": "dry_run_complete", "status": "ok", "tickers": ' + str(tickers) + '}')
        return

    # Live run: initialise repository
    from apex.data.repository import ApexRepository
    from apex.data.pdt_counter import get_pdt_count
    from apex.infra.secrets import get_settings

    try:
        settings = get_settings()
    except KeyError as exc:
        log.error("settings_missing", error=str(exc))
        sys.exit(1)

    repo = ApexRepository(db_path=settings.db_path)

    try:
        if ingest_only:
            from apex.data.ingest_historical import ingest_all_historical
            result = ingest_all_historical(
                repo, tickers,
                alpaca_api_key=settings.alpaca_api_key,
                alpaca_secret_key=settings.alpaca_secret_key,
            )
            log.info("ingest_complete", **result)
            return

        # Normal session startup
        pdt_count = get_pdt_count(repo)
        log.info("session_startup", pdt_rolling_5d=pdt_count, mode="Mode1-Advisory-Paper")

        # Start Telegram bot in background
        from apex.infra.alerting import build_bot, send_alert, AlertLevel, halt_event, create_scheduler
        bot_app = build_bot(settings.telegram_bot_token)
        bot_app.bot_data["repo"] = repo

        async with bot_app:
            await bot_app.start()
            await send_alert(
                bot_app.bot, settings.telegram_chat_id, AlertLevel.INFO,
                f"APEX session open. Tickers: {', '.join(tickers)}. PDT(5d): {pdt_count}. Mode: Mode1-Advisory-Paper."
            )

            # Start APScheduler — daily P&L at 16:05 ET, weekly digest Sunday (ALRT-03)
            scheduler = create_scheduler(bot_app.bot, settings.telegram_chat_id)
            scheduler.start()
            log.info("scheduler_started")

            log.info("session_open", tickers=tickers, pdt_count=pdt_count)

            # Phase 2: Collect sentiment from all 8 sources at session open
            from apex.sentiment.pipeline import collect_all_sentiment
            sentiment_result = await collect_all_sentiment(tickers, repo, settings, cfg)
            log.info("sentiment_complete", **sentiment_result)

            # Phase 1: no live trading loop — session open confirmed, exit cleanly
            await send_alert(
                bot_app.bot, settings.telegram_chat_id, AlertLevel.INFO,
                "Phase 1 session open complete. Awaiting Phase 3 strategy engine."
            )
            scheduler.shutdown(wait=False)
            await bot_app.stop()

    finally:
        repo.close()


def main() -> None:
    args = _parse_args()
    log_level = "INFO"
    try:
        from apex.config import load_config
        load_config()
        from apex.infra.secrets import get_settings
        try:
            settings_obj = get_settings()
            log_level = settings_obj.log_level
        except Exception:
            log_level = "INFO"
    except Exception:
        log_level = "INFO"

    _configure_logging(log_level)
    asyncio.run(run_session(dry_run=args.dry_run, ingest_only=args.ingest_only))


if __name__ == "__main__":
    main()
