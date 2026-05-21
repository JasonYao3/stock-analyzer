"""LLM cost & latency observability endpoint.

Exposes per-agent and per-model rollups (call count, p50/p95 latency,
token spend, estimated cost) so we can tune phase timeouts, concurrency,
and model selection from data instead of vibes.
"""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.utils.observability import get_phase_metrics, get_recent_calls

router = APIRouter(prefix="/api/observability", tags=["observability"])


@router.get("/phases")
async def phase_metrics(
    window_hours: int = Query(24, ge=1, le=168, description="Lookback window in hours"),
):
    """Per-agent and per-model latency/cost rollups over the last N hours."""
    return get_phase_metrics(window_seconds=window_hours * 3600)


@router.get("/recent")
async def recent_calls(
    limit: int = Query(
        100, ge=1, le=1000, description="How many recent calls to return"
    ),
):
    """Most-recent LLM calls (newest first). Useful for debugging slow runs."""
    return {"calls": get_recent_calls(limit=limit)}
