"""In-process LLM cost & latency observability.

A lightweight, dependency-free metrics buffer that captures every LLM
call's tokens + latency, attributed to the calling agent via a
ContextVar. Exposed via /api/observability/phases for tuning.

No database writes — bounded deque (last 5,000 calls ≈ ~24h at current
throughput). Survives the process lifetime only; that's intentional
since the goal is "what's slow/expensive RIGHT NOW", not historical BI.
"""

from __future__ import annotations

import contextvars
import statistics
import threading
import time
from collections import defaultdict, deque
from typing import Any, Optional

# Agent name attached to LLM calls. BaseAgent.run sets this; if unset
# (background tasks, evaluator) the call is bucketed as "unknown".
_current_agent: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "current_agent", default=None
)

_BUFFER_LIMIT = 5000
_buffer: deque[dict] = deque(maxlen=_BUFFER_LIMIT)
_lock = threading.Lock()

# Rough $/1M-token estimates for cost reporting. These intentionally lean
# pessimistic — better to over-estimate spend than under-report it. Edit
# as the lineup changes.
_PRICE_PER_1M = {
    "google/gemini-2.5-flash": {"prompt": 0.30, "completion": 2.50},
    "google/gemini-2.5-pro": {"prompt": 1.25, "completion": 10.00},
    "anthropic/claude-3-5-haiku": {"prompt": 0.80, "completion": 4.00},
    "anthropic/claude-3-5-sonnet": {"prompt": 3.00, "completion": 15.00},
    "openai/gpt-4o-mini": {"prompt": 0.15, "completion": 0.60},
    "openai/gpt-4o": {"prompt": 2.50, "completion": 10.00},
}


def set_current_agent(name: Optional[str]) -> contextvars.Token:
    """Set the current agent name for attribution. Returns a reset token."""
    return _current_agent.set(name)


def reset_current_agent(token: contextvars.Token) -> None:
    _current_agent.reset(token)


def _estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    # Strip provider prefix used by LiteLLM ("openrouter/google/...")
    key = model
    for prefix in ("openrouter/", "openai/", "anthropic/", "gemini/", "ollama/"):
        if key.startswith(prefix):
            key = key[len(prefix) :]
            break
    # Match longest known prefix (handles ":free" suffixes etc.)
    matched = next(
        (k for k in _PRICE_PER_1M if key.startswith(k.split("/")[-1]) or k in key),
        None,
    )
    if matched is None:
        return 0.0
    p = _PRICE_PER_1M[matched]
    return (prompt_tokens * p["prompt"] + completion_tokens * p["completion"]) / 1e6


def record_llm_call(
    *,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: int,
    success: bool,
    error_type: Optional[str] = None,
) -> None:
    """Record one LLM call. Cheap; no I/O."""
    agent = _current_agent.get() or "unknown"
    cost = _estimate_cost_usd(model, prompt_tokens, completion_tokens)
    record = {
        "ts": time.time(),
        "agent": agent,
        "model": model,
        "prompt_tokens": int(prompt_tokens),
        "completion_tokens": int(completion_tokens),
        "latency_ms": int(latency_ms),
        "success": bool(success),
        "error_type": error_type,
        "cost_usd": round(cost, 6),
    }
    with _lock:
        _buffer.append(record)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * pct
    f = int(k)
    c = min(f + 1, len(s) - 1)
    if f == c:
        return s[f]
    return s[f] + (s[c] - s[f]) * (k - f)


def get_phase_metrics(window_seconds: int = 24 * 3600) -> dict[str, Any]:
    """Aggregate metrics over the last `window_seconds`.

    Returns per-agent and per-model rollups: call count, p50/p95 latency,
    total tokens, total cost, error rate.
    """
    now = time.time()
    with _lock:
        records = [r for r in _buffer if now - r["ts"] <= window_seconds]

    by_agent: dict[str, list[dict]] = defaultdict(list)
    by_model: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_agent[r["agent"]].append(r)
        by_model[r["model"]].append(r)

    def _rollup(rs: list[dict]) -> dict[str, Any]:
        latencies = [r["latency_ms"] for r in rs]
        successes = [r for r in rs if r["success"]]
        errors = [r for r in rs if not r["success"]]
        prompt_tokens = sum(r["prompt_tokens"] for r in rs)
        completion_tokens = sum(r["completion_tokens"] for r in rs)
        cost = sum(r["cost_usd"] for r in rs)
        return {
            "calls": len(rs),
            "success_rate": round(len(successes) / len(rs), 3) if rs else 0.0,
            "error_count": len(errors),
            "p50_ms": int(_percentile(latencies, 0.5)),
            "p95_ms": int(_percentile(latencies, 0.95)),
            "mean_ms": int(statistics.mean(latencies)) if latencies else 0,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "cost_usd": round(cost, 4),
        }

    return {
        "window_seconds": window_seconds,
        "total_calls": len(records),
        "total_cost_usd": round(sum(r["cost_usd"] for r in records), 4),
        "by_agent": {a: _rollup(rs) for a, rs in by_agent.items()},
        "by_model": {m: _rollup(rs) for m, rs in by_model.items()},
    }


def get_recent_calls(limit: int = 100) -> list[dict]:
    """Return the most recent `limit` calls (newest first), redacted."""
    with _lock:
        recs = list(_buffer)[-limit:]
    return list(reversed(recs))
