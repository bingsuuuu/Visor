"""DuckDB warehouse schema for APEX. SQL-92 types only for TimescaleDB portability."""
import duckdb

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS internal_factors (
    ticker    VARCHAR NOT NULL,
    ts        TIMESTAMP NOT NULL,
    open      DOUBLE,
    high      DOUBLE,
    low       DOUBLE,
    close     DOUBLE,
    volume    BIGINT,
    PRIMARY KEY (ticker, ts)
);

CREATE TABLE IF NOT EXISTS external_factors (
    ticker    VARCHAR NOT NULL,
    ts        TIMESTAMP NOT NULL,
    feature   VARCHAR NOT NULL,
    value     DOUBLE,
    PRIMARY KEY (ticker, ts, feature)
);

CREATE TABLE IF NOT EXISTS sentiment_signals (
    ticker    VARCHAR NOT NULL,
    ts        TIMESTAMP NOT NULL,
    source    VARCHAR NOT NULL,
    score     DOUBLE,
    raw_text  VARCHAR,
    PRIMARY KEY (ticker, ts, source)
);

CREATE TABLE IF NOT EXISTS trends_signals (
    ticker    VARCHAR NOT NULL,
    ts        TIMESTAMP NOT NULL,
    delta_7d  DOUBLE,
    PRIMARY KEY (ticker, ts)
);

CREATE TABLE IF NOT EXISTS macro_sentiment (
    ts        TIMESTAMP NOT NULL PRIMARY KEY,
    fg_score  DOUBLE
);

CREATE TABLE IF NOT EXISTS signal_log (
    signal_id           VARCHAR NOT NULL PRIMARY KEY,
    ts                  TIMESTAMP NOT NULL,
    ticker              VARCHAR NOT NULL,
    strategy_type       VARCHAR,
    regime_state        VARCHAR,
    da_penalty          DOUBLE,
    veto_decision       BOOLEAN,
    veto_reason         VARCHAR,
    operator_confirmed  BOOLEAN,
    entry_price         DOUBLE,
    stop_loss           DOUBLE,
    target_price        DOUBLE,
    position_size_usd   DOUBLE,
    pnl_usd             DOUBLE
);
"""


def init_schema(conn: duckdb.DuckDBPyConnection) -> None:
    """Create all 6 warehouse tables. Idempotent — safe to call on every startup."""
    conn.execute(SCHEMA_SQL)
