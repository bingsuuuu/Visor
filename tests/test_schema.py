import duckdb
import pytest
from apex.data.schema import SCHEMA_SQL, init_schema

def test_init_schema_creates_all_tables():
    conn = duckdb.connect(":memory:")
    init_schema(conn)
    tables = {row[0] for row in conn.execute("SHOW TABLES").fetchall()}
    expected = {"internal_factors", "external_factors", "sentiment_signals",
                "trends_signals", "macro_sentiment", "signal_log"}
    assert tables == expected

def test_init_schema_is_idempotent():
    conn = duckdb.connect(":memory:")
    init_schema(conn)
    init_schema(conn)  # must not raise

def test_internal_factors_primary_key_prevents_duplicates():
    conn = duckdb.connect(":memory:")
    init_schema(conn)
    conn.execute("INSERT INTO internal_factors VALUES ('NVDA', '2024-01-02 00:00:00', 100.0, 110.0, 99.0, 105.0, 1000000)")
    conn.execute("INSERT OR IGNORE INTO internal_factors VALUES ('NVDA', '2024-01-02 00:00:00', 100.0, 110.0, 99.0, 105.0, 1000000)")
    count = conn.execute("SELECT COUNT(*) FROM internal_factors").fetchone()[0]
    assert count == 1, f"Expected 1 row after duplicate insert, got {count}"

def test_sql92_types_only():
    """Verify no DuckDB-specific type keywords appear in schema SQL."""
    disallowed = ["HUGEINT", "LIST", " MAP", "STRUCT", "ARRAY", "UNION"]
    for dtype in disallowed:
        assert dtype not in SCHEMA_SQL, f"Non-SQL-92 type '{dtype}' found in schema"
