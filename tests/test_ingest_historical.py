"""Tests for historical ingest. Uses mocks to avoid live API calls."""
import pytest
import pandas as pd
from datetime import date, datetime
from unittest.mock import patch, MagicMock
from apex.data.ingest_historical import (
    yfinance_backfill, bulk_load_alpaca, YFINANCE_START_DATE, YFINANCE_END_DATE
)
from apex.data.repository import ApexRepository


@pytest.fixture
def repo(tmp_path):
    r = ApexRepository(db_path=str(tmp_path / "test.duckdb"))
    yield r
    r.close()


def _make_yfinance_df(tickers, n_rows=5):
    """Build a fake multi-ticker yfinance response DataFrame.

    yfinance group_by='ticker' returns (ticker, metric) MultiIndex ordering —
    top level is ticker, second level is metric column name.
    """
    dates = pd.date_range("2015-01-02", periods=n_rows, freq="B")
    # group_by='ticker' → (ticker, metric) ordering
    data = {}
    for t in tickers:
        for col in ["Open", "High", "Low", "Close"]:
            data[(t, col)] = [100.0 + i for i in range(n_rows)]
        data[(t, "Volume")] = [1000000 + i for i in range(n_rows)]
    return pd.DataFrame(data, index=dates)


def test_yfinance_backfill_is_idempotent(repo):
    tickers = ["AAPL", "MSFT"]
    mock_df = _make_yfinance_df(tickers)
    with patch("yfinance.download", return_value=mock_df):
        rows1 = yfinance_backfill(repo, tickers)
        rows2 = yfinance_backfill(repo, tickers)
    assert rows1 == 10  # 5 rows × 2 tickers
    assert rows2 == 0   # all duplicates, INSERT OR IGNORE skips them


def test_yfinance_backfill_uses_single_batch_call(repo):
    tickers = ["AAPL", "MSFT", "GOOG"]
    mock_df = _make_yfinance_df(tickers)
    with patch("yfinance.download", return_value=mock_df) as mock_dl:
        yfinance_backfill(repo, tickers)
    # Must be called exactly once (batch), not once per ticker
    assert mock_dl.call_count == 1
    call_kwargs = mock_dl.call_args.kwargs
    assert set(call_kwargs.get("tickers", [])) == set(tickers)


def test_yfinance_backfill_handles_empty_response(repo):
    with patch("yfinance.download", return_value=pd.DataFrame()):
        rows = yfinance_backfill(repo, ["AAPL"])
    assert rows == 0


def test_bulk_load_alpaca_normalises_columns(repo):
    """Alpaca response DataFrame must be normalised to internal_factors schema."""
    mock_bars = MagicMock()
    raw_df = pd.DataFrame([{
        "symbol": "NVDA", "timestamp": pd.Timestamp("2023-01-03"),
        "open": 140.0, "high": 145.0, "low": 139.0, "close": 143.0, "volume": 2000000
    }]).set_index(["symbol", "timestamp"])
    mock_bars.df = raw_df
    mock_client = MagicMock()
    mock_client.get_stock_bars.return_value = mock_bars

    with patch("apex.data.ingest_historical.StockHistoricalDataClient", return_value=mock_client):
        rows = bulk_load_alpaca(repo, ["NVDA"], api_key="k", secret_key="s")
    assert rows == 1
    result = repo.get_ohlcv("NVDA", datetime(2023, 1, 1), datetime(2023, 1, 31))
    assert len(result) == 1
    assert result.iloc[0]["ticker"] == "NVDA"
