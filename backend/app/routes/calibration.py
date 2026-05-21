"""Calibration / backtest endpoints.

Surfaces the realized performance of past recommendations, bucketed by
`buy_probability` decile, recommendation tier, and quality-flag presence.
Lets the user answer "when this tool says 75% confidence on a strong_buy,
how often is that right in the next 30/90 days?"
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.db_models import AnalysisRun
from app.utils.evaluator import evaluate_pending_runs
from app.utils.calibration import compute_flag_attribution, invalidate_cache

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/calibration", tags=["calibration"])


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


def _summarize(runs: list[AnalysisRun], window: int) -> list[dict]:
    """Bucket runs by buy_probability decile and compute realized stats."""
    price_attr = f"realized_price_{window}d"
    ret_attr = f"realized_return_{window}d"
    target_attr = f"target_hit_{window}d"
    stop_attr = f"stop_hit_{window}d"

    buckets: dict[str, list[AnalysisRun]] = {}
    for r in runs:
        if getattr(r, price_attr) is None:
            continue
        buckets.setdefault(_bucket(r.buy_probability), []).append(r)

    out = []
    for bucket, items in sorted(buckets.items(), reverse=True):
        rets = [getattr(r, ret_attr) for r in items if getattr(r, ret_attr) is not None]
        if not rets:
            continue
        wins = sum(1 for x in rets if x > 0)
        target_hits = sum(1 for r in items if getattr(r, target_attr))
        stop_hits = sum(1 for r in items if getattr(r, stop_attr))
        out.append(
            {
                "buy_probability_bucket": bucket,
                "count": len(items),
                "win_rate_pct": round(wins / len(rets) * 100, 1),
                "mean_return_pct": round(sum(rets) / len(rets), 2),
                "median_return_pct": round(sorted(rets)[len(rets) // 2], 2),
                "max_return_pct": round(max(rets), 2),
                "min_return_pct": round(min(rets), 2),
                "target_hit_rate_pct": round(target_hits / len(items) * 100, 1),
                "stop_hit_rate_pct": round(stop_hits / len(items) * 100, 1),
            }
        )
    return out


def _by_recommendation(runs: list[AnalysisRun], window: int) -> list[dict]:
    price_attr = f"realized_price_{window}d"
    ret_attr = f"realized_return_{window}d"
    target_attr = f"target_hit_{window}d"
    stop_attr = f"stop_hit_{window}d"

    groups: dict[str, list[AnalysisRun]] = {}
    for r in runs:
        if getattr(r, price_attr) is None or not r.recommendation:
            continue
        groups.setdefault(r.recommendation, []).append(r)

    order = ["strong_buy", "buy", "hold", "sell", "strong_sell"]
    out = []
    for rec in order:
        items = groups.get(rec)
        if not items:
            continue
        rets = [getattr(r, ret_attr) for r in items if getattr(r, ret_attr) is not None]
        if not rets:
            continue
        wins = sum(1 for x in rets if x > 0)
        target_hits = sum(1 for r in items if getattr(r, target_attr))
        stop_hits = sum(1 for r in items if getattr(r, stop_attr))
        out.append(
            {
                "recommendation": rec,
                "count": len(items),
                "win_rate_pct": round(wins / len(rets) * 100, 1),
                "mean_return_pct": round(sum(rets) / len(rets), 2),
                "target_hit_rate_pct": round(target_hits / len(items) * 100, 1),
                "stop_hit_rate_pct": round(stop_hits / len(items) * 100, 1),
            }
        )
    return out


@router.get("")
async def calibration_report(db: AsyncSession = Depends(get_db)):
    """Return a calibration report bucketed by buy_probability and recommendation."""
    stmt = select(AnalysisRun).where(AnalysisRun.status == "completed")
    result = await db.execute(stmt)
    runs = list(result.scalars().all())

    evaluated_30 = sum(1 for r in runs if r.realized_price_30d is not None)
    evaluated_90 = sum(1 for r in runs if r.realized_price_90d is not None)

    return {
        "total_runs": len(runs),
        "evaluated_30d": evaluated_30,
        "evaluated_90d": evaluated_90,
        "by_probability_30d": _summarize(runs, 30),
        "by_probability_90d": _summarize(runs, 90),
        "by_recommendation_30d": _by_recommendation(runs, 30),
        "by_recommendation_90d": _by_recommendation(runs, 90),
    }


@router.post("/evaluate")
async def trigger_evaluation():
    """Manually trigger the backtest evaluator (otherwise runs on a schedule)."""
    summary = await evaluate_pending_runs()
    invalidate_cache()  # priors are stale after new realized data arrives
    return {"status": "ok", **summary}


@router.get("/flags")
async def flag_attribution(db: AsyncSession = Depends(get_db)):
    """Per-quality-flag realized-return delta vs the no-flag baseline.

    Tells you empirically which sanity-check flags add or subtract alpha,
    sorted by absolute impact. Use this to decide which flags deserve more
    weight in the score and which to drop.
    """
    return await compute_flag_attribution(db)


@router.get("/stability/{ticker}")
async def stability(
    ticker: str,
    n: int = Query(5, ge=2, le=20, description="Number of most recent runs to compare"),
    db: AsyncSession = Depends(get_db),
):
    """Walk-forward stability: are the last N runs of this ticker telling a
    consistent story, or is the model noisily wandering?

    Large swings in `overall_score` or `recommendation` between back-to-back
    runs (with no commensurate news/price move) mean the output is unreliable
    and you should trust it less. Quantified by the std-dev of `overall_score`
    and the count of distinct recommendations across the window.
    """
    ticker = ticker.upper()
    stmt = (
        select(AnalysisRun)
        .where(AnalysisRun.ticker == ticker)
        .where(AnalysisRun.status == "completed")
        .order_by(AnalysisRun.completed_at.desc())
        .limit(n)
    )
    result = await db.execute(stmt)
    runs = list(result.scalars().all())
    if len(runs) < 2:
        return {
            "ticker": ticker,
            "n_runs": len(runs),
            "stability": "insufficient_data",
            "runs": [],
        }

    import statistics

    scores = [r.overall_score for r in runs if r.overall_score is not None]
    confidences = [r.confidence for r in runs if r.confidence is not None]
    recs = [r.recommendation for r in runs if r.recommendation]
    distinct_recs = sorted(set(recs))

    score_stdev = statistics.stdev(scores) if len(scores) >= 2 else 0.0
    conf_stdev = statistics.stdev(confidences) if len(confidences) >= 2 else 0.0

    # Stability tiers:
    #  - "stable"       score σ < 4 and recommendation never changes
    #  - "drifting"     score σ < 8 but recommendation changed once
    #  - "noisy"        score σ ≥ 8 OR recommendation has ≥ 3 distinct values
    if score_stdev >= 8 or len(distinct_recs) >= 3:
        stability = "noisy"
    elif score_stdev >= 4 or len(distinct_recs) == 2:
        stability = "drifting"
    else:
        stability = "stable"

    return {
        "ticker": ticker,
        "n_runs": len(runs),
        "stability": stability,
        "score_stdev": round(score_stdev, 2),
        "confidence_stdev": round(conf_stdev, 2),
        "distinct_recommendations": distinct_recs,
        "runs": [
            {
                "id": r.id,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "recommendation": r.recommendation,
                "overall_score": r.overall_score,
                "confidence": r.confidence,
                "target_price": r.target_price,
                "stop_loss": r.stop_loss,
                "price_at_run": r.price_at_run,
            }
            for r in runs
        ],
    }
