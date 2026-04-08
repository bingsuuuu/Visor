"""Historical data ingest for APEX. INF-04."""
from __future__ import annotations
import structlog
from datetime import date, datetime
from typing import TYPE_CHECKING

import pandas as pd
import yfinance as yf
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame

if TYPE_CHECKING:
    from apex.data.repository import ApexRepository

log = structlog.get_logger()

ALPACA_START_DATE = date(2020, 1, 1)  # Alpaca free tier reliable from 2020
YFINANCE_START_DATE = date(2010, 1, 1)  # Pre-2020 gap filled by yfinance
YFINANCE_END_DATE = date(2020, 1, 1)   # yfinance fills up to Alpaca's coverage


def bulk_load_alpaca(
    repo: "ApexRepository",
    tickers: list[str],
    start_date: date = ALPACA_START_DATE,
    end_date: date | None = None,
    api_key: str = "",
    secret_key: str = "",
) -> int:
    """Bulk-fetch daily OHLCV from Alpaca for all tickers. Idempotent."""
    client = StockHistoricalDataClient(api_key, secret_key)
    request = StockBarsRequest(
        symbol_or_symbols=tickers,
        timeframe=TimeFrame.Day,
        start=datetime.combine(start_date, datetime.min.time()),
        end=datetime.combine(end_date, datetime.min.time()) if end_date else None,
    )
    bars = client.get_stock_bars(request)
    df = bars.df.reset_index()
    if df.empty:
        log.warning("alpaca_bulk_load_empty", tickers=tickers)
        return 0

    # Normalise columns to internal_factors schema
    df = df.rename(columns={"symbol": "ticker", "timestamp": "ts"})
    df["ts"] = pd.to_datetime(df["ts"]).dt.tz_localize(None)
    df = df[["ticker", "ts", "open", "high", "low", "close", "volume"]]

    rows_written = repo.upsert_ohlcv(df)
    log.info("alpaca_bulk_load_complete", tickers=tickers, rows=rows_written)
    return rows_written


def yfinance_backfill(
    repo: "ApexRepository",
    tickers: list[str],
    start_date: date = YFINANCE_START_DATE,
    end_date: date = YFINANCE_END_DATE,
) -> int:
    """One-time backfill of pre-2020 data via yfinance. Batched single call. Idempotent."""
    # Single batched download — NOT a per-ticker loop (avoids rate limiting)
    raw = yf.download(
        tickers=tickers,
        start=start_date.isoformat(),
        end=end_date.isoformat(),
        group_by="ticker",
        auto_adjust=True,
        threads=True,
        progress=False,
    )

    if raw.empty:
        log.warning("yfinance_backfill_empty", tickers=tickers)
        return 0

    rows: list[dict] = []
    for ticker in tickers:
        try:
            if len(tickers) == 1:
                ticker_df = raw
            else:
                ticker_df = raw[ticker]
            ticker_df = ticker_df.dropna(subset=["Close"])
            for ts, row in ticker_df.iterrows():
                rows.append({
                    "ticker": ticker,
                    "ts": pd.Timestamp(ts).tz_localize(None).to_pydatetime(),
                    "open": float(row["Open"]),
                    "high": float(row["High"]),
                    "low": float(row["Low"]),
                    "close": float(row["Close"]),
                    "volume": int(row.get("Volume", 0)),
                })
        except (KeyError, AttributeError) as e:
            log.warning("yfinance_ticker_parse_failed", ticker=ticker, error=str(e))

    if not rows:
        return 0

    df = pd.DataFrame(rows)
    rows_written = repo.upsert_ohlcv(df)
    log.info("yfinance_backfill_complete", tickers=tickers, rows=rows_written)
    return rows_written


def ingest_all_historical(
    repo: "ApexRepository",
    tickers: list[str],
    alpaca_api_key: str,
    alpaca_secret_key: str,
) -> dict[str, int]:
    """Run full historical ingest: Alpaca 2020-present + yfinance 2010-2020."""
    alpaca_rows = bulk_load_alpaca(
        repo, tickers,
        api_key=alpaca_api_key,
        secret_key=alpaca_secret_key,
    )
    yf_rows = yfinance_backfill(repo, tickers)
    return {"alpaca_rows": alpaca_rows, "yfinance_rows": yf_rows}
