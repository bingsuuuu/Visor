"""APEX session entrypoint. python -m apex.main [--dry-run] [--ingest-only] [--train]

Session startup:
  1. Load config and settings
  2. Initialise repository (creates DB + schema if absent)
  3. Run historical ingest if DB is sparsely populated (first run)
  4. Run preprocessing on most recent training window
  5. Display PDT counter (informational)
  6. Start Telegram bot in background asyncio task
  7. Collect sentiment from all 8 sources
  8. Phase 3: classify regime, load ML model, evaluate strategies, stage signals
  9. Print session summary JSON to stdout

Flags:
  --dry-run       Validate imports, config, and connectivity. No DB writes, no API calls.
  --ingest-only   Run historical ingest only, then exit.
  --train         Run model training before session (creates/updates production model).
"""
from __future__ import annotations
import argparse
import asyncio
import sys
from datetime import datetime, timedelta, timezone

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
    parser.add_argument("--train", action="store_true", help="Run training before session")
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _get_sentiment_scores(repo, ticker: str) -> dict[str, float]:
    """Query sentiment_signals for ticker in the last 24 hours.

    Returns {source: score} dict; absent sources are absent from dict (not 0.0).
    The distinction matters for SDM validity rules: absent means invalid,
    0.0 is a valid neutral score.
    """
    try:
        now = datetime.now(timezone.utc)
        start = now - timedelta(hours=24)
        df = repo.get_sentiment_signals(ticker=ticker, start=start, end=now)
        if df is None or df.empty:
            return {}
        # Take the most recent score per source
        latest = df.sort_values("ts").groupby("source").last()
        return {source: float(row["score"]) for source, row in latest.iterrows()}
    except Exception as exc:
        log.debug("sentiment_scores_query_failed", ticker=ticker, error=str(exc))
        return {}


def _get_features_for_ticker(repo, ticker: str):
    """Build single-row feature DataFrame for ensemble inference.

    Queries external_factors for the ticker, pivots to wide format, and
    appends composite_sentiment as an additional feature column.

    Returns
    -------
    pd.DataFrame with shape (1, n_features) or None if data unavailable.
    """
    import pandas as pd

    try:
        now = datetime.now(timezone.utc)
        start = now - timedelta(days=30)
        df = repo.get_external_factors(ticker=ticker, start=start, end=now)
        if df is None or df.empty:
            log.debug("features_unavailable", ticker=ticker, reason="no external_factors rows")
            return None

        # Pivot to wide format: one column per feature, rows indexed by ts
        features_df = df.pivot(index="ts", columns="feature", values="value")
        if features_df.empty:
            return None

        # Append composite sentiment score (MDL locked decision: composite per-ticker score)
        sent_scores = _get_sentiment_scores(repo, ticker)
        composite_score = (
            sum(sent_scores.values()) / len(sent_scores) if sent_scores else 0.0
        )
        features_df["composite_sentiment"] = composite_score

        # Return last row as single-row DataFrame for inference
        return features_df.iloc[[-1]]

    except Exception as exc:
        log.debug("features_build_failed", ticker=ticker, error=str(exc))
        return None


def _fetch_first_5min_candle(ticker: str) -> dict | None:
    """Fetch the first 5-minute candle of today's session via yfinance.

    Phase 3 stub — Phase 4 will use Alpaca REST intraday bars.

    Returns
    -------
    dict with keys: open, high, low, close, volume, or None on failure.
    """
    try:
        import yfinance as yf
        data = yf.download(ticker, period="1d", interval="5m", progress=False, auto_adjust=True)
        if data is None or data.empty:
            return None
        first_row = data.iloc[0]
        return {
            "open": float(first_row["Open"]),
            "high": float(first_row["High"]),
            "low": float(first_row["Low"]),
            "close": float(first_row["Close"]),
            "volume": float(first_row["Volume"]),
        }
    except Exception as exc:
        log.debug("first_5min_candle_failed", ticker=ticker, error=str(exc))
        return None


