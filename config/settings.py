from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMProvider(str, Enum):
    GEMINI = "gemini"
    CLAUDE = "claude"
    GITHUB_MODELS = "github_models"


class DataProvider(str, Enum):
    YFINANCE = "yfinance"
    KITE = "kite"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ─────────────────────────────────────────────────────
    app_env: Literal["development", "production", "testing"] = "development"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    log_level: str = "INFO"

    # ── LLM ─────────────────────────────────────────────────────────────
    llm_provider: LLMProvider = LLMProvider.GEMINI
    llm_model: str = "gemini/gemini-pro"
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    github_token: str = ""

    # ── Data ─────────────────────────────────────────────────────────────
    data_provider: DataProvider = DataProvider.YFINANCE
    kite_api_key: str = ""
    kite_api_secret: str = ""
    kite_access_token: str = ""

    # ── Telegram ─────────────────────────────────────────────────────────
    telegram_bot_token: str = ""

    # ── TradingView ──────────────────────────────────────────────────────
    tradingview_webhook_secret: str = ""

    # ── Database ─────────────────────────────────────────────────────────
    database_url: str = "sqlite:///./data/db/tradingdesk.db"

    # ── LanceDB (local vector memory — no server needed) ───────────────────────
    lancedb_path: str = "./memory/vectordb"
    # Embedding model for RAG (via LiteLLM — uses your existing LLM API key)
    embedding_model: str = "gemini/text-embedding-004"
    # ── Workflow / Reports / AI Brain ────────────────────────────────────────
    reports_dir: str = "./reports"
    watchlist_path: str = "./data/watchlist.json"
    ai_dir: str = "./ai"
    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @property
    def db_dir(self) -> Path:
        return Path(self.database_url.replace("sqlite:///", "")).parent


settings = Settings()
