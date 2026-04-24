"""Settings and configuration loading for APEX."""
from __future__ import annotations
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
import yaml

load_dotenv()


@dataclass(frozen=True)
class Settings:
    alpaca_api_key: str = field(default_factory=lambda: os.environ["ALPACA_API_KEY"])
    alpaca_secret_key: str = field(default_factory=lambda: os.environ["ALPACA_SECRET_KEY"])
    telegram_bot_token: str = field(default_factory=lambda: os.environ["TELEGRAM_BOT_TOKEN"])
    telegram_chat_id: str = field(default_factory=lambda: os.environ["TELEGRAM_CHAT_ID"])
    log_level: str = field(default_factory=lambda: os.environ.get("LOG_LEVEL", "INFO"))
    db_path: str = field(default_factory=lambda: os.environ.get("APEX_DB_PATH", "data/apex.duckdb"))
    paper_trading: bool = field(default_factory=lambda: os.environ.get("PAPER_TRADING", "true").lower() == "true")
    finnhub_api_key: str = field(default_factory=lambda: os.environ.get("FINNHUB_API_KEY", ""))
    reddit_client_id: str = field(default_factory=lambda: os.environ.get("REDDIT_CLIENT_ID", ""))
    reddit_client_secret: str = field(default_factory=lambda: os.environ.get("REDDIT_CLIENT_SECRET", ""))
    grok_api_key: str = field(default_factory=lambda: os.environ.get("GROK_API_KEY", ""))
    mlflow_tracking_uri: str = field(
        default_factory=lambda: os.environ.get(
            "MLFLOW_TRACKING_URI",
            str(Path(__file__).parent.parent.parent / "data" / "mlruns"),
        )
    )


def load_config(path: str = "config.yaml") -> dict[str, Any]:
    """Load watchlist and operational config from config.yaml."""
    with open(path) as f:
        return yaml.safe_load(f)


def get_company_name(config: dict, symbol: str) -> str:
    """Return company name for a ticker symbol, or the symbol itself as fallback."""
    return config.get("watchlist", {}).get("company_names", {}).get(symbol, symbol)


def get_tickers(config: dict, role: str | None = None) -> list[str]:
    """Return tickers filtered by role ('source', 'target', or None for all)."""
    tickers = config.get("watchlist", {}).get("tickers", [])
    if role is None:
        return [t["symbol"] for t in tickers]
    return [t["symbol"] for t in tickers if t.get("role") == role]