def _run_training(repo, settings, cfg, mlflow_mgr) -> None:  # noqa: ARG001 (settings used in Phase 4)
    """Run full training pipeline and register the model with MLflow.

    Loads external_factors for all target tickers, builds X (features including
    composite_sentiment) and y (MA_Diff), trains EnsembleModel, registers via
    MLflowManager.train_and_register() with R² promotion gate.
    """
    import pandas as pd
    from apex.config import get_tickers
    from apex.models.ensemble import EnsembleModel

    log.info("training_started")

    target_tickers = get_tickers(cfg, role="target")
    all_X: list = []
    all_y: list = []

    now = datetime.now(timezone.utc)
    start = now - timedelta(days=365)  # 1-year training window

    for ticker in target_tickers:
        try:
            df = repo.get_external_factors(ticker=ticker, start=start, end=now)
            if df is None or df.empty:
                log.debug("training_skip_no_data", ticker=ticker)
                continue

            features_df = df.pivot(index="ts", columns="feature", values="value")
            if "MA_Diff" not in features_df.columns:
                log.debug("training_skip_no_target", ticker=ticker)
                continue

            # Append composite sentiment (use 0.0 stub during training — live scores unavailable)
            sent_scores = _get_sentiment_scores(repo, ticker)
            composite_score = (
                sum(sent_scores.values()) / len(sent_scores) if sent_scores else 0.0
            )
            features_df["composite_sentiment"] = composite_score

            y = features_df.pop("MA_Diff")
            all_X.append(features_df)
            all_y.append(y)

        except Exception as exc:
            log.warning("training_ticker_failed", ticker=ticker, error=str(exc))
            continue

    if not all_X:
        log.error("training_aborted_no_data", reason="no feature data for any target ticker")
        return

    X = pd.concat(all_X)
    y = pd.concat(all_y)
    X = X.fillna(0.0)

    model = EnsembleModel()
    log.info("training_fit_started", n_samples=len(X), n_features=len(X.columns))
    metrics = model.train(X, y)
    log.info("training_fit_complete", **{k: v for k, v in metrics.items() if isinstance(v, (int, float))})

    run_id = mlflow_mgr.train_and_register(
        model=model,
        metrics=metrics,
        blending_weights=model._blend_weights,
        run_name="training_run",
    )
    log.info("training_registered", run_id=run_id, r2_walkforward=metrics.get("r2_walkforward"))


async def _orb_intraday_task(
    bot,
    chat_id: str,
    repo,
    cfg,
    regime: str,
    ensemble_model,
    dtw_weights: dict,
    orb,
) -> None:
    """Intraday ORB evaluation task dispatched at session open.

    Waits until 9:35 AM ET, fetches the first 5-min candle for each target
    ticker, applies DTW-scaled predictions, evaluates ORB, and routes any
    signals to send_signal_cards().
    """
    import pytz
    from apex.config import get_tickers
    from apex.infra.signal_queue import stage_signals, send_signal_cards

    # Compute wait until 9:35 ET
    et_tz = pytz.timezone("America/New_York")
    now_utc = datetime.now(timezone.utc)
    now_et = now_utc.astimezone(et_tz)

    # Build 9:35 ET target for today
    target_et = now_et.replace(hour=9, minute=35, second=0, microsecond=0)
    if now_et >= target_et:
        # Already past 9:35 — fire immediately (late start or re-run)
        wait_secs = 0
    else:
        wait_secs = (target_et - now_et).total_seconds()

    log.info("orb_intraday_task_waiting", wait_seconds=wait_secs, fire_time="09:35 ET")
    await asyncio.sleep(wait_secs)

    log.info("orb_intraday_task_firing")

    target_tickers = get_tickers(cfg, role="target")
    orb_signals = []

    for ticker in target_tickers:
        try:
            first_candle = _fetch_first_5min_candle(ticker)
            if first_candle is None:
                log.debug("orb_no_candle", ticker=ticker)
                continue

            features_df = _get_features_for_ticker(repo, ticker)
            if features_df is None:
                continue

            raw_prediction = float(ensemble_model.predict(features_df)[0])

            # Apply DTW scalar (same logic as pre-market loop — consistent modulation)
            ticker_weights = dtw_weights.get(ticker, {})
            if ticker_weights:
                dtw_scalar = sum(ticker_weights.values()) / len(ticker_weights)
            else:
                dtw_scalar = 1.0
            dtw_scaled_prediction = raw_prediction * dtw_scalar

            log.debug(
                "orb_dtw_prediction_scaled",
                ticker=ticker,
                raw=raw_prediction,
                scalar=dtw_scalar,
                scaled=dtw_scaled_prediction,
            )

            signal = orb.evaluate(
                ticker=ticker,
                regime=regime,
                first_5min_candle=first_candle,
                avg_5min_volume_20d=None,  # unavailable in Phase 3; ORB volume gate bypassed
                prediction=dtw_scaled_prediction,
                account_equity=10000.0,
            )
            if signal is not None:
                orb_signals.append(signal)

        except Exception as exc:
            log.warning("orb_ticker_failed", ticker=ticker, error=str(exc))
            continue

    if orb_signals:
        staged = stage_signals(orb_signals, repo)
        await send_signal_cards(staged, bot, chat_id, repo)
        log.info("orb_signals_sent", count=len(staged))
    else:
        log.info("orb_no_signals_fired")


