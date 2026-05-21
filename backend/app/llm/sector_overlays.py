"""Sector-specialist prompt overlays.

A single research/summary prompt cannot be expert in both biotechs (FDA
calendars, cash runway, clinical trial design) and banks (NIM, deposit
beta, NPL ratio). These overlays inject 2-5 sector-specific HARD RULES
and required metrics into the prompt so the LLM frames the analysis the
way a specialist analyst on that desk would.

Wire-up: `get_sector_overlay(sector)` returns a string to concatenate
into the research and summary prompts. Returns "" for sectors without a
specialist overlay (most generic large-caps).
"""

from __future__ import annotations

BIOTECH_OVERLAY = """
══ BIOTECH / PHARMA SECTOR OVERLAY ══
This is a biotech or pharmaceutical name. Apply specialist framing:
- Pipeline > current revenue. A pre-revenue clinical-stage biotech is
  valued on probability-of-success × NPV of each candidate, NOT P/E.
- CASH RUNWAY is paramount. If `risks` doesn't quantify months of runway
  vs the next catalyst date, the analysis is incomplete.
- The next CLINICAL CATALYST (Phase 2/3 readout, PDUFA date, AdCom
  meeting) drives 80% of near-term price action. Cite it explicitly in
  `catalysts` with the expected timing if knowable.
- Single-product binary risk: a biotech with one Phase 3 candidate is
  a binary trade — `risks` must explicitly call out the catastrophic-
  downside-on-failure scenario.
- Patent cliff: for revenue-stage pharma, name the loss-of-exclusivity
  (LOE) date for the top product and quantify the revenue at risk.
- Standard "P/E vs sector" framing does NOT apply for pre-profitability
  biotechs. Score `value` on EV / NPV-of-pipeline rather than multiples.
"""

BANK_OVERLAY = """
══ BANKS / FINANCIAL SERVICES SECTOR OVERLAY ══
This is a bank or financial-services name. Apply specialist framing:
- The KEY METRICS are: NIM (net interest margin), efficiency ratio,
  ROTCE (return on tangible common equity), NCO (net charge-offs) ratio,
  and CET1 capital ratio. If `investment_thesis` doesn't reference at
  least 3 of these, it's incomplete.
- Deposit beta in a rate-cutting cycle compresses NIM with a lag —
  short-duration loan book = faster margin compression.
- Credit quality: a rising NPL ratio or growing loan-loss reserve is
  often the leading indicator of trouble 2-3 quarters before the EPS
  miss. Flag in `risks` if reserves are building.
- Standard P/E framing is secondary to P/TBV (price-to-tangible-book)
  for banks. Score `value` on P/TBV vs peer median.
- Regulatory capital: if CET1 is below 11%, share buybacks are at risk
  → this is material to the bull thesis on capital return.
- Yield curve shape directly drives bank profitability (steepening = bullish).
"""

REIT_OVERLAY = """
══ REIT / REAL ESTATE SECTOR OVERLAY ══
This is a REIT or real-estate name. Apply specialist framing:
- The KEY METRICS are: FFO and AFFO per share (not GAAP EPS), occupancy
  rate, same-store NOI growth, and the weighted-average cost of debt.
  P/E is meaningless for REITs — use P/FFO and AFFO yield instead.
- Dividend coverage = AFFO / dividend. If AFFO doesn't cover the
  payout, the dividend is at risk — flag in `risks`.
- Rate sensitivity: every 100bp move in 10y Treasury yield moves REIT
  multiples meaningfully. A buy thesis must address the rate path.
- Lease structure: long-WALE (weighted-average lease expiry) = bond-like
  cash flows; short-WALE = re-leasing risk. Quantify if relevant.
- Property type matters enormously (office ≠ industrial ≠ data center).
  Frame the bull/bear case relative to the sub-sector cycle.
"""

