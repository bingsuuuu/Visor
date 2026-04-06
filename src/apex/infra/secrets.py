"""Secrets abstraction layer for APEX. INF-09.

All secret access goes through this module. To migrate to AWS Secrets Manager,
change only this file — no other code changes needed.
"""
from apex.config import Settings, load_config, get_tickers

# Instantiate lazily to allow dry-run mode without real credentials
_settings: Settings | None = None


def get_settings() -> Settings:
    """Return the singleton Settings instance. Raises on missing env vars."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


# For convenience — callers may import `settings` directly if they know credentials exist
try:
    settings = get_settings()
except KeyError:
    # Dry-run or CI environment — settings not yet available
    settings = None  # type: ignore[assignment]

__all__ = ["Settings", "get_settings", "settings", "load_config", "get_tickers"]
