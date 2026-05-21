"""Calibration utilities — turn historical track record into a self-correcting prior.

Two things live here:

1. `get_calibration_prior(...)` — a tiny natural-language sentence that gets
   injected into the synthesizer prompt so the LLM can self-correct based on
   how its past calls of the same shape actually performed. Cached per-process
   for 1 hour because the underlying realized-return data evolves slowly.

2. `compute_flag_attribution()` — per-quality-flag realized-return deltas,
   so the user can see empirically which sanity-check flags add or subtract
   alpha. Drives the `/api/calibration/flags` endpoint.

Both are pure DB queries on `analysis_runs`. Zero LLM cost.
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.models.db_models import AnalysisRun

logger = logging.getLogger(__name__)

_MIN_SAMPLES = 5  # don't surface a prior with weaker support than this
_CACHE_TTL = 3600  # 1 hour
_cache: dict[tuple, tuple[float, Optional[str]]] = {}


def _bucket(prob: Optional[float]) -> str:
    if prob is None:
        return "unknown"
    if prob >= 80:
        return "80-100"
    if prob >= 70:
        return "70-80"
    if prob >= 60:
        return "60-70"
    if prob >= 50:
        return "50-60"
    return "<50"


def _summarize(rows: list[AnalysisRun]) -> Optional[dict]:
    """Compute win rate + mean realized return for a row set. Returns None if empty."""
    rets_30 = [r.realized_return_30d for r in rows if r.realized_return_30d is not None]
    rets_90 = [r.realized_return_90d for r in rows if r.realized_return_90d is not None]
    if not rets_30 and not rets_90:
        return None
    out: dict = {"n_30d": len(rets_30), "n_90d": len(rets_90)}
    if rets_30:
        wins = sum(1 for x in rets_30 if x > 0)
        out["win_rate_30d"] = wins / len(rets_30) * 100
        out["mean_return_30d"] = sum(rets_30) / len(rets_30)
    if rets_90:
        wins = sum(1 for x in rets_90 if x > 0)
        out["win_rate_90d"] = wins / len(rets_90) * 100
        out["mean_return_90d"] = sum(rets_90) / len(rets_90)
    return out


async def _fetch_history(db: AsyncSession) -> list[AnalysisRun]:
    """Pull all completed runs with at least the 30d window filled in."""
    stmt = (
        select(AnalysisRun)
        .where(AnalysisRun.status == "completed")
        .where(AnalysisRun.realized_price_30d.is_not(None))
    )
    res = await db.execute(stmt)
    return list(res.scalars().all())


async def get_calibration_prior(
    recommendation: Optional[str],
    buy_probability: Optional[float],
    db: Optional[AsyncSession] = None,
) -> Optional[str]:
    """Return a one-sentence prior describing how past calls of the same
    recommendation tier + probability bucket actually performed.

    Returns None when there is not yet enough data (bootstrap phase).
    """
    if not recommendation:
        return None
    bucket = _bucket(buy_probability)
    cache_key = (recommendation, bucket)
    now = time.time()
    if cache_key in _cache:
        ts, val = _cache[cache_key]
        if now - ts < _CACHE_TTL:
            return val

    own_session = db is None
    if own_session:
        db = async_session()
    try:
        rows = await _fetch_history(db)
    finally:
        if own_session:
            await db.close()

    # Match by recommendation + probability bucket
    matched = [
        r
        for r in rows
        if r.recommendation == recommendation and _bucket(r.buy_probability) == bucket
    ]
    summary = _summarize(matched)
    if not summary or summary.get("n_30d", 0) < _MIN_SAMPLES:
        # Fall back to recommendation-tier-only match (looser but more samples)
        matched = [r for r in rows if r.recommendation == recommendation]
        summary = _summarize(matched)
        if not summary or summary.get("n_30d", 0) < _MIN_SAMPLES:
            _cache[cache_key] = (now, None)
            return None
        scope = f"all {recommendation} calls"
    else:
        scope = f"{recommendation} @ {bucket}% buy_prob"

    parts = [f"Historical track record for {scope}:"]
    if "win_rate_30d" in summary:
        parts.append(
            f"30d win-rate {summary['win_rate_30d']:.0f}% "
            f"(mean {summary['mean_return_30d']:+.1f}%, n={summary['n_30d']})"
        )
    if "win_rate_90d" in summary and summary.get("n_90d", 0) >= _MIN_SAMPLES:
        parts.append(
            f"90d win-rate {summary['win_rate_90d']:.0f}% "
            f"(mean {summary['mean_return_90d']:+.1f}%, n={summary['n_90d']})"
        )
    text = " ".join(parts)
    _cache[cache_key] = (now, text)
    return text


def invalidate_cache() -> None:
    """Clear the in-process cache. Useful after the evaluator job runs."""
    _cache.clear()


async def compute_flag_attribution(db: AsyncSession) -> dict:
    """Per-flag realized-return delta vs the no-flag baseline.

    For every distinct flag that appears in `quality_flags`, compute:
      - count of runs with that flag (evaluated at 30d)
      - mean 30d realized return for runs WITH the flag
      - mean 30d realized return for runs WITHOUT the flag (baseline)
      - delta (with - without) = empirical alpha of that flag
      - win-rate with / without
    Flags are normalized to their prefix (strip the `:value` suffix) so e.g.
    `accruals_very_aggressive:+0.15` and `accruals_very_aggressive:+0.20` both
    bucket under `accruals_very_aggressive`.
    """
    rows = await _fetch_history(db)
    if not rows:
        return {"total_runs": 0, "flags": []}

    # Normalize: strip everything after the first ':' (the value part)
    def _norm(flag: str) -> str:
        return flag.split(":", 1)[0]

    # Collect every distinct flag-prefix that appears in any row
    all_flags: set[str] = set()
    for r in rows:
        for f in (r.final_report or {}).get("quality_flags") or []:
            all_flags.add(_norm(f))

    out = []
    for flag in sorted(all_flags):
        with_flag = []
        without_flag = []
        for r in rows:
            if r.realized_return_30d is None:
                continue
            flags_here = {
                _norm(f) for f in ((r.final_report or {}).get("quality_flags") or [])
            }
            if flag in flags_here:
                with_flag.append(r.realized_return_30d)
            else:
                without_flag.append(r.realized_return_30d)
        if len(with_flag) < 3:
            continue  # too few samples to be meaningful
        m_with = sum(with_flag) / len(with_flag)
        m_wo = sum(without_flag) / len(without_flag) if without_flag else 0.0
        wins_with = sum(1 for x in with_flag if x > 0) / len(with_flag) * 100
        wins_wo = (
            sum(1 for x in without_flag if x > 0) / len(without_flag) * 100
            if without_flag
            else 0.0
        )
        out.append(
            {
                "flag": flag,
                "n_with": len(with_flag),
                "n_without": len(without_flag),
                "mean_return_with_pct": round(m_with, 2),
                "mean_return_without_pct": round(m_wo, 2),
                "alpha_delta_pct": round(m_with - m_wo, 2),
                "win_rate_with_pct": round(wins_with, 1),
                "win_rate_without_pct": round(wins_wo, 1),
            }
        )
    # Sort by absolute alpha impact, descending
    out.sort(key=lambda x: abs(x["alpha_delta_pct"]), reverse=True)
    return {"total_runs": len(rows), "flags": out}
