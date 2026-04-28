"""Repository abstraction layer for APEX DuckDB warehouse. INF-02."""
from __future__ import annotations
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import duckdb
import pandas as pd

from apex.data.schema import init_schema


class ApexRepository:
    """Single DuckDB connection for one process lifetime. All data access routes here."""

    def __init__(self, db_path: str = "data/apex.duckdb") -> None:
        import os
        os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else ".", exist_ok=True)
        self._conn = duckdb.connect(db_path)
        init_schema(self._conn)

    # --- OHLCV ---

    def upsert_ohlcv(self, df: pd.DataFrame) -> int:
        """Insert OHLCV rows into internal_factors. Skips duplicates. Returns rows written."""
        before = self._conn.execute("SELECT COUNT(*) FROM internal_factors").fetchone()[0]
        self._conn.execute("""
            INSERT OR IGNORE INTO internal_factors
            SELECT ticker, ts, open, high, low, close, volume FROM df
        """)
        after = self._conn.execute("SELECT COUNT(*) FROM internal_factors").fetchone()[0]
        return after - before

    def get_ohlcv(self, ticker: str, start: datetime, end: datetime) -> pd.DataFrame:
        """Retrieve OHLCV rows for a ticker within [start, end]."""
        return self._conn.execute(
            "SELECT * FROM internal_factors WHERE ticker = ? AND ts BETWEEN ? AND ? ORDER BY ts",
            [ticker, start, end]
        ).df()

    # --- Signal log ---

    def upsert_signal_log(self, record: dict[str, Any]) -> None:
        """Write a signal_log row. signal_id must be present in record."""
        if "signal_id" not in record:
            record["signal_id"] = str(uuid.uuid4())
        cols = ", ".join(record.keys())
        placeholders = ", ".join(["?"] * len(record))
        self._conn.execute(
            f"INSERT OR IGNORE INTO signal_log ({cols}) VALUES ({placeholders})",
            list(record.values())
        )

    def get_signal_log(self, ticker: str | None = None, limit: int = 50) -> pd.DataFrame:
        """Retrieve recent signal_log rows, optionally filtered by ticker."""
        if ticker:
            return self._conn.execute(
                "SELECT * FROM signal_log WHERE ticker = ? ORDER BY ts DESC LIMIT ?",
                [ticker, limit]
            ).df()
        return self._conn.execute(
            "SELECT * FROM signal_log ORDER BY ts DESC LIMIT ?", [limit]
        ).df()

    def get_pdt_count(self, days: int = 5) -> int:
        """Count day trades in the rolling N-day window. INF-10 display only."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        result = self._conn.execute(
            "SELECT COUNT(*) FROM signal_log WHERE ts >= ? AND operator_confirmed = TRUE",
            [cutoff]
        ).fetchone()
        return result[0] if result else 0

    # --- Sentiment ---

    def upsert_sentiment_signal(
        self, ticker: str, ts: datetime, source: str, score: float, raw_text: str = ""
    ) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO sentiment_signals VALUES (?, ?, ?, ?, ?)",
            [ticker, ts, source, score, raw_text]
        )

    # --- Trends ---

    def upsert_trends_signal(self, ticker: str, ts: datetime, delta_7d: float) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO trends_signals VALUES (?, ?, ?)",
            [ticker, ts, delta_7d]
        )

    # --- Macro ---

    def upsert_macro_sentiment(self, ts: datetime, fg_score: float) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO macro_sentiment VALUES (?, ?)",
            [ts, fg_score]
        )

    # --- External factors (ML features) ---

    def get_external_factors(self, ticker: str, start: datetime, end: datetime) -> pd.DataFrame:
        """Retrieve external_factors rows for a ticker in [start, end], long format."""
        return self._conn.execute(
            "SELECT ticker, ts, feature, value FROM external_factors "
            "WHERE ticker = ? AND ts BETWEEN ? AND ? ORDER BY ts",
            [ticker, start, end],
        ).df()

    # --- Signal state mutations (Phase 3 — Telegram callback + expiry) ---

    def update_signal_confirmed(self, signal_id: str, confirmed: bool) -> None:
        """Set operator_confirmed for a signal. Called by Telegram inline-button callback."""
        self._conn.execute(
            "UPDATE signal_log SET operator_confirmed = ? WHERE signal_id = ?",
            [confirmed, signal_id],
        )

    def update_signal_expired(self, signal_id: str) -> None:
        """Mark signal expired (veto_decision=TRUE, veto_reason='expired').

        Only applied when operator_confirmed IS NULL to prevent the expiry/confirm
        race condition (Research Pitfall 5): if the operator already clicked, the
        update is a no-op.
        """
        self._conn.execute(
            "UPDATE signal_log "
            "SET veto_decision = TRUE, veto_reason = 'expired' "
            "WHERE signal_id = ? AND operator_confirmed IS NULL",
            [signal_id],
        )

    def get_signal_confirmed(self, signal_id: str) -> bool | None:
        """Return current operator_confirmed state, or None if not yet decided.

        Used by the expiry task to check confirmation status before calling
        update_signal_expired(), avoiding a TOCTOU window.
        """
        result = self._conn.execute(
            "SELECT operator_confirmed FROM signal_log WHERE signal_id = ?",
            [signal_id],
        ).fetchone()
        return result[0] if result else None

    # --- Lifecycle ---

    def close(self) -> None:
        self._conn.close()