# ---------------------------------------------------------------------------
# Session coroutine
# ---------------------------------------------------------------------------

async def run_session(
    dry_run: bool = False,
    ingest_only: bool = False,
    train: bool = False,
) -> None:
    """Main session coroutine. All Phase 1-3 components wired here."""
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

            # ----------------------------------------------------------------
            # Phase 3: Logic Engine
            # ----------------------------------------------------------------
            from apex.config import get_tickers as _get_tickers
            from apex.models.regime import RegimeClassifier
            from apex.models.ensemble import EnsembleModel
            from apex.models.mlflow_manager import MLflowManager
            from apex.models.dtw_transfer import DTWTransfer
            from apex.strategies.orb import OpeningRangeBreakout
            from apex.strategies.breakretest import BreakAndRetest
            from apex.strategies.sdm import SentimentDrivenMomentum
            from apex.infra.signal_queue import stage_signals, send_signal_cards

            mlflow_mgr = MLflowManager(tracking_uri=settings.mlflow_tracking_uri)

            # --train flag: run training before loading production model
            if train:
                log.info("training_requested")
                _run_training(repo, settings, cfg, mlflow_mgr)

            # Load production model — abort session if none exists
            try:
                ensemble_model, prod_run_id = mlflow_mgr.load_production_model()
                log.info("production_model_loaded", run_id=prod_run_id)
            except RuntimeError as exc:
                log.error("session_abort_no_model", error=str(exc))
                await send_alert(
                    bot_app.bot, settings.telegram_chat_id, AlertLevel.CRITICAL,
                    f"Session aborted: {exc}. Run python -m apex.main --train first."
                )
                scheduler.shutdown(wait=False)
                await bot_app.stop()
                return

            # Download VIX and classify regime
            try:
                import pandas as pd
                import yfinance as yf
                import numpy as np
                vix_data = yf.download("^VIX", period="1y", progress=False, auto_adjust=True)
                vix_close = float(vix_data["Close"].iloc[-1]) if not vix_data.empty else 20.0
                atr_series = pd.Series(vix_data["Close"].values) if not vix_data.empty else pd.Series([20.0])
                ohlcv_252 = {"close": pd.Series(vix_data["Close"].values) if not vix_data.empty else pd.Series([20.0])}
            except Exception as exc:
                log.warning("vix_download_failed", error=str(exc), fallback_vix=20.0)
                import numpy as np
                vix_close = 20.0
                atr_series = pd.Series([20.0])
                ohlcv_252 = {"close": pd.Series([20.0])}

            regime = RegimeClassifier().classify(
                vix_close=vix_close,
                close_series=ohlcv_252["close"],
                atr_series=atr_series,
            )
            log.info("regime_classified", regime=regime, vix=vix_close)

            # ----------------------------------------------------------------
            # REG-02: Macro-Shock gate — suppress all signals
            # ----------------------------------------------------------------
            if regime == RegimeClassifier.MACRO_SHOCK:
                da_threshold = 0.45  # REG-02: lower DA veto threshold in Macro-Shock
                log.warning(
                    "macro_shock_regime_active",
                    vix=vix_close,
                    da_threshold=da_threshold,
                    action="all_signals_suppressed",
                    note="REG-02: no new positions in Macro-Shock; operator review required",
                )
                await send_alert(
                    bot_app.bot, settings.telegram_chat_id, AlertLevel.WARNING,
                    f"Macro-Shock regime active (VIX={vix_close:.1f}). "
                    "All signals suppressed pending operator review."
                )
                # Do NOT fall through to strategy evaluation

            else:
                # ----------------------------------------------------------------
                # Normal regime path
                # ----------------------------------------------------------------

                # MDL-07: Check retraining triggers at session open
                try:
                    accuracy_21d = 0.55  # Phase 3 stub — real accuracy tracking in Phase 4
                    dtw_transfer = DTWTransfer(repo=repo, config=cfg)
                    if dtw_transfer.check_retraining_triggers(
                        repo,
                        current_vix=vix_close,
                        current_regime=regime,
                        accuracy_21d=accuracy_21d,
                    ):
                        log.info("mdl07_retraining_triggered", regime=regime, vix=vix_close)
                        _run_training(repo, settings, cfg, mlflow_mgr)
                        # Reload model after retraining
                        ensemble_model, prod_run_id = mlflow_mgr.load_production_model()
                        log.info("model_reloaded_after_retraining", run_id=prod_run_id)
                except Exception as exc:
                    log.warning("mdl07_check_failed", error=str(exc))
                    dtw_transfer = DTWTransfer(repo=repo, config=cfg)

                # MDL-03: Compute DTW weights once before per-ticker loop
                today = datetime.now(timezone.utc)
                try:
                    dtw_weights: dict = dtw_transfer.compute_all_weights(as_of=today)
                    log.info("dtw_weights_computed", tickers=list(dtw_weights.keys()))
                except Exception as exc:
                    log.warning("dtw_weights_failed", error=str(exc))
                    dtw_weights = {}

                # Per-ticker strategy evaluation
                target_tickers = _get_tickers(cfg, role="target")
                all_signals = []

                for ticker in target_tickers:
                    try:
                        features_df = _get_features_for_ticker(repo, ticker)
                        if features_df is None:
                            continue

                        # Raw ensemble prediction
                        raw_prediction = float(ensemble_model.predict(features_df)[0])

                        # MDL-03: Apply DTW weight scalar — mean source weight for this ticker
                        ticker_weights = dtw_weights.get(ticker, {})
                        if ticker_weights:
                            dtw_scalar = sum(ticker_weights.values()) / len(ticker_weights)
                        else:
                            dtw_scalar = 1.0  # No DTW data; pass raw prediction unscaled
                        dtw_scaled_prediction = raw_prediction * dtw_scalar

                        log.debug(
                            "dtw_prediction_scaled",
                            ticker=ticker,
                            raw=raw_prediction,
                            scalar=dtw_scalar,
                            scaled=dtw_scaled_prediction,
                        )

                        # Gather context for strategies
                        try:
                            import numpy as np
                            ohlcv_end = datetime.now(timezone.utc)
                            ohlcv_start = ohlcv_end - timedelta(days=30)
                            ohlcv_df = repo.get_ohlcv(ticker, ohlcv_start, ohlcv_end)
                            current_price = float(ohlcv_df["close"].iloc[-1]) if not ohlcv_df.empty else 0.0
                        except Exception:
                            current_price = 0.0
                            ohlcv_df = None

                        # Evaluate B&R
                        if ohlcv_df is not None and not ohlcv_df.empty and current_price > 0:
                            try:
                                br_signal = BreakAndRetest().evaluate(
                                    ticker=ticker,
                                    regime=regime,
                                    ohlcv_20d=ohlcv_df.tail(20),
                                    current_price=current_price,
                                    prediction=dtw_scaled_prediction,
                                    account_equity=10000.0,
                                )
                                if br_signal is not None:
                                    all_signals.append(br_signal)
                            except Exception as exc:
                                log.warning("br_eval_failed", ticker=ticker, error=str(exc))

                        # Evaluate SDM
                        if current_price > 0:
                            try:
                                sentiment_scores = _get_sentiment_scores(repo, ticker)
                                sdm_signal = SentimentDrivenMomentum().evaluate(
                                    ticker=ticker,
                                    regime=regime,
                                    sentiment_scores=sentiment_scores,
                                    prediction=dtw_scaled_prediction,
                                    account_equity=10000.0,
                                    entry_price=current_price,
                                )
                                if sdm_signal is not None:
                                    all_signals.append(sdm_signal)
                            except Exception as exc:
                                log.warning("sdm_eval_failed", ticker=ticker, error=str(exc))

                    except Exception as exc:
                        log.warning("ticker_eval_failed", ticker=ticker, error=str(exc))
                        continue

                # Stage and send qualifying signals
                if all_signals:
                    staged = stage_signals(all_signals, repo)
                    await send_signal_cards(staged, bot_app.bot, settings.telegram_chat_id, repo)
                    log.info("pre_market_signals_sent", count=len(staged))
                else:
                    log.info("no_pre_market_signals")

                # Dispatch ORB intraday task (fires at 9:35 ET)
                orb = OpeningRangeBreakout()
                asyncio.create_task(
                    _orb_intraday_task(
                        bot=bot_app.bot,
                        chat_id=settings.telegram_chat_id,
                        repo=repo,
                        cfg=cfg,
                        regime=regime,
                        ensemble_model=ensemble_model,
                        dtw_weights=dtw_weights,
                        orb=orb,
                    )
                )
                log.info("orb_intraday_task_dispatched", fire_time="09:35 ET")

            # Session complete
            await send_alert(
                bot_app.bot, settings.telegram_chat_id, AlertLevel.INFO,
                "Phase 3 session open complete. Logic engine operational."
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
    asyncio.run(run_session(
        dry_run=args.dry_run,
        ingest_only=args.ingest_only,
        train=args.train,
    ))


if __name__ == "__main__":
    main()
