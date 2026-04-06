import pytest
import pandas as pd
from datetime import datetime
from apex.data.repository import ApexRepository

@pytest.fixture
def repo(tmp_path):
    r = ApexRepository(db_path=str(tmp_path / "test.duckdb"))
    yield r
    r.close()

def test_upsert_ohlcv_inserts_rows(repo):
    df = pd.DataFrame([{
        "ticker": "NVDA", "ts": datetime(2024, 1, 2), "open": 100.0,
        "high": 110.0, "low": 99.0, "close": 105.0, "volume": 1000000
    }])
    written = repo.upsert_ohlcv(df)
    assert written == 1

def test_upsert_ohlcv_skips_duplicates(repo):
    df = pd.DataFrame([{
        "ticker": "NVDA", "ts": datetime(2024, 1, 2), "open": 100.0,
        "high": 110.0, "low": 99.0, "close": 105.0, "volume": 1000000
    }])
    repo.upsert_ohlcv(df)
    written = repo.upsert_ohlcv(df)
    assert written == 0

def test_get_ohlcv_returns_correct_rows(repo):
    df = pd.DataFrame([
        {"ticker": "AAPL", "ts": datetime(2024, 1, 2), "open": 180.0, "high": 185.0, "low": 179.0, "close": 182.0, "volume": 5000000},
        {"ticker": "AAPL", "ts": datetime(2024, 1, 3), "open": 182.0, "high": 186.0, "low": 181.0, "close": 184.0, "volume": 4500000},
    ])
    repo.upsert_ohlcv(df)
    result = repo.get_ohlcv("AAPL", datetime(2024, 1, 1), datetime(2024, 1, 4))
    assert len(result) == 2
    assert list(result["ticker"].unique()) == ["AAPL"]

def test_upsert_signal_log(repo):
    repo.upsert_signal_log({"signal_id": "s1", "ts": datetime(2024, 1, 2), "ticker": "NVDA"})
    log = repo.get_signal_log()
    assert len(log) == 1
    assert log.iloc[0]["signal_id"] == "s1"

def test_get_pdt_count_returns_int(repo):
    count = repo.get_pdt_count(days=5)
    assert isinstance(count, int)
    assert count >= 0
