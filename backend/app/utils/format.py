"""Formatting helpers to round floats and normalize text before injecting into LLM prompts.

Prevents the LLM from echoing 8-decimal floats like $404.1499938964844 back to users.
"""

from typing import Any, Optional


def fmt_price(v: Optional[float], dp: int = 2) -> str:
    """Format a price value with $ and dp decimal places. Returns 'N/A' if None."""
    if v is None or v == "N/A":
        return "N/A"
    try:
        return f"${float(v):,.{dp}f}"
    except (ValueError, TypeError):
        return "N/A"


def fmt_num(v: Optional[float], dp: int = 2) -> str:
    """Format a numeric value without $ prefix."""
    if v is None or v == "N/A":
        return "N/A"
    try:
        return f"{float(v):,.{dp}f}"
    except (ValueError, TypeError):
        return "N/A"


def fmt_pct(v: Optional[float], dp: int = 1) -> str:
    """Format as a percentage. Handles both decimal (0.12) and percent (12) inputs;
    we assume the caller already passed a percent (e.g. 2.0 for 2%)."""
    if v is None or v == "N/A":
        return "N/A"
    try:
        return f"{float(v):.{dp}f}%"
    except (ValueError, TypeError):
        return "N/A"


def fmt_money(v: Optional[float]) -> str:
    """Compact $ formatter: 1.23B / 45.6M / 1,234."""
    if v is None:
        return "N/A"
    try:
        val = float(v)
    except (ValueError, TypeError):
        return "N/A"
    if abs(val) >= 1e12:
        return f"${val/1e12:.2f}T"
    if abs(val) >= 1e9:
        return f"${val/1e9:.2f}B"
    if abs(val) >= 1e6:
        return f"${val/1e6:.1f}M"
    return f"${val:,.0f}"


def fmt_price_list(values: Any, dp: int = 2) -> str:
    """Format a list of prices to dp decimal places, comma-separated."""
    if not values:
        return "N/A"
    try:
        return ", ".join(f"${float(v):,.{dp}f}" for v in values)
    except (TypeError, ValueError):
        return str(values)
