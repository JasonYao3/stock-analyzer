"""Walk-forward backtest harness.

Per-recommendation evaluator (already populated nightly by the scheduler)
measures individual call performance. This script measures the
**strategy**: what would the analyzer's portfolio have done if you
followed every call with equal weight, applied the recommended stops,
and exited at target or window expiry?

Usage:
    python -m scripts.backtest --window 30 --tier buy --since 2025-11-01

Output (printed table + JSON to stdout):
    n_trades
    win_rate (%)
    mean_return / median_return (%)
    cum_return (% — compounded equal-weight)
    sharpe (annualized, assuming daily granularity)
    max_drawdown (%)
    avg_holding_days
    stops_hit (%) / targets_hit (%)
    vs benchmark: equal-weight buy-and-hold of the same tickers
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select, and_

from app.database import async_session
from app.models.db_models import AnalysisRun


def _percentile(values: list[float], p: float) -> Optional[float]:
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * p
    f = int(k)
    c = min(f + 1, len(s) - 1)
    if f == c:
        return s[f]
    return s[f] + (s[c] - s[f]) * (k - f)


def _max_drawdown(equity_curve: list[float]) -> float:
    """Return max drawdown as a positive % from peak."""
    if not equity_curve:
        return 0.0
    peak = equity_curve[0]
    mdd = 0.0
    for v in equity_curve:
        if v > peak:
            peak = v
        dd = (peak - v) / peak if peak > 0 else 0.0
        if dd > mdd:
            mdd = dd
    return round(mdd * 100.0, 2)


async def _fetch_runs(
    window: int, tiers: list[str], since: Optional[datetime]
) -> list[AnalysisRun]:
    """Pull all evaluated runs with realized_return populated for the window."""
    field = f"realized_return_{window}d"
    async with async_session() as session:
        stmt = select(AnalysisRun).where(
            AnalysisRun.recommendation.in_(tiers),
            getattr(AnalysisRun, field).is_not(None),
            AnalysisRun.evaluated_at.is_not(None),
        )
        if since:
            stmt = (
                stmt.where(AnalysisRun.generated_at >= since)
                if hasattr(AnalysisRun, "generated_at")
                else stmt.where(AnalysisRun.created_at >= since)
            )
        stmt = stmt.order_by(AnalysisRun.created_at)
        result = await session.execute(stmt)
        return list(result.scalars().all())


def _simulate_trade(run: AnalysisRun, window: int) -> dict:
    """Simulate a single trade with stop/target applied.

    Conservative assumption: if the stop hit within the window, exit at
    stop (full loss). If the target hit, exit at target (full gain).
    Otherwise exit at the realized close at the end of the window.
    This is an APPROXIMATION — true intra-window paths would need daily
    OHLC; we use only the hit flags + end-of-window price the evaluator
    already stored.
    """
    rec = run.recommendation
    entry = run.price_at_run or 0.0
    end_price = getattr(run, f"realized_price_{window}d", None)
    end_ret = getattr(run, f"realized_return_{window}d", None)
    stop_hit = getattr(run, f"stop_hit_{window}d", False)
    target_hit = getattr(run, f"target_hit_{window}d", False)
    stop = run.stop_loss or 0.0
    target = run.target_price or 0.0

    direction = (
        1
        if rec in ("strong_buy", "buy")
        else (-1 if rec in ("sell", "strong_sell") else 0)
    )
    if direction == 0 or entry <= 0:
        return {"ret_pct": 0.0, "exit": "skipped", "days": window}

    # Priority: stop first (conservative), then target, then EOW
    if stop_hit and stop > 0:
        # For longs: stop is below entry → return is negative
        ret = ((stop - entry) / entry) * 100.0 * direction
        return {"ret_pct": ret, "exit": "stop", "days": window // 2}
    if target_hit and target > 0:
        ret = ((target - entry) / entry) * 100.0 * direction
        return {"ret_pct": ret, "exit": "target", "days": window // 2}
    if end_ret is not None:
        return {"ret_pct": end_ret * direction, "exit": "eow", "days": window}
    if end_price and entry:
        ret = ((end_price - entry) / entry) * 100.0 * direction
        return {"ret_pct": ret, "exit": "eow", "days": window}
    return {"ret_pct": 0.0, "exit": "no_data", "days": window}


def _compute_stats(trades: list[dict], window: int) -> dict:
    if not trades:
        return {"n_trades": 0}

    rets = [t["ret_pct"] for t in trades if t["exit"] != "no_data"]
    n = len(rets)
    wins = sum(1 for r in rets if r > 0)
    mean_r = sum(rets) / n if n else 0.0
    med_r = _percentile(rets, 0.5) or 0.0

    # Compound equity curve assuming equal weight, one trade at a time
    # (sequential, not concurrent — gives a single-track strategy view)
    equity = [100.0]
    for r in rets:
        equity.append(equity[-1] * (1 + r / 100.0))
    cum = equity[-1] - 100.0

    # Annualized Sharpe ≈ mean / std × √(252/window) — coarse since we
    # treat each trade as a period-return
    if n >= 2:
        var = sum((r - mean_r) ** 2 for r in rets) / (n - 1)
        sd = math.sqrt(var)
        sharpe = (mean_r / sd) * math.sqrt(252.0 / window) if sd > 0 else None
    else:
        sharpe = None

    avg_days = sum(t["days"] for t in trades) / len(trades) if trades else 0
    stops = sum(1 for t in trades if t["exit"] == "stop")
    targets = sum(1 for t in trades if t["exit"] == "target")

    return {
        "n_trades": n,
        "win_rate_pct": round(100.0 * wins / n, 1) if n else 0.0,
        "mean_return_pct": round(mean_r, 2),
        "median_return_pct": round(med_r, 2),
        "cum_return_pct": round(cum, 2),
        "sharpe_annualized": round(sharpe, 2) if sharpe is not None else None,
        "max_drawdown_pct": _max_drawdown(equity),
        "avg_holding_days": round(avg_days, 1),
        "stops_hit_pct": round(100.0 * stops / n, 1) if n else 0.0,
        "targets_hit_pct": round(100.0 * targets / n, 1) if n else 0.0,
        "best_trade_pct": round(max(rets), 2) if rets else None,
        "worst_trade_pct": round(min(rets), 2) if rets else None,
    }


def _benchmark_buy_and_hold(runs: list[AnalysisRun], window: int) -> dict:
    """Equal-weight buy-and-hold of the SAME tickers over the window."""
    rets = []
    for r in runs:
        v = getattr(r, f"realized_return_{window}d", None)
        if v is not None:
            rets.append(v)  # always long, no direction flip
    if not rets:
        return {"n_trades": 0}
    n = len(rets)
    mean_r = sum(rets) / n
    wins = sum(1 for x in rets if x > 0)
    equity = [100.0]
    for r in rets:
        equity.append(equity[-1] * (1 + r / 100.0))
    return {
        "n_trades": n,
        "win_rate_pct": round(100.0 * wins / n, 1),
        "mean_return_pct": round(mean_r, 2),
        "cum_return_pct": round(equity[-1] - 100.0, 2),
        "max_drawdown_pct": _max_drawdown(equity),
    }


def _format_report(stats: dict, bench: dict, tiers: list[str], window: int) -> str:
    lines = [
        "=" * 60,
        f"BACKTEST — tiers={tiers} window={window}d",
        "=" * 60,
        f"  n_trades:           {stats.get('n_trades', 0)}",
        f"  win_rate:           {stats.get('win_rate_pct', 0)}%",
        f"  mean return:        {stats.get('mean_return_pct', 0):+.2f}%",
        f"  median return:      {stats.get('median_return_pct', 0):+.2f}%",
        f"  cum return:         {stats.get('cum_return_pct', 0):+.2f}%",
        f"  sharpe (ann):       {stats.get('sharpe_annualized', 'n/a')}",
        f"  max drawdown:       {stats.get('max_drawdown_pct', 0):.2f}%",
        f"  avg holding days:   {stats.get('avg_holding_days', 0)}",
        f"  stops hit:          {stats.get('stops_hit_pct', 0)}%",
        f"  targets hit:        {stats.get('targets_hit_pct', 0)}%",
        f"  best / worst:       {stats.get('best_trade_pct', 'n/a')}% / {stats.get('worst_trade_pct', 'n/a')}%",
        "",
        "BENCHMARK (equal-weight buy-and-hold of same tickers):",
        f"  n_trades:           {bench.get('n_trades', 0)}",
        f"  win_rate:           {bench.get('win_rate_pct', 0)}%",
        f"  mean return:        {bench.get('mean_return_pct', 0):+.2f}%",
        f"  cum return:         {bench.get('cum_return_pct', 0):+.2f}%",
        f"  max drawdown:       {bench.get('max_drawdown_pct', 0):.2f}%",
        "",
        "STRATEGY vs BENCHMARK:",
    ]
    if (
        stats.get("cum_return_pct") is not None
        and bench.get("cum_return_pct") is not None
    ):
        delta = stats["cum_return_pct"] - bench["cum_return_pct"]
        lines.append(f"  alpha (cum):        {delta:+.2f}pp")
    lines.append("=" * 60)
    return "\n".join(lines)


async def run_backtest(
    window: int,
    tiers: list[str],
    since: Optional[datetime] = None,
) -> dict:
    runs = await _fetch_runs(window, tiers, since)
    if not runs:
        return {
            "error": f"No evaluated runs found for tiers={tiers}, window={window}d",
            "stats": {"n_trades": 0},
        }
    trades = [_simulate_trade(r, window) for r in runs]
    stats = _compute_stats(trades, window)
    bench = _benchmark_buy_and_hold(runs, window)
    return {
        "tiers": tiers,
        "window_days": window,
        "since": since.isoformat() if since else None,
        "stats": stats,
        "benchmark": bench,
        "report": _format_report(stats, bench, tiers, window),
    }


def main() -> None:
    p = argparse.ArgumentParser(
        description="Walk-forward backtest of analyzer recommendations"
    )
    p.add_argument("--window", type=int, default=30, choices=[30, 90])
    p.add_argument(
        "--tier",
        type=str,
        default="strong_buy,buy",
        help="comma-separated recommendations to include (default: strong_buy,buy)",
    )
    p.add_argument("--since", type=str, default=None, help="ISO date (e.g. 2025-11-01)")
    p.add_argument("--json", action="store_true", help="emit JSON only")
    args = p.parse_args()

    tiers = [t.strip() for t in args.tier.split(",") if t.strip()]
    since = datetime.fromisoformat(args.since) if args.since else None

    result = asyncio.run(run_backtest(args.window, tiers, since))

    if args.json:
        print(
            json.dumps(
                {k: v for k, v in result.items() if k != "report"},
                indent=2,
                default=str,
            )
        )
    else:
        if "error" in result:
            print(result["error"])
        else:
            print(result["report"])


if __name__ == "__main__":
    main()
