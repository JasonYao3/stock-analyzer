import logging
from typing import Optional
from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.database import get_db
from app.models.db_models import AnalysisRun, Portfolio
from app.models.schemas import AnalysisTriggerResponse, AnalysisRunResponse
from app.orchestrator import run_analysis, in_flight_runs

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/analysis", tags=["analysis"])


@router.post("/run/{ticker}", response_model=AnalysisTriggerResponse)
async def trigger_analysis(
    ticker: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    model: Optional[str] = Query(None, description="Override LLM model for this run"),
):
    """Trigger analysis for a single stock. Runs in background."""
    ticker = ticker.upper().strip()

    # In-flight dedup: if this ticker is already being analyzed, return that
    # run_id instead of starting a duplicate. Saves both LLM cost and DB churn
    # when the user double-clicks "Run analysis" or refreshes the page.
    existing_run_id = in_flight_runs.get(ticker)
    if existing_run_id is not None:
        # Verify the run is actually still pending/running (could be stale)
        existing = await db.get(AnalysisRun, existing_run_id)
        if existing and existing.status in ("pending", "running"):
            logger.info(
                f"Dedup: returning in-flight run {existing_run_id} for {ticker}"
            )
            return AnalysisTriggerResponse(
                run_id=existing_run_id,
                ticker=ticker,
                status=existing.status,
                message=f"Analysis already in progress for {ticker} (joined existing run).",
            )
        # Stale entry — clean it up
        in_flight_runs.pop(ticker, None)

    # Check if there's an existing portfolio position
    result = await db.execute(select(Portfolio).where(Portfolio.ticker == ticker))
    holding = result.scalar_one_or_none()

    portfolio_qty = holding.quantity if holding else None
    portfolio_avg_cost = holding.avg_cost if holding else None

    # Gather full portfolio summary for context (with sector concentration)
    all_holdings = await db.execute(select(Portfolio))
    all_holdings_list = all_holdings.scalars().all()
    portfolio_summary = ""
    if all_holdings_list:
        # Compute cost-basis weight per holding + per sector (live prices not available here)
        total_cost = sum(h.quantity * h.avg_cost for h in all_holdings_list) or 1.0
        sector_cost: dict[str, float] = {}
        lines = []
        ticker_pct = None
        for h in all_holdings_list:
            cost = h.quantity * h.avg_cost
            pct = (cost / total_cost) * 100
            sector = h.sector or "Unknown"
            sector_cost[sector] = sector_cost.get(sector, 0.0) + cost
            lines.append(
                f"  {h.ticker}: {h.quantity} sh @ ${h.avg_cost:.2f} = ${cost:,.0f} ({pct:.1f}% of portfolio, {sector})"
            )
            if h.ticker == ticker:
                ticker_pct = pct
        sector_lines = [
            f"  {s}: {(c / total_cost) * 100:.1f}%"
            for s, c in sorted(sector_cost.items(), key=lambda x: -x[1])
        ]
        portfolio_summary = (
            f"Portfolio cost basis: ${total_cost:,.0f}\n"
            "Sector concentration:\n" + "\n".join(sector_lines) + "\n"
            "Holdings:\n" + "\n".join(lines)
        )
        if ticker_pct is not None:
            portfolio_summary += (
                f"\n{ticker} is currently {ticker_pct:.1f}% of the portfolio "
                f"(use this when sizing recommended_position_pct: trim if >10%, hold if 3-10%, room to add if <3%)."
            )

    # Create a placeholder run
    run = AnalysisRun(ticker=ticker, status="pending", current_phase=0)
    db.add(run)
    await db.commit()
    await db.refresh(run)

    # Run analysis in background
    background_tasks.add_task(
        _run_analysis_background,
        ticker=ticker,
        run_id=run.id,
        portfolio_qty=portfolio_qty,
        portfolio_avg_cost=portfolio_avg_cost,
        model_override=model,
        portfolio_summary=portfolio_summary,
    )

    return AnalysisTriggerResponse(
        run_id=run.id,
        ticker=ticker,
        status="pending",
        message=f"Analysis started for {ticker}. Use GET /api/analysis/{ticker}/latest to check results.",
    )


