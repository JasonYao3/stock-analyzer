"""Cross-asset stress signal — credit + curve.

Equity-only signals (price, vol, momentum) miss the cases where the
bond market sees trouble before the tape does. HY credit spreads are
the single most informative leading indicator for equity drawdowns:
when HY OAS gaps wider, the equity beta is roughly -10 (i.e. a 100bp
spread widening corresponds to ~-10% S&P over the next quarter, on
average). Yield-curve inversion is the most famous recession predictor.

This module pulls two FRED series:
  - BAMLH0A0HYM2 : ICE BofA US High Yield Master II OAS (%)
  - T10Y3M       : 10y - 3m Treasury spread (%, inversion if < 0)

…and classifies a cross-asset regime that the synthesizer prompt and
sanity layer can condition on. All $0 (FRED is free).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

from app.data_sources.fred import fred_client

logger = logging.getLogger(__name__)

# Long-run reference levels for HY OAS (post-1996 ICE BofA series):
#   p25 ≈ 3.8%, median ≈ 4.7%, p75 ≈ 6.0%, p90 ≈ 7.8%, p99 ≈ 14%+
# We classify by absolute level + 1m change (acceleration matters).


def _percentile_of(series_values: list[float], current: float) -> Optional[float]:
    """Return the percentile rank of `current` within `series_values`."""
    if not series_values:
        return None
    sv = sorted(series_values)
    n = len(sv)
    # rank of last value <= current
    lo, hi = 0, n
    while lo < hi:
        mid = (lo + hi) // 2
        if sv[mid] <= current:
            lo = mid + 1
        else:
            hi = mid
    return round(100.0 * lo / n, 1)


def get_cross_asset_signal() -> dict:
    """Pull HY OAS + yield-curve and classify a cross-asset stress regime.

    Returns a dict with:
      - regime: "risk_on" | "neutral" | "caution" | "stress" | "unknown"
      - hy_oas: current spread (%)
      - hy_oas_change_1m: change vs ~21 trading days ago (bps)
      - hy_oas_percentile_5y: percentile rank within trailing 5y
      - curve_10y_3m: current spread (%)
      - curve_inverted: bool
      - stress_score: int 0-100 (higher = more stress)
      - summary: human-readable string
    """
    out = {
        "regime": "unknown",
        "hy_oas": None,
        "hy_oas_change_1m_bps": None,
        "hy_oas_percentile_5y": None,
        "curve_10y_3m": None,
        "curve_inverted": None,
        "stress_score": None,
        "summary": "Cross-asset signal unavailable.",
    }

    fred = fred_client._get_fred()
    if not fred:
        return out

    end = datetime.now()
    start_5y = end - timedelta(days=365 * 5 + 30)

    try:
        hy = fred.get_series(
            "BAMLH0A0HYM2", observation_start=start_5y, observation_end=end
        )
        if hy is not None:
            hy = hy.dropna()
    except Exception as e:
        logger.warning(f"FRED HY OAS fetch failed: {e}")
        hy = None

    try:
        curve = fred.get_series(
            "T10Y3M", observation_start=end - timedelta(days=400), observation_end=end
        )
        if curve is not None:
            curve = curve.dropna()
    except Exception as e:
        logger.warning(f"FRED yield curve fetch failed: {e}")
        curve = None

    # HY OAS analysis
    if hy is not None and len(hy) > 0:
        current = float(hy.iloc[-1])
        out["hy_oas"] = round(current, 2)
        # 21 trading days back ≈ 1 month
        if len(hy) >= 22:
            month_ago = float(hy.iloc[-22])
            out["hy_oas_change_1m_bps"] = round((current - month_ago) * 100.0, 0)
        # 5y percentile
        vals = [float(v) for v in hy.tolist()]
        out["hy_oas_percentile_5y"] = _percentile_of(vals, current)

    # Yield curve analysis
    if curve is not None and len(curve) > 0:
        cur_curve = float(curve.iloc[-1])
        out["curve_10y_3m"] = round(cur_curve, 2)
        out["curve_inverted"] = cur_curve < 0

    # Stress score: weighted blend
    score = 0
    components = []
    if out["hy_oas"] is not None:
        oas = out["hy_oas"]
        # Absolute level contribution (0-50)
        if oas >= 8.0:
            score += 50
            components.append("HY OAS extreme")
        elif oas >= 6.0:
            score += 30
            components.append("HY OAS elevated")
        elif oas >= 4.5:
            score += 15
        else:
            score += 0
        # Acceleration contribution (0-25)
        if out["hy_oas_change_1m_bps"] is not None:
            d = out["hy_oas_change_1m_bps"]
            if d >= 100:
                score += 25
                components.append(f"HY OAS +{int(d)}bp 1m")
            elif d >= 50:
                score += 15
                components.append(f"HY OAS +{int(d)}bp 1m")
            elif d >= 25:
                score += 8
            elif d <= -50:
                score -= 10  # actively easing → risk-on
                components.append(f"HY OAS {int(d)}bp 1m (easing)")
    if out["curve_inverted"]:
        score += 15
        components.append("curve inverted")
    elif out["curve_10y_3m"] is not None and out["curve_10y_3m"] >= 1.5:
        score -= 5  # healthily steep
        components.append("curve steep")

    score = max(0, min(100, score))
    out["stress_score"] = score

    # Regime classification
    if score >= 65:
        out["regime"] = "stress"
    elif score >= 40:
        out["regime"] = "caution"
    elif score <= 10:
        out["regime"] = "risk_on"
    else:
        out["regime"] = "neutral"

    # Summary
    pieces = []
    if out["hy_oas"] is not None:
        pct = (
            f" p{out['hy_oas_percentile_5y']:.0f}"
            if out["hy_oas_percentile_5y"] is not None
            else ""
        )
        d_str = (
            f", {out['hy_oas_change_1m_bps']:+.0f}bp 1m"
            if out["hy_oas_change_1m_bps"] is not None
            else ""
        )
        pieces.append(f"HY OAS {out['hy_oas']:.2f}%{pct}{d_str}")
    if out["curve_10y_3m"] is not None:
        inv = " INVERTED" if out["curve_inverted"] else ""
        pieces.append(f"10y-3m {out['curve_10y_3m']:+.2f}%{inv}")
    pieces.append(f"stress {score}/100 ({out['regime']})")
    out["summary"] = "Cross-asset: " + " | ".join(pieces)

    return out
