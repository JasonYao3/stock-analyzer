"""Portfolio-level risk analytics.

Per-ticker recommendations are necessary but not sufficient. Real
portfolio risk lives at the aggregate level:

  - Beta-weighted SPY exposure (the portfolio's net market risk)
  - Sector concentration vs the SPY benchmark (active sector bets)
  - Pairwise return correlations (hidden redundant exposure: 8 names
    that all secretly act like one trade because they're all GPU plays)
  - Parametric 95% 1-day VaR (worst-day expectation under normality)

All inputs come from yfinance + cached price history → ~free.
"""

from __future__ import annotations

import logging
import math
from typing import Optional

from app.data_sources.yfinance_client import yfinance_client

logger = logging.getLogger(__name__)


# SPY GICS sector weights (approximate, May 2026). Used as benchmark
# baseline for the "active sector bet" diff. Refreshed occasionally
# by hand; small drift acceptable since we report relative gaps.
_SPY_SECTOR_WEIGHTS = {
    "Technology": 31.0,
    "Financial Services": 13.0,
    "Healthcare": 11.0,
    "Consumer Cyclical": 10.5,
    "Communication Services": 9.0,
    "Industrials": 8.5,
    "Consumer Defensive": 6.0,
    "Energy": 4.0,
    "Real Estate": 2.5,
    "Utilities": 2.5,
    "Basic Materials": 2.0,
}


def _safe_pct(num: float, denom: float) -> float:
    return (num / denom * 100.0) if denom else 0.0


def _pearson(a: list[float], b: list[float]) -> Optional[float]:
    n = min(len(a), len(b))
    if n < 10:
        return None
    a = a[-n:]
    b = b[-n:]
    ma = sum(a) / n
    mb = sum(b) / n
    cov = sum((ai - ma) * (bi - mb) for ai, bi in zip(a, b)) / n
    va = sum((ai - ma) ** 2 for ai in a) / n
    vb = sum((bi - mb) ** 2 for bi in b) / n
    denom = math.sqrt(va * vb)
    return round(cov / denom, 3) if denom > 0 else None


def _daily_returns_from_history(hist) -> list[float]:
    """Convert yfinance DataFrame → list of daily simple returns."""
    if hist is None or len(hist) < 2:
        return []
    try:
        closes = hist["Close"].dropna().tolist()
    except Exception:
        return []
    returns = []
    for i in range(1, len(closes)):
        prev = closes[i - 1]
        if prev > 0:
            returns.append((closes[i] - prev) / prev)
    return returns