ENERGY_OVERLAY = """
══ ENERGY SECTOR OVERLAY ══
This is an energy name (E&P, midstream, services, or integrated).
Apply specialist framing:
- Commodity-price beta is the dominant return driver — name the strip
  (WTI / Brent / Henry Hub) assumed and the breakeven price.
- KEY METRICS: production growth (boe/d), reserve replacement ratio,
  finding & development cost ($/boe), and FCF at strip pricing. For
  midstream: distributable cash flow (DCF) coverage. For services:
  US land rig count exposure.
- Capital discipline trumps growth-at-any-cost — investors reward
  buybacks and debt paydown over volume growth in the current era.
- ESG / transition risk: a 10y bull thesis must address terminal
  demand assumptions and the company's transition CAPEX strategy.
- Hedge book: hedged production at favorable prices is a near-term
  cash flow shield; an unhedged book is a leveraged commodity play.
"""

SAAS_OVERLAY = """
══ SAAS / CLOUD SOFTWARE SECTOR OVERLAY ══
This is a SaaS / cloud-software name. Apply specialist framing:
- The KEY METRICS are: net revenue retention (NRR / NDR), gross revenue
  retention (GRR), Rule of 40 (growth% + FCF margin%), CAC payback, and
  ARR / RPO growth. If `investment_thesis` skips these, it's incomplete.
- Standard P/E framing fails for unprofitable growth SaaS — use
  EV/Revenue or EV/ARR with a growth-adjusted lens (e.g., EV/ARR ÷ growth%).
- NRR < 110% is a yellow flag (growth becoming dependent on net-new
  logos rather than upsell); < 100% means churn is winning.
- AI-feature uplift: in 2024-2026 the dominant narrative is whether
  the company is monetizing AI features as a SKU upsell. Cite if relevant.
- Stock-based comp dilution: a "FCF positive" company that's diluting
  3%+ annually is masking the real cost of growth — flag in `risks`.
"""

RETAIL_OVERLAY = """
══ RETAIL / CONSUMER SECTOR OVERLAY ══
This is a retail or consumer-products name. Apply specialist framing:
- The KEY METRICS are: comparable store sales (comps), gross margin
  trend, inventory growth vs sales growth (rising > 1.5× is a red flag),
  and traffic / ticket decomposition.
- For consumer brands: brand pricing power = ability to take price
  without volume loss → directly cite gross margin trajectory.
- Inventory glut is the #1 retail margin killer. If days-inventory-on-
  hand is rising, expect markdowns next quarter — flag in `risks`.
- Channel mix: DTC vs wholesale vs marketplace shifts margin profile
  significantly. Recent shifts are leading indicators.
- Consumer credit / household savings rate are macro tailwinds/headwinds
  that should be cited if relevant to the discretionary vs staples mix.
"""

_OVERLAYS: dict[str, str] = {
    # GICS / yfinance sector strings → overlay
    "Healthcare": BIOTECH_OVERLAY,
    "Health Care": BIOTECH_OVERLAY,
    "Financial Services": BANK_OVERLAY,
    "Financials": BANK_OVERLAY,
    "Real Estate": REIT_OVERLAY,
    "Energy": ENERGY_OVERLAY,
    "Consumer Cyclical": RETAIL_OVERLAY,
    "Consumer Discretionary": RETAIL_OVERLAY,
    "Consumer Defensive": RETAIL_OVERLAY,
    "Consumer Staples": RETAIL_OVERLAY,
}

# Industry-level overrides (more specific than sector). yfinance "industry"
# field — e.g., "Software—Application", "Software—Infrastructure" → SAAS.
_INDUSTRY_OVERRIDES: dict[str, str] = {
    "software—application": SAAS_OVERLAY,
    "software—infrastructure": SAAS_OVERLAY,
    "software - application": SAAS_OVERLAY,
    "software - infrastructure": SAAS_OVERLAY,
    "biotechnology": BIOTECH_OVERLAY,
    "drug manufacturers—general": BIOTECH_OVERLAY,
    "drug manufacturers—specialty & generic": BIOTECH_OVERLAY,
    "oil & gas e&p": ENERGY_OVERLAY,
    "oil & gas integrated": ENERGY_OVERLAY,
    "oil & gas midstream": ENERGY_OVERLAY,
}


def get_sector_overlay(sector: str | None, industry: str | None = None) -> str:
    """Return a sector/industry specialist overlay, or "" if none applies."""
    # Industry first (more specific)
    if industry:
        match = _INDUSTRY_OVERRIDES.get(industry.lower().strip())
        if match:
            return match
    if sector:
        return _OVERLAYS.get(sector, "")
    return ""
