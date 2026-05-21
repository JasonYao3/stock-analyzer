"""Backtest evaluator.

Walks the `analysis_runs` table and, for every completed run old enough,
fills in the realized-return + target/stop-hit columns by replaying
yfinance daily price history. Idempotent: safely re-runnable.

Eval windows are TRADING days (not calendar) — 30 trading days ≈ 6 weeks,
90 trading days ≈ 4.5 months.

No LLM cost. yfinance only.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.data_sources.yfinance_client import yfinance_client
from app.models.db_models import AnalysisRun

logger = logging.getLogger(__name__)

WINDOWS = (30, 90)  # trading-day evaluation horizons
MIN_AGE_DAYS = 45  # calendar days; gives 30 trading days a buffer
LONG_AGE_DAYS = 130  # calendar days; gives 90 trading days a buffer


def _window_metrics(
    history: pd.DataFrame,
    completed_at: datetime,
    entry: float,
    target: Optional[float],
    stop: Optional[float],
    window_td: int,
) -> Optional[dict]:
    """Return realized_price/return + hit flags for the given trading-day window.

    Returns None if the history does not yet cover the window.
    """
    # Strip timezone from history index to align with naive datetime
    idx = history.index
    if getattr(idx, "tz", None) is not None:
        history = history.copy()
        history.index = (
            idx.tz_convert(None)
            if hasattr(idx, "tz_convert")
            else idx.tz_localize(None)
        )

    after = history[history.index >= pd.Timestamp(completed_at)]
    if len(after) < window_td + 1:
        return None  # not enough trading days have elapsed

    window = after.iloc[: window_td + 1]  # include the entry bar
    realized_price = float(window["Close"].iloc[-1])
    realized_return = (realized_price / entry - 1.0) * 100.0

    target_hit = None
    stop_hit = None
    if target is not None and target > entry:
        target_hit = bool((window["High"] >= target).any())
    if stop is not None and stop < entry:
        stop_hit = bool((window["Low"] <= stop).any())

    return {
        "realized_price": realized_price,
        "realized_return": realized_return,
        "target_hit": target_hit,
        "stop_hit": stop_hit,
    }


async def _candidate_runs(db: AsyncSession) -> list[AnalysisRun]:
    """Find runs that have at least one un-filled eval window and are old
    enough that the 30d window has elapsed."""
    cutoff = datetime.utcnow() - timedelta(days=MIN_AGE_DAYS)
    stmt = (
        select(AnalysisRun)
        .where(AnalysisRun.status == "completed")
        .where(AnalysisRun.completed_at.is_not(None))
        .where(AnalysisRun.completed_at <= cutoff)
        .where(AnalysisRun.price_at_run.is_not(None))
        .where(
            (AnalysisRun.realized_price_30d.is_(None))
            | (AnalysisRun.realized_price_90d.is_(None))
        )
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


def _evaluate_one(run: AnalysisRun, history: pd.DataFrame) -> bool:
    """Fill in any missing eval columns on `run`. Returns True if updated."""
    entry = run.price_at_run
    if entry is None or entry <= 0:
        return False

    updated = False
    now = datetime.utcnow()
    age_days = (now - run.completed_at).days if run.completed_at else 0

    # 30-day window
    if run.realized_price_30d is None and age_days >= MIN_AGE_DAYS:
        m = _window_metrics(
            history, run.completed_at, entry, run.target_price, run.stop_loss, 30
        )
        if m:
            run.realized_price_30d = m["realized_price"]
            run.realized_return_30d = m["realized_return"]
            run.target_hit_30d = m["target_hit"]
            run.stop_hit_30d = m["stop_hit"]
            updated = True

    # 90-day window
    if run.realized_price_90d is None and age_days >= LONG_AGE_DAYS:
        m = _window_metrics(
            history, run.completed_at, entry, run.target_price, run.stop_loss, 90
        )
        if m:
            run.realized_price_90d = m["realized_price"]
            run.realized_return_90d = m["realized_return"]
            run.target_hit_90d = m["target_hit"]
            run.stop_hit_90d = m["stop_hit"]
            updated = True

    # Mark fully evaluated once both windows are filled (or 90d not yet due)
    if run.realized_price_30d is not None and (
        run.realized_price_90d is not None or age_days < LONG_AGE_DAYS
    ):
        if run.evaluated_at is None or updated:
            run.evaluated_at = now
            updated = True

    return updated


async def evaluate_pending_runs(db: Optional[AsyncSession] = None) -> dict:
    """Evaluate all runs that are due. Returns a small summary dict.

    Safe to call from a scheduled job or from a manual endpoint.
    """
    own_session = db is None
    if own_session:
        db = async_session()
    try:
        runs = await _candidate_runs(db)
        if not runs:
            return {"evaluated": 0, "tickers": 0}

        # Group by ticker so we fetch each ticker's history only once
        by_ticker: dict[str, list[AnalysisRun]] = {}
        for r in runs:
            by_ticker.setdefault(r.ticker, []).append(r)

        evaluated_count = 0
        for ticker, ticker_runs in by_ticker.items():
            # Need ~1 year of history to cover both 30d and 90d windows
            # for the oldest pending run
            oldest = min(r.completed_at for r in ticker_runs)
            span_days = (datetime.utcnow() - oldest).days + 10
            period = "1y" if span_days <= 365 else "2y"
            history = yfinance_client.get_price_history(ticker, period=period)
            if history is None or history.empty:
                logger.warning(
                    f"[evaluator] no history for {ticker}; skipping {len(ticker_runs)} runs"
                )
                continue
            for run in ticker_runs:
                try:
                    if _evaluate_one(run, history):
                        evaluated_count += 1
                except Exception as e:
                    logger.error(f"[evaluator] failed for run {run.id} {ticker}: {e}")

        await db.commit()
        logger.info(
            f"[evaluator] updated {evaluated_count} runs across {len(by_ticker)} tickers"
        )
        return {"evaluated": evaluated_count, "tickers": len(by_ticker)}
    finally:
        if own_session:
            await db.close()
