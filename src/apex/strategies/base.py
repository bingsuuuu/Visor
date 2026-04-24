"""StrategySignal dataclass — shared type contract for all APEX strategies.

All strategy classes (ORB, B&R, SDM) produce StrategySignal instances.
The signal queue, signal_log table, and Telegram notifications all consume
this type. Fields match signal_log schema columns exactly (INF-02, Phase 3).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
import uuid


@dataclass
class StrategySignal:
    """Represents a trade signal produced by any APEX strategy.

    Fields match the signal_log DuckDB table schema 1-to-1.  Any field
    that is None will be omitted from the upsert record (except the two
    nullable boolean columns which are kept even when None).
    """

    signal_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    ts: datetime = field(default_factory=lambda: datetime.utcnow())
    ticker: str = ""
    strategy_type: str = ""         # "ORB", "B&R", or "SDM"
    regime_state: str = ""
    entry_price: float = 0.0
    stop_loss: float = 0.0
    target_price: float = 0.0
    position_size_usd: float = 0.0
    da_penalty: float = 0.0         # Phase 3 stub: always 0.0; real DA scoring in Phase 5
    veto_decision: Optional[bool] = None
    veto_reason: Optional[str] = None
    operator_confirmed: Optional[bool] = None
    pnl_usd: Optional[float] = None

    def to_signal_log_record(self) -> dict:
        """Convert to a dict compatible with ApexRepository.upsert_signal_log().

        Keeps nullable boolean columns (veto_decision, operator_confirmed) even
        when None — DuckDB stores them as SQL NULL, which is correct for a
        pending signal.  All other None fields are omitted to avoid writing
        NULLs to non-nullable columns.
        """
        ALWAYS_INCLUDE = {"signal_id", "veto_decision", "operator_confirmed"}
        return {
            k: v
            for k, v in self.__dict__.items()
            if v is not None or k in ALWAYS_INCLUDE
        }
