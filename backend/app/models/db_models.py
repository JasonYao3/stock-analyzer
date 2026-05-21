from sqlalchemy import Column, Integer, String, Float, DateTime, Text, JSON, Boolean
from sqlalchemy.sql import func
from app.database import Base


class Portfolio(Base):
    __tablename__ = "portfolio"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(10), unique=True, nullable=False, index=True)
    name = Column(String(200))
    quantity = Column(Float, nullable=False)
    avg_cost = Column(Float, nullable=False)
    asset_type = Column(String(10), default="STK")  # STK, OPT, etc.
    currency = Column(String(5), default="USD")
    sector = Column(String(100))
    notes = Column(Text)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(10), nullable=False, index=True)
    status = Column(
        String(20), default="pending"
    )  # pending, running, completed, failed
    current_phase = Column(Integer, default=0)  # 1-5
    overall_score = Column(Float)
    momentum_score = Column(Float)
    value_score = Column(Float)
    quality_score = Column(Float)
    recommendation = Column(String(20))  # strong_buy, buy, hold, sell, strong_sell
    buy_probability = Column(Float)
    sell_probability = Column(Float)
    confidence = Column(Float)
    target_price = Column(Float)
    stop_loss = Column(Float)
    final_report = Column(JSON)  # full FinalReport as JSON
    model_used = Column(String(100))  # LLM model used for this run
    error_message = Column(Text)
    started_at = Column(DateTime)
    completed_at = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())
    # ── Backtest evaluation (populated by nightly evaluator job) ──
    # Snapshot price at recommendation time, for return computation
    price_at_run = Column(Float)
    # Realized close +N trading days after generated_at (None until evaluated)
    realized_price_30d = Column(Float)
    realized_price_90d = Column(Float)
    realized_return_30d = Column(Float)  # pct
    realized_return_90d = Column(Float)
    # True/False: did target/stop hit within the window?
    target_hit_30d = Column(Boolean)
    stop_hit_30d = Column(Boolean)
    target_hit_90d = Column(Boolean)
    stop_hit_90d = Column(Boolean)
    evaluated_at = Column(DateTime)


class AgentOutput(Base):
    __tablename__ = "agent_outputs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(Integer, nullable=False, index=True)
    agent_name = Column(String(50), nullable=False)
    phase = Column(Integer, nullable=False)
    output_data = Column(JSON, nullable=False)
    execution_time_ms = Column(Integer)
    model_used = Column(String(100))
    created_at = Column(DateTime, server_default=func.now())


class MarketDataCache(Base):
    __tablename__ = "market_data_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    cache_key = Column(String(200), unique=True, nullable=False, index=True)
    data = Column(JSON, nullable=False)
    ttl_seconds = Column(Integer, default=900)  # 15 min default
    created_at = Column(DateTime, server_default=func.now())


class AppSettings(Base):
    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(100), unique=True, nullable=False, index=True)
    value = Column(Text)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