def compute_portfolio_risk(
    holdings: list[dict],
    lookback_days: int = 90,
    correlation_threshold: float = 0.85,
) -> dict:
    """Compute portfolio-level risk metrics.

    Args:
        holdings: list of {ticker, quantity, current_price (optional)} dicts
        lookback_days: window for correlations + VaR (90 = ~quarterly)
        correlation_threshold: pairs with |ρ| ≥ this are flagged as redundant

    Returns dict with:
        total_value, position_count
        portfolio_beta, weighted_sector_pct
        sector_weights, sector_gaps_vs_spy, concentration_flags
        correlations (top redundant pairs)
        var_95_1d_pct, var_95_1d_usd
        flags: list of human-readable risk warnings
    """
    out = {
        "total_value": 0.0,
        "position_count": 0,
        "portfolio_beta": None,
        "weighted_sector_pct": {},
        "sector_weights": {},
        "sector_gaps_vs_spy": {},
        "concentration_flags": [],
        "redundant_pairs": [],
        "var_95_1d_pct": None,
        "var_95_1d_usd": None,
        "flags": [],
        "summary": "Portfolio risk unavailable.",
    }
    if not holdings:
        out["summary"] = "Portfolio is empty."
        return out

    # ── Step 1: enrich each holding with current_price, sector, beta ──
    enriched = []
    for h in holdings:
        ticker = h.get("ticker")
        qty = h.get("quantity") or 0
        if not ticker or qty <= 0:
            continue
        try:
            info = yfinance_client.get_stock_info(ticker)
        except Exception as e:
            logger.debug(f"info fetch failed for {ticker}: {e}")
            info = {}
        price = (
            h.get("current_price")
            or info.get("regularMarketPrice")
            or info.get("currentPrice")
            or 0.0
        )
        sector = info.get("sector") or "Unknown"
        beta = info.get("beta") or 1.0
        try:
            beta = float(beta)
        except Exception:
            beta = 1.0
        # Sanity bound on beta (yfinance occasionally returns garbage)
        beta = max(-2.0, min(4.0, beta))
        value = float(qty) * float(price)
        enriched.append(
            {
                "ticker": ticker,
                "qty": float(qty),
                "price": float(price),
                "value": value,
                "sector": sector,
                "beta": beta,
            }
        )

    if not enriched:
        return out

    total = sum(h["value"] for h in enriched)
    out["total_value"] = round(total, 2)
    out["position_count"] = len(enriched)
    if total <= 0:
        return out

    # ── Step 2: weighted beta + sector weights ──
    weighted_beta = sum(h["beta"] * h["value"] for h in enriched) / total
    out["portfolio_beta"] = round(weighted_beta, 2)

    sector_w: dict[str, float] = {}
    for h in enriched:
        sector_w[h["sector"]] = sector_w.get(h["sector"], 0.0) + h["value"]
    sector_pct = {s: round(_safe_pct(v, total), 1) for s, v in sector_w.items()}
    out["sector_weights"] = dict(sorted(sector_pct.items(), key=lambda x: -x[1]))

    # ── Step 3: sector gap vs SPY (active bets) ──
    gaps = {}
    for sector, port_pct in sector_pct.items():
        spy_pct = _SPY_SECTOR_WEIGHTS.get(sector, 0.0)
        gap = round(port_pct - spy_pct, 1)
        gaps[sector] = gap
        if gap >= 15.0:
            out["concentration_flags"].append(
                f"sector_overweight:{sector}={port_pct}%_vs_spy_{spy_pct}%"
            )
        elif gap <= -10.0 and spy_pct >= 8.0:
            out["concentration_flags"].append(
                f"sector_underweight:{sector}={port_pct}%_vs_spy_{spy_pct}%"
            )
    out["sector_gaps_vs_spy"] = dict(sorted(gaps.items(), key=lambda x: -abs(x[1])))

    # ── Step 4: single-name concentration ──
    for h in enriched:
        pct = _safe_pct(h["value"], total)
        if pct >= 20.0:
            out["concentration_flags"].append(
                f"single_name_concentration:{h['ticker']}={pct:.1f}%"
            )

    # ── Step 5: pairwise correlations + VaR (needs price history) ──
    period = "6mo" if lookback_days <= 180 else "1y"
    returns_by_ticker: dict[str, list[float]] = {}
    for h in enriched:
        try:
            hist = yfinance_client.get_price_history(
                h["ticker"], period=period, interval="1d"
            )
            rets = _daily_returns_from_history(hist)
            if rets:
                # trim to lookback
                returns_by_ticker[h["ticker"]] = rets[-lookback_days:]
        except Exception as e:
            logger.debug(f"history fetch failed for {h['ticker']}: {e}")

    # Pairwise correlations
    tickers_with_data = list(returns_by_ticker.keys())
    redundant = []
    for i, t1 in enumerate(tickers_with_data):
        for t2 in tickers_with_data[i + 1 :]:
            rho = _pearson(returns_by_ticker[t1], returns_by_ticker[t2])
            if rho is not None and rho >= correlation_threshold:
                redundant.append({"pair": [t1, t2], "rho": rho})
    redundant.sort(key=lambda x: -x["rho"])
    out["redundant_pairs"] = redundant[:10]
    if redundant:
        out["flags"].append(
            f"{len(redundant)}_redundant_pair(s)_above_rho{correlation_threshold}"
        )

    # ── Step 6: parametric 95% 1-day VaR ──
    # Construct portfolio return series as the weighted sum of holding
    # returns on each common date. Use the shortest common length.
    if returns_by_ticker:
        min_len = min(len(r) for r in returns_by_ticker.values())
        if min_len >= 20:
            weights = {
                h["ticker"]: h["value"] / total
                for h in enriched
                if h["ticker"] in returns_by_ticker
            }
            # Re-normalize since some tickers may have been dropped
            w_sum = sum(weights.values())
            if w_sum > 0:
                weights = {k: v / w_sum for k, v in weights.items()}
                port_rets = []
                for i in range(min_len):
                    idx = -(min_len - i)
                    daily = sum(weights[t] * returns_by_ticker[t][idx] for t in weights)
                    port_rets.append(daily)
                mean_r = sum(port_rets) / len(port_rets)
                var_r = sum((r - mean_r) ** 2 for r in port_rets) / len(port_rets)
                sigma = math.sqrt(var_r)
                # 95% one-tail z = 1.645
                var_95 = 1.645 * sigma - mean_r
                out["var_95_1d_pct"] = round(var_95 * 100.0, 2)
                out["var_95_1d_usd"] = round(var_95 * total, 2)

    # ── Step 7: flags ──
    if out["portfolio_beta"] is not None and out["portfolio_beta"] >= 1.4:
        out["flags"].append(f"high_beta_portfolio:{out['portfolio_beta']}")
    if out["portfolio_beta"] is not None and out["portfolio_beta"] <= 0.6:
        out["flags"].append(f"low_beta_portfolio:{out['portfolio_beta']}")
    out["flags"].extend(out["concentration_flags"])
    if out["var_95_1d_pct"] is not None and out["var_95_1d_pct"] >= 3.0:
        out["flags"].append(f"high_var_1d:{out['var_95_1d_pct']}%")

    # Summary string
    parts = [
        f"{out['position_count']} positions, ${out['total_value']:,.0f}",
        (
            f"β {out['portfolio_beta']:.2f}"
            if out["portfolio_beta"] is not None
            else "β n/a"
        ),
    ]
    if out["var_95_1d_pct"] is not None:
        parts.append(
            f"VaR95 1d {out['var_95_1d_pct']}% (${abs(out['var_95_1d_usd']):,.0f})"
        )
    if out["concentration_flags"]:
        parts.append(f"{len(out['concentration_flags'])} concentration flag(s)")
    if out["redundant_pairs"]:
        parts.append(f"{len(out['redundant_pairs'])} redundant pair(s)")
    out["summary"] = "Portfolio risk: " + " | ".join(parts)

    return out
