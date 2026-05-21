"""Approximate sector medians for relative scoring.

Values are intentionally rounded sector medians sourced from public aggregators
(Damodaran, NYU Stern; trailing 5-year averages where available). They are NOT
intended as point-in-time accurate; they are guardrails to prevent absolute
thresholds (e.g. "P/E < 25 = cheap") from misclassifying naturally-high-multiple
sectors (tech, healthcare) or naturally-low-multiple sectors (financials, energy).

Used by the summary agent to give the scoring LLM sector-relative context.
"""

from typing import Optional

# Sector → (pe_median, roe_median%, profit_margin_median%, de_median, rev_growth_median%)
SECTOR_NORMS: dict[str, dict[str, float]] = {
    "Technology": {
        "pe": 28.0,
        "roe": 20.0,
        "margin": 18.0,
        "de": 0.5,
        "rev_growth": 12.0,
    },
    "Communication Services": {
        "pe": 22.0,
        "roe": 15.0,
        "margin": 15.0,
        "de": 0.7,
        "rev_growth": 8.0,
    },
    "Healthcare": {
        "pe": 24.0,
        "roe": 14.0,
        "margin": 10.0,
        "de": 0.6,
        "rev_growth": 7.0,
    },
    "Consumer Cyclical": {
        "pe": 20.0,
        "roe": 15.0,
        "margin": 8.0,
        "de": 1.0,
        "rev_growth": 7.0,
    },
    "Consumer Defensive": {
        "pe": 22.0,
        "roe": 18.0,
        "margin": 7.0,
        "de": 0.9,
        "rev_growth": 4.0,
    },
    "Industrials": {
        "pe": 20.0,
        "roe": 13.0,
        "margin": 8.0,
        "de": 0.9,
        "rev_growth": 6.0,
    },
    "Financial Services": {
        "pe": 12.0,
        "roe": 11.0,
        "margin": 22.0,
        "de": 2.5,
        "rev_growth": 5.0,
    },
    "Energy": {"pe": 11.0, "roe": 12.0, "margin": 9.0, "de": 0.6, "rev_growth": 5.0},
    "Basic Materials": {
        "pe": 14.0,
        "roe": 11.0,
        "margin": 8.0,
        "de": 0.6,
        "rev_growth": 5.0,
    },
    "Real Estate": {
        "pe": 30.0,
        "roe": 8.0,
        "margin": 20.0,
        "de": 1.5,
        "rev_growth": 4.0,
    },
    "Utilities": {"pe": 18.0, "roe": 9.0, "margin": 12.0, "de": 1.5, "rev_growth": 3.0},
}


def get_sector_context(sector: Optional[str]) -> str:
    """Return a prompt-ready sector-relative scoring block.

    If sector is unknown / missing, returns a generic disclaimer block so the
    LLM falls back to broad-market norms rather than silently using absolute
    thresholds.
    """
    if not sector:
        return (
            "SECTOR NORMS: Unknown sector — use broad-market medians "
            "(P/E ~20, ROE ~13%, profit margin ~10%, D/E ~0.8, revenue growth ~7%). "
            "Score relative to these defaults."
        )

    # Try exact match, then case-insensitive
    norms = SECTOR_NORMS.get(sector)
    if norms is None:
        for k, v in SECTOR_NORMS.items():
            if k.lower() == sector.lower():
                norms = v
                break

    if norms is None:
        return (
            f"SECTOR NORMS: '{sector}' not in lookup — use broad-market medians "
            "(P/E ~20, ROE ~13%, profit margin ~10%, D/E ~0.8, revenue growth ~7%)."
        )

    return (
        f"SECTOR NORMS for {sector} (score RELATIVE to these, not absolute thresholds):\n"
        f"- P/E median: {norms['pe']:.0f}× (below = value, above = growth premium)\n"
        f"- ROE median: {norms['roe']:.0f}% (above = quality)\n"
        f"- Profit margin median: {norms['margin']:.0f}% (above = pricing power)\n"
        f"- Debt/Equity median: {norms['de']:.1f} (above = leveraged for this sector)\n"
        f"- Revenue growth median: {norms['rev_growth']:.0f}% YoY (above = outperforming peers)\n"
        f"IMPORTANT: A P/E of 30 is EXPENSIVE for Energy (median 11×) but NORMAL for Technology (median 28×). "
        f"Score Value/Quality dimensions on sector-relative terms, not absolute cutoffs."
    )