@router.post("/run-all", response_model=list[AnalysisTriggerResponse])
async def trigger_all_analysis(
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Trigger analysis for all portfolio holdings."""
    result = await db.execute(select(Portfolio))
    holdings = result.scalars().all()

    if not holdings:
        raise HTTPException(status_code=404, detail="No portfolio holdings found")

    responses = []
    for holding in holdings:
        run = AnalysisRun(ticker=holding.ticker, status="pending", current_phase=0)
        db.add(run)
        await db.commit()
        await db.refresh(run)

        background_tasks.add_task(
            _run_analysis_background,
            ticker=holding.ticker,
            run_id=run.id,
            portfolio_qty=holding.quantity,
            portfolio_avg_cost=holding.avg_cost,
        )

        responses.append(
            AnalysisTriggerResponse(
                run_id=run.id,
                ticker=holding.ticker,
                status="pending",
                message=f"Analysis queued for {holding.ticker}",
            )
        )

    return responses


@router.get("/{ticker}/latest", response_model=AnalysisRunResponse)
async def get_latest_analysis(ticker: str, db: AsyncSession = Depends(get_db)):
    """Get the latest analysis for a ticker."""
    ticker = ticker.upper().strip()
    result = await db.execute(
        select(AnalysisRun)
        .where(AnalysisRun.ticker == ticker)
        .order_by(desc(AnalysisRun.created_at))
        .limit(1)
    )
    run = result.scalar_one_or_none()

    if not run:
        raise HTTPException(status_code=404, detail=f"No analysis found for {ticker}")

    return _run_to_response(run)


@router.get("/{ticker}/history", response_model=list[AnalysisRunResponse])
async def get_analysis_history(
    ticker: str, limit: int = 20, db: AsyncSession = Depends(get_db)
):
    """Get analysis history for a ticker."""
    ticker = ticker.upper().strip()
    result = await db.execute(
        select(AnalysisRun)
        .where(AnalysisRun.ticker == ticker)
        .order_by(desc(AnalysisRun.created_at))
        .limit(limit)
    )
    runs = result.scalars().all()
    return [_run_to_response(r) for r in runs]


@router.get("/{ticker}/compare")
async def compare_analyses(ticker: str, db: AsyncSession = Depends(get_db)):
    """Compare latest completed analysis per model for a ticker."""
    ticker = ticker.upper().strip()
    result = await db.execute(
        select(AnalysisRun)
        .where(AnalysisRun.ticker == ticker, AnalysisRun.status == "completed")
        .order_by(desc(AnalysisRun.created_at))
        .limit(50)
    )
    runs = result.scalars().all()

    # Group by model, keep latest per model
    by_model: dict[str, AnalysisRun] = {}
    for r in runs:
        model_key = r.model_used or "unknown"
        if model_key not in by_model:
            by_model[model_key] = r

    comparisons = []
    for model_key, r in by_model.items():
        comparisons.append(
            {
                "model": model_key,
                "run_id": r.id,
                "completed_at": str(r.completed_at) if r.completed_at else None,
                "overall_score": r.overall_score,
                "recommendation": r.recommendation,
                "buy_probability": r.buy_probability,
                "confidence": r.confidence,
                "target_price": r.target_price,
                "stop_loss": r.stop_loss,
                "final_report": r.final_report,
            }
        )

    # ── Ensemble agreement metric ─────────────────────────────────
    # Real disagreement between independent models is the strongest signal
    # that the data is ambiguous and confidence should be discounted.
    agreement = {"models_compared": len(comparisons)}
    if len(comparisons) >= 2:
        import statistics

        scores = [
            c["overall_score"] for c in comparisons if c["overall_score"] is not None
        ]
        recs = [c["recommendation"] for c in comparisons if c["recommendation"]]
        targets = [c["target_price"] for c in comparisons if c["target_price"]]
        distinct_recs = sorted(set(recs))
        agreement["score_stdev"] = (
            round(statistics.stdev(scores), 2) if len(scores) >= 2 else 0.0
        )
        agreement["distinct_recommendations"] = distinct_recs
        agreement["target_spread_pct"] = (
            round((max(targets) - min(targets)) / min(targets) * 100, 2)
            if len(targets) >= 2 and min(targets) > 0
            else 0.0
        )
        # Verdict: stable / mixed / contested
        if len(distinct_recs) >= 3 or agreement["score_stdev"] >= 10:
            agreement["verdict"] = "contested"
        elif len(distinct_recs) == 2 or agreement["score_stdev"] >= 5:
            agreement["verdict"] = "mixed"
        else:
            agreement["verdict"] = "stable"

    return {"ticker": ticker, "comparisons": comparisons, "agreement": agreement}


@router.post("/run/{ticker}/ensemble", response_model=list[AnalysisTriggerResponse])
async def trigger_ensemble_analysis(
    ticker: str,
    background_tasks: BackgroundTasks,
    models: str = Query(
        ...,
        description="Comma-separated model ids (e.g. 'openrouter/google/gemini-2.5-flash,openrouter/anthropic/claude-3.5-sonnet')",
    ),
    db: AsyncSession = Depends(get_db),
):
    """Multi-model ensemble: trigger the same ticker analysis across N models.

    Use this when you want to gauge how robust a thesis is to model choice.
    Compare results via GET /api/analysis/{ticker}/compare — high
    disagreement (different recommendations, large score spread) means the
    data is ambiguous and the call should be made with lower confidence.
    """
    ticker = ticker.upper().strip()
    model_list = [m.strip() for m in models.split(",") if m.strip()]
    if not model_list:
        raise HTTPException(status_code=400, detail="At least one model required")
    if len(model_list) > 4:
        raise HTTPException(status_code=400, detail="Ensemble limited to 4 models")

    responses = []
    for model_id in model_list:
        run = AnalysisRun(
            ticker=ticker,
            status="pending",
            current_phase=0,
            model_used=model_id,
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)
        background_tasks.add_task(
            _run_analysis_background,
            ticker=ticker,
            run_id=run.id,
            model_override=model_id,
        )
        responses.append(
            AnalysisTriggerResponse(
                run_id=run.id,
                ticker=ticker,
                status="pending",
                message=f"Ensemble run queued for {ticker} on {model_id}",
            )
        )
    return responses


@router.get("/status/{run_id}")
async def get_analysis_status(run_id: int, db: AsyncSession = Depends(get_db)):
    """Get the status of a specific analysis run."""
    result = await db.execute(select(AnalysisRun).where(AnalysisRun.id == run_id))
    run = result.scalar_one_or_none()

    if not run:
        raise HTTPException(status_code=404, detail="Analysis run not found")

    return {
        "run_id": run.id,
        "ticker": run.ticker,
        "status": run.status,
        "current_phase": run.current_phase,
        "recommendation": run.recommendation,
        "error_message": run.error_message,
    }


@router.post("/cancel/{run_id}")
async def cancel_analysis(run_id: int, db: AsyncSession = Depends(get_db)):
    """Cancel a running analysis."""
    result = await db.execute(select(AnalysisRun).where(AnalysisRun.id == run_id))
    run = result.scalar_one_or_none()

    if not run:
        raise HTTPException(status_code=404, detail="Analysis run not found")

    if run.status not in ("running", "pending"):
        raise HTTPException(
            status_code=400, detail=f"Cannot cancel analysis with status '{run.status}'"
        )

    run.status = "cancelled"
    await db.commit()

    # Also add run_id to the orchestrator's cancelled set
    from app.orchestrator import cancelled_runs

    cancelled_runs.add(run_id)

    return {
        "run_id": run_id,
        "status": "cancelled",
        "message": f"Analysis {run_id} cancelled",
    }


async def _run_analysis_background(
    ticker: str,
    run_id: int,
    portfolio_qty: float = None,
    portfolio_avg_cost: float = None,
    model_override: str = None,
    portfolio_summary: str = "",
):
    """Background task wrapper for analysis."""
    from app.database import async_session

    # Register this ticker as in-flight so concurrent requests can dedup.
    in_flight_runs[ticker] = run_id
    try:
        async with async_session() as db:
            # Delete the placeholder run, the orchestrator creates its own
            result = await db.execute(
                select(AnalysisRun).where(AnalysisRun.id == run_id)
            )
            placeholder = result.scalar_one_or_none()
            if placeholder:
                await db.delete(placeholder)
                await db.commit()

            try:
                await run_analysis(
                    ticker=ticker,
                    db=db,
                    portfolio_qty=portfolio_qty,
                    portfolio_avg_cost=portfolio_avg_cost,
                    model_override=model_override,
                    portfolio_summary=portfolio_summary,
                )
            except Exception as e:
                logger.error(f"Background analysis failed for {ticker}: {e}")
    finally:
        # Clear in-flight marker — only if it's still ours (avoid clobbering a
        # legitimately newer run that took our slot after a stale-cleanup race).
        if in_flight_runs.get(ticker) == run_id:
            in_flight_runs.pop(ticker, None)


def _run_to_response(run: AnalysisRun) -> AnalysisRunResponse:
    return AnalysisRunResponse(
        id=run.id,
        ticker=run.ticker,
        status=run.status,
        current_phase=run.current_phase or 0,
        overall_score=run.overall_score,
        recommendation=run.recommendation,
        buy_probability=run.buy_probability,
        confidence=run.confidence,
        target_price=run.target_price,
        stop_loss=run.stop_loss,
        model_used=run.model_used,
        final_report=run.final_report,
        started_at=str(run.started_at) if run.started_at else None,
        completed_at=str(run.completed_at) if run.completed_at else None,
        created_at=str(run.created_at) if run.created_at else "",
    )
