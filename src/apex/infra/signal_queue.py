"""Signal queue for APEX Mode 1 confirmation flow.

Provides:
  - stage_signals(): write qualifying signals to signal_log, sorted by DA score
  - send_signal_cards(): send one Telegram message per signal with inline keyboard
  - _expire_signal(): T+30 min expiry lifecycle with race-condition guard
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

import structlog

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from apex.strategies.base import StrategySignal

if TYPE_CHECKING:
    from apex.data.repository import ApexRepository

log = structlog.get_logger()

_EXPIRY_MINUTES = 30


def stage_signals(
    signals: list[StrategySignal],
    repo: "ApexRepository",
) -> list[StrategySignal]:
    """Sort qualifying signals by DA penalty ascending and write to signal_log.

    Sorting by da_penalty ascending means the signal with the lowest penalty
    (highest DA clearance) is sent first — most reliable signals are staged
    before degraded ones.

    Parameters
    ----------
    signals:
        List of StrategySignal instances to stage (veto_decision must be None).
    repo:
        ApexRepository instance for upsert_signal_log() calls.

    Returns
    -------
    Sorted list (lowest da_penalty first), same length as input.
    """
    sorted_signals = sorted(signals, key=lambda s: s.da_penalty)

    for sig in sorted_signals:
        repo.upsert_signal_log(sig.to_signal_log_record())
        log.info(
            "signal_staged",
            signal_id=sig.signal_id,
            ticker=sig.ticker,
            strategy=sig.strategy_type,
            da_penalty=sig.da_penalty,
        )

    return sorted_signals


async def send_signal_cards(
    signals: list[StrategySignal],
    bot,
    chat_id: str,
    repo: "ApexRepository",
) -> None:
    """Send one Telegram message per signal with Confirm/Reject inline keyboard.

    Each message also launches an asyncio expiry task (_expire_signal) that fires
    after 30 minutes. The expiry task checks for prior operator action before
    writing the expired state (race-condition guard per REG-01 spec).

    Parameters
    ----------
    signals:
        List of staged StrategySignal instances (already sorted by stage_signals).
    bot:
        telegram.Bot instance — used for send_message().
    chat_id:
        Telegram chat ID (string).
    repo:
        ApexRepository for expiry lifecycle callbacks.
    """
    for sig in signals:
        # Build inline keyboard
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "Confirm",
                    callback_data=f"confirm:{sig.signal_id}",
                ),
                InlineKeyboardButton(
                    "Reject",
                    callback_data=f"reject:{sig.signal_id}",
                ),
            ]
        ])

        # Compute expiry display time (signal.ts is UTC; display in ET for readability)
        expiry_utc = sig.ts + timedelta(minutes=_EXPIRY_MINUTES)
        # Format as HH:MM ET (plain UTC time with ET label — full tz conversion Phase 4+)
        expiry_str = expiry_utc.strftime("%H:%M")

        text = (
            f"[SIGNAL] {sig.ticker} | {sig.strategy_type} | {sig.regime_state}\n"
            f"Entry: ${sig.entry_price:.2f} | Stop: ${sig.stop_loss:.2f} | "
            f"Target: ${sig.target_price:.2f}\n"
            f"Size: ${sig.position_size_usd:,.0f} | DA Score: {sig.da_penalty:.2f} | "
            f"Expires: {expiry_str} ET"
        )

        msg = await bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=keyboard,
        )

        # Launch T+30 expiry task
        asyncio.create_task(
            _expire_signal(
                bot=bot,
                chat_id=chat_id,
                message_id=msg.message_id,
                signal_id=sig.signal_id,
                repo=repo,
                delay_seconds=_EXPIRY_MINUTES * 60,
            )
        )

        log.info(
            "signal_card_sent",
            signal_id=sig.signal_id,
            ticker=sig.ticker,
            message_id=msg.message_id,
        )


async def _expire_signal(
    bot,
    chat_id: str,
    message_id: int,
    signal_id: str,
    repo: "ApexRepository",
    delay_seconds: int = 1800,
) -> None:
    """Expire a signal after delay_seconds.

    Skips the expired write if the operator already confirmed or rejected
    (race-condition guard: get_signal_confirmed returns non-None).

    Parameters
    ----------
    bot:
        telegram.Bot instance — used for edit_message_text().
    chat_id:
        Telegram chat ID.
    message_id:
        ID of the message to edit after expiry.
    signal_id:
        signal_id to expire in signal_log.
    repo:
        ApexRepository for get_signal_confirmed() and update_signal_expired().
    delay_seconds:
        Seconds to sleep before expiry check (default 1800 = 30 min).
    """
    await asyncio.sleep(delay_seconds)

    # Race-condition guard: if operator already acted, do not overwrite their decision
    confirmed = repo.get_signal_confirmed(signal_id)
    if confirmed is not None:
        log.debug(
            "expire_skipped_operator_acted",
            signal_id=signal_id,
            confirmed=confirmed,
        )
        return

    # Operator has not acted — write expiry state to signal_log
    repo.update_signal_expired(signal_id)
    log.info("signal_expired", signal_id=signal_id)

    # Edit the Telegram message to show EXPIRED status
    try:
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text="[EXPIRED] Signal expired — no action taken.",
            reply_markup=None,
        )
    except Exception as exc:
        # Message may already be edited by operator (concurrent action) — suppress
        log.debug("expire_edit_suppressed", signal_id=signal_id, error=str(exc))
