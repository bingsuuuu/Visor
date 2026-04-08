"""PDT counter — rolling 5-day day-trade display. INF-10 (display only, no enforcement)."""
from __future__ import annotations
import structlog
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from apex.data.repository import ApexRepository

log = structlog.get_logger()
PDT_ROLLING_DAYS = 5


def get_pdt_count(repo: "ApexRepository", days: int = PDT_ROLLING_DAYS) -> int:
    """
    Return rolling day-trade count for display in Mode 1 Advisory.
    Display only — enforcement is Phase 6 (AUTO-02).
    """
    count = repo.get_pdt_count(days=days)
    log.info("pdt_count", days=days, count=count)
    return count
