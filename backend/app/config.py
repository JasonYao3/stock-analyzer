from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # App
    app_name: str = "Stock Analyzer"
    debug: bool = False

    # Database
    database_url: str = "sqlite+aiosqlite:///./stock_analyzer.db"

    # LLM
    llm_provider: str = "ollama"  # ollama, openai, anthropic, gemini, openrouter
    llm_model: str = "ollama/llama3.1:70b"
    gemini_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    llm_api_key: Optional[str] = None
    llm_base_url: str = "http://localhost:11434"
    llm_temperature: float = 0.3
    llm_max_tokens: int = 4096
    llm_timeout: int = 300  # seconds, generous for local models + concurrent requests
    # Concurrent LLM calls per provider. Ollama is single-stream so always 1.
    # Hosted providers (openrouter/openai/anthropic/gemini) default to 8; bump
    # higher if your account has more quota.
    llm_max_concurrent: int = 8
    # Self-consistency sampling on the Summary call (Phase 5) — runs the final
    # scoring LLM call N times with temperature variance, then medians the
    # numeric scores and majority-votes the recommendation. Set to 1 to disable
    # (default — 1× cost). 3 is the sweet spot for accuracy vs cost; 5 has
    # diminishing returns. Only the Summary call is resampled.
    summary_samples: int = 1
    # Self-consistency sampling on the Research call (Phase 3) — the source of
    # final buy/sell probabilities. Same trade-off as summary_samples: 3 is the
    # sweet spot, 1 disables. Stabilizes probabilities & recommendation against
    # LLM run-to-run variance, at N× the Research call cost.
    research_samples: int = 1

    # Data Sources
    alpha_vantage_key: Optional[str] = None
    fred_api_key: Optional[str] = None
    reddit_client_id: Optional[str] = None
    reddit_client_secret: Optional[str] = None
    reddit_user_agent: str = "stock-analyzer/1.0"

    # IBKR
    ibkr_host: str = "127.0.0.1"
    ibkr_port: int = 7497  # 7497=TWS paper, 7496=TWS live, 4002=GW paper, 4001=GW live
    ibkr_client_id: int = 1
    ibkr_mode: str = "csv"  # csv or live

    # Scheduler
    scheduler_enabled: bool = True
    scheduler_interval_hours: int = 4
    scheduler_market_hours_only: bool = True
    scheduler_market_open: str = "09:30"  # ET
    scheduler_market_close: str = "16:00"  # ET

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list[str] = ["http://localhost:3000"]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
