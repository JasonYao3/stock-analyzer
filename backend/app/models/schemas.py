from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime

# ──────────────────────────────────────────────
# Simplified LLM-facing schemas (what the LLM generates)
# Smaller models struggle with complex schemas.
# Agents merge LLM output into the full schemas below.
# ──────────────────────────────────────────────


class LLMMarketAnalysis(BaseModel):
    trend: str = "neutral"  # bullish, bearish, neutral
    trend_strength: str = "moderate"  # weak, moderate, strong
    detailed_analysis: str = ""  # Multi-paragraph narrative technical analysis
    summary: str = ""


class LLMNewsAnalysis(BaseModel):
    overall_sentiment: float = 0.0  # -1.0 to 1.0
    sentiment_label: str = "neutral"
    key_themes: list[str] = Field(default_factory=list)
    notable_events: list[str] = Field(default_factory=list)
    summary: str = ""


class LLMFundamentalsAnalysis(BaseModel):
    valuation_assessment: str = ""  # undervalued, fairly_valued, overvalued
    macro_assessment: str = ""
    summary: str = ""


class LLMDebateThesis(BaseModel):
    thesis_statement: str
    arguments: list[str] = Field(default_factory=list)
    catalysts: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    rebuttal: str = ""  # strongest counter-point against this thesis and why it's wrong
    derived_target: float = (
        0.0  # numeric price target derivable from cited support/resistance/multiple
    )
    derivation: str = ""  # 1 sentence explaining how derived_target was anchored
    confidence: float = 0.5
    summary: str = ""


class LLMDebateOutput(BaseModel):
    """Single LLM call returning BOTH bull and bear theses with differentiated confidence."""

    bull: LLMDebateThesis
    bear: LLMDebateThesis
    winner: str = "tie"  # "bull", "bear", or "tie"
    convergence_notes: list[str] = Field(
        default_factory=list
    )  # places where data sources agree
    divergence_notes: list[str] = Field(
        default_factory=list
    )  # places where they conflict


class LLMResearchOutput(BaseModel):
    long_probability: float  # 0-100
    short_probability: float  # 0-100
    confidence: float  # 0-100
    recommendation: str  # strong_buy, buy, hold, sell, strong_sell
    key_factors: list[str] = Field(default_factory=list)
    data_cross_references: list[str] = Field(default_factory=list)
    risk_level: str = "moderate"
    summary: str = ""


class LLMRedTeamOutput(BaseModel):
    """Adversarial post-research kill-shot finder.

    Single LLM call run AFTER research. Job: assume the trade is wrong
    and identify the single most damaging fact, ratio, filing, peer
    comparison, or scenario that the analysis missed or underweighted.
    """

    finding: str = ""  # 1-2 sentence kill-shot
    severity: str = "low"  # low | med | high
    evidence: str = ""  # specific data point or filing reference


class LLMThesisJudgeOutput(BaseModel):
    """Independent rubric-based grader of the synthesized thesis.

    Run AFTER summary on the final report. Scores the THESIS itself
    (not the recommendation) on specificity, falsifiability, evidence
    linkage, and internal consistency. Catches vague handwavy reasoning
    that current sanity checks cannot detect.
    """

    specificity_score: int = 0  # 0-10: are claims quantified or vague?
    falsifiability_score: int = 0  # 0-10: stated conditions that would invalidate it?
    evidence_score: int = 0  # 0-10: claims linked to specific data points?
    consistency_score: int = 0  # 0-10: do thesis/catalysts/risks cohere?
    overall_score: int = 0  # 0-10: holistic grade
    weakest_link: str = ""  # 1-sentence diagnosis of the worst aspect
    improvement_suggestion: str = ""  # 1-sentence concrete fix


class LLMTradeScenario(BaseModel):
    holding_period: str = "1m"
    entry_price: float = 0.0
    target_price: float = 0.0
    stop_loss: float = 0.0
    expected_return_pct: float = 0.0
    expected_return_dollar: float = 0.0
    fees_estimate: float = 0.0
    tax_estimate: float = 0.0
    net_return: float = 0.0
    risk_reward_ratio: float = 0.0
    probability_of_profit: float = 0.0


class LLMTraderOutput(BaseModel):
    current_price: float = 0.0
    scenarios: list[LLMTradeScenario] = Field(default_factory=list)
    best_scenario: str = "1m"
    upcoming_catalysts: list[str] = Field(default_factory=list)
    summary: str = ""


class LLMStrategyOutput(BaseModel):
    recommended_stop_loss: float = 0.0
    recommended_target: float = 0.0
    recommended_position_pct: float = 0.0  # % of portfolio (integer 1-100, NOT decimal)
    risk_reward_ratio: float = 0.0
    aggressive_stop_loss: float = 0.0
    aggressive_target: float = 0.0
    aggressive_position_pct: float = 0.0
    aggressive_rationale: str = ""
    conservative_stop_loss: float = 0.0
    conservative_target: float = 0.0
    conservative_position_pct: float = 0.0
    conservative_rationale: str = ""
    summary: str = ""


class LLMTradePlanOutput(BaseModel):
    """Single LLM call producing trader scenarios + strategy risk parameters together."""

    current_price: float = 0.0
    scenarios: list[LLMTradeScenario] = Field(default_factory=list)
    best_scenario: str = "1m"
    upcoming_catalysts: list[str] = Field(default_factory=list)
    trader_summary: str = ""
    # Strategy fields
    aggressive_stop_loss: float = 0.0
    aggressive_target: float = 0.0
    aggressive_position_pct: float = 0.0
    aggressive_rationale: str = ""
    conservative_stop_loss: float = 0.0
    conservative_target: float = 0.0
    conservative_position_pct: float = 0.0
    conservative_rationale: str = ""
    recommended_stop_loss: float = 0.0
    recommended_target: float = 0.0
    recommended_position_pct: float = 0.0
    risk_reward_ratio: float = 0.0
    strategy_summary: str = ""


class LLMFinalReport(BaseModel):
    overall_score: float = 50.0  # 0-100
    momentum_score: float = 50.0  # 0-100
    value_score: float = 50.0  # 0-100
    quality_score: float = 50.0  # 0-100
    recommendation: str = "hold"  # strong_buy, buy, hold, sell, strong_sell
    buy_probability: float = 50.0  # 0-100
    sell_probability: float = 50.0  # 0-100
    confidence: float = 50.0  # 0-100
    target_price: Optional[float] = 0.0
    stop_loss: Optional[float] = 0.0
    holding_period: str = ""
    investment_thesis: str = ""
    action_plan: list[dict] = Field(default_factory=list)
    action_summary: str = ""


class LLMEarningsAnalysis(BaseModel):
    memo_points: list = Field(default_factory=list)
    metrics_table: list = Field(default_factory=list)
    bull_arguments: list[str] = Field(default_factory=list)
    bear_arguments: list[str] = Field(default_factory=list)
    key_risks: list[str] = Field(default_factory=list)
    catalysts_90d: list[str] = Field(default_factory=list)
    catalysts_12m: list[str] = Field(default_factory=list)
    diligence_questions: list[str] = Field(default_factory=list)
    investment_thesis: str = ""
    thesis_recommendation: str = "hold"
    entry_price: Optional[float] = None
    summary: str = ""


class LLMPresidentialSentiment(BaseModel):
    sentiment_score: float = 0.0  # -1.0 to 1.0
    sentiment_label: str = (
        "neutral"  # very_bearish, bearish, neutral, bullish, very_bullish
    )
    market_impact: str = "low"  # low, moderate, high, very_high
    key_topics: list[str] = Field(default_factory=list)
    tariff_mentions: list[str] = Field(default_factory=list)
    sector_impacts: list[str] = Field(default_factory=list)
    summary: str = ""


# ──────────────────────────────────────────────
# Phase 1: Data Collection Agent Outputs
# ──────────────────────────────────────────────


class TechnicalSignal(BaseModel):
    indicator: str
    value: float
    signal: str  # bullish, bearish, neutral
    description: str


class MarketAnalysis(BaseModel):
    ticker: str
    current_price: float
    price_change_pct: float
    volume: float
    avg_volume: float
    fifty_two_week_high: float
    fifty_two_week_low: float
    sma_50: Optional[float] = None
    sma_200: Optional[float] = None
    rsi_14: Optional[float] = None
    macd_value: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_histogram: Optional[float] = None
    bollinger_upper: Optional[float] = None
    bollinger_middle: Optional[float] = None
    bollinger_lower: Optional[float] = None
    support_levels: list[float] = Field(default_factory=list)
    resistance_levels: list[float] = Field(default_factory=list)
    signals: list[TechnicalSignal] = Field(default_factory=list)
    trend: str = "neutral"  # bullish, bearish, neutral
    trend_strength: str = "moderate"  # weak, moderate, strong
    detailed_analysis: str = ""  # Full narrative analysis
    summary: str = ""


class NewsArticle(BaseModel):
    title: str
    source: str
    url: str
    published: Optional[str] = None
    sentiment: Optional[str] = None  # positive, negative, neutral


class NewsAnalysis(BaseModel):
    ticker: str
    articles: list[NewsArticle] = Field(default_factory=list)
    overall_sentiment: float = 0.0  # -1.0 (very bearish) to 1.0 (very bullish)
    sentiment_label: str = "neutral"
    key_themes: list[str] = Field(default_factory=list)
    notable_events: list[str] = Field(default_factory=list)
    summary: str = ""


class RedditPost(BaseModel):
    title: str
    subreddit: str
    score: int
    num_comments: int
    url: str
    sentiment: Optional[str] = None


class SocialAnalysis(BaseModel):
    ticker: str
    total_mentions: int = 0
    posts: list[RedditPost] = Field(default_factory=list)
    sentiment_score: float = 0.0  # -1.0 to 1.0
    sentiment_label: str = "neutral"
    trending_topics: list[str] = Field(default_factory=list)
    notable_posts: list[str] = Field(default_factory=list)
    summary: str = ""


class MacroIndicator(BaseModel):
    name: str
    value: float
    previous: Optional[float] = None
    change: Optional[float] = None
    date: str
    assessment: str = ""  # expansionary, contractionary, neutral


class FundamentalsAnalysis(BaseModel):
    ticker: str
    # Valuation ratios
    pe_ratio: Optional[float] = None
    forward_pe: Optional[float] = None
    pb_ratio: Optional[float] = None
    ps_ratio: Optional[float] = None
    peg_ratio: Optional[float] = None
    # Profitability
    roe: Optional[float] = None
    profit_margin: Optional[float] = None
    operating_margin: Optional[float] = None
    # Financial health
    debt_to_equity: Optional[float] = None
    current_ratio: Optional[float] = None
    # Growth
    revenue_growth: Optional[float] = None
    earnings_growth: Optional[float] = None
    eps: Optional[float] = None
    # Dividends
    dividend_yield: Optional[float] = None
    # Market
    market_cap: Optional[float] = None
    beta: Optional[float] = None
    # Macro environment
    macro_indicators: list[MacroIndicator] = Field(default_factory=list)
    next_fomc_date: Optional[str] = None
    fed_funds_rate: Optional[float] = None
    # Financials (from yfinance earnings data)
    revenue: Optional[float] = None
    gross_profit: Optional[float] = None
    operating_income: Optional[float] = None
    net_income: Optional[float] = None
    ebitda: Optional[float] = None
    free_cash_flow: Optional[float] = None
    operating_cash_flow: Optional[float] = None
    total_debt: Optional[float] = None
    cash_and_equivalents: Optional[float] = None
    quarter_date: Optional[str] = None
    # Company info
    company_name: Optional[str] = None
    sector: Optional[str] = None
    industry: Optional[str] = None
    next_earnings_date: Optional[str] = None
    # LLM assessment
    valuation_assessment: str = ""  # undervalued, fairly_valued, overvalued
    macro_assessment: str = ""
    summary: str = ""


# ── Earnings IC Memo ──


class MemoPoint(BaseModel):
    point_number: int = 0
    title: str = ""
    what_happened: str = ""
    why_it_matters: str = ""
    evidence: str = ""
    model_impact: str = ""


class EarningsMetric(BaseModel):
    metric_name: str = ""
    reported: Optional[str] = None
    prior_year: Optional[str] = None
    change_pct: Optional[str] = None


class SECFiling(BaseModel):
    form_type: str = ""
    filing_date: str = ""
    url: str = ""
    description: str = ""


class EarningsAnalysis(BaseModel):
    ticker: str
    quarter_date: str = ""
    company_name: str = ""
    sector: str = ""
    industry: str = ""
    # IC Memo
    memo_points: list[MemoPoint] = Field(default_factory=list)
    metrics_table: list[EarningsMetric] = Field(default_factory=list)
    # Bull/Bear/Risk
    bull_arguments: list[str] = Field(default_factory=list)
    bear_arguments: list[str] = Field(default_factory=list)
    key_risks: list[str] = Field(default_factory=list)
    catalysts_90d: list[str] = Field(default_factory=list)
    catalysts_12m: list[str] = Field(default_factory=list)
    diligence_questions: list[str] = Field(default_factory=list)
    # Thesis
    investment_thesis: str = ""
    thesis_recommendation: str = "hold"
    entry_price: Optional[float] = None
    # SEC filings
    recent_filings: list[SECFiling] = Field(default_factory=list)
    # Raw financials for display
    revenue: Optional[float] = None
    gross_profit: Optional[float] = None
    operating_income: Optional[float] = None
    net_income: Optional[float] = None
    ebitda: Optional[float] = None
    free_cash_flow: Optional[float] = None
    operating_cash_flow: Optional[float] = None
    total_debt: Optional[float] = None
    cash_and_equivalents: Optional[float] = None
    next_earnings_date: Optional[str] = None
    summary: str = ""


class PresidentialPost(BaseModel):
    title: str
    source: str
    url: str
    published: Optional[str] = None


class PresidentialSentiment(BaseModel):
    ticker: str
    total_posts: int = 0
    posts: list[PresidentialPost] = Field(default_factory=list)
    sentiment_score: float = 0.0  # -1.0 to 1.0
    sentiment_label: str = "neutral"
    market_impact: str = "low"  # low, moderate, high, very_high
    key_topics: list[str] = Field(default_factory=list)
    tariff_mentions: list[str] = Field(default_factory=list)
    sector_impacts: list[str] = Field(default_factory=list)
    summary: str = ""


# ──────────────────────────────────────────────
# Phase 2: Bull-Bear Debate Outputs
# ──────────────────────────────────────────────


class DebateArgument(BaseModel):
    point: str
    supporting_data: str
    strength: str = "moderate"  # weak, moderate, strong


class DebateThesis(BaseModel):
    ticker: str
    position: str  # bull or bear
    thesis_statement: str
    arguments: list[str] = Field(default_factory=list)
    catalysts: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    rebuttal: str = ""  # strongest counter-argument and why it's wrong
    derived_target: Optional[float] = None  # numeric target with derivation
    derivation: str = ""
    timeframe: str = "medium_term"  # short_term, medium_term, long_term
    confidence: float = 0.5  # 0.0 to 1.0
    summary: str = ""


# ──────────────────────────────────────────────
# Phase 3: Research/Probability Output
# ──────────────────────────────────────────────


class ResearchOutput(BaseModel):
    ticker: str
    long_probability: float  # 0-100%
    short_probability: float  # 0-100%
    confidence: float  # 0-100%
    recommendation: str  # strong_buy, buy, hold, sell, strong_sell
    key_factors: list[str] = Field(default_factory=list)
    data_cross_references: list[str] = Field(default_factory=list)
    risk_level: str = "moderate"  # low, moderate, high, very_high
    summary: str = ""


# ──────────────────────────────────────────────
# Phase 4: Trader + Strategy Outputs
# ──────────────────────────────────────────────


class TradeScenario(BaseModel):
    holding_period: str  # 1d, 1w, 1m, 3m
    entry_price: float
    target_price: float
    stop_loss: float
    expected_return_pct: float
    expected_return_dollar: float
    fees_estimate: float
    tax_estimate: float
    net_return: float
    risk_reward_ratio: float
    probability_of_profit: float


class TraderOutput(BaseModel):
    ticker: str
    current_price: float
    scenarios: list[TradeScenario] = Field(default_factory=list)
    best_scenario: Optional[str] = None  # holding_period of best risk-adjusted return
    upcoming_catalysts: list[str] = Field(default_factory=list)
    summary: str = ""


class StrategyOutput(BaseModel):
    ticker: str
    # Aggressive view
    aggressive_stop_loss: float
    aggressive_target: float
    aggressive_position_pct: float  # % of portfolio
    aggressive_rationale: str = ""
    # Conservative view
    conservative_stop_loss: float
    conservative_target: float
    conservative_position_pct: float
    conservative_rationale: str = ""
    # Final recommendation (synthesis)
    recommended_stop_loss: float
    recommended_target: float
    recommended_position_pct: float
    risk_reward_ratio: float
    summary: str = ""


# ──────────────────────────────────────────────
# Phase 5: Final Summary Output
# ──────────────────────────────────────────────


class ActionStep(BaseModel):
    phase: (
        str  # current, post_earnings, pullback_support, trend_confirm, stop_triggered
    )
    trigger: str
    action: str
    position_pct: float  # target position size %

    @field_validator("trigger", mode="before")
    @classmethod
    def coerce_trigger(cls, v: object) -> str:
        return str(v)


class FinalReport(BaseModel):
    ticker: str
    generated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    # Scores
    overall_score: float  # 0-100
    momentum_score: float  # 0-100
    value_score: float  # 0-100
    quality_score: float  # 0-100
    # Recommendation
    recommendation: str  # strong_buy, buy, hold, sell, strong_sell
    buy_probability: float  # 0-100%
    sell_probability: float  # 0-100%
    confidence: float  # 0-100%
    # Prices
    current_price: float
    target_price: Optional[float] = 0.0
    stop_loss: Optional[float] = 0.0
    # Portfolio context
    portfolio_qty: Optional[float] = None
    portfolio_avg_cost: Optional[float] = None
    unrealized_pnl: Optional[float] = None
    unrealized_pnl_pct: Optional[float] = None
    # Holding period
    holding_period: str = ""  # e.g. "1-2 weeks", "3-6 months", "12+ months"
    # Action plan
    action_plan: list[ActionStep] = Field(default_factory=list)
    action_summary: str = ""
    investment_thesis: str = ""
    # Sub-reports
    market_analysis: Optional[MarketAnalysis] = None
    news_analysis: Optional[NewsAnalysis] = None
    social_analysis: Optional[SocialAnalysis] = None
    fundamentals_analysis: Optional[FundamentalsAnalysis] = None
    earnings_analysis: Optional[EarningsAnalysis] = None
    presidential_sentiment: Optional[PresidentialSentiment] = None
    bull_thesis: Optional[DebateThesis] = None
    bear_thesis: Optional[DebateThesis] = None
    research: Optional[ResearchOutput] = None
    trader: Optional[TraderOutput] = None
    strategy: Optional[StrategyOutput] = None
    # Quality / sanity warnings raised by the deterministic validator
    quality_flags: list[str] = Field(default_factory=list)
    # Convergence/divergence notes from the debate agent
    convergence_notes: list[str] = Field(default_factory=list)
    divergence_notes: list[str] = Field(default_factory=list)
    # Red-team finding (kill-shot) — adversarial post-research review
    red_team_finding: Optional[str] = None
    red_team_severity: Optional[str] = None  # low | med | high
    red_team_evidence: Optional[str] = None
    # Factor decomposition (z-scores vs peers / SPY universe). Each is in
    # standard deviations; positive = better on that factor for the long side.
    factor_quality: Optional[float] = None
    factor_value: Optional[float] = None
    factor_momentum: Optional[float] = None
    factor_low_vol: Optional[float] = None
    factor_composite: Optional[float] = None
    # Cross-asset stress signal (HY credit spreads + yield curve). Surfaced
    # for UI visibility and historical regime tracking.
    cross_asset_regime: Optional[str] = None  # risk_on | neutral | caution | stress
    cross_asset_stress_score: Optional[int] = None  # 0-100
    cross_asset_hy_oas: Optional[float] = None  # %
    cross_asset_summary: Optional[str] = None
    # Thesis quality judge (rubric-based grader of the synthesized thesis)
    thesis_quality_score: Optional[int] = None  # 0-10 overall
    thesis_specificity: Optional[int] = None  # 0-10
    thesis_falsifiability: Optional[int] = None  # 0-10
    thesis_evidence: Optional[int] = None  # 0-10
    thesis_consistency: Optional[int] = None  # 0-10
    thesis_weakest_link: Optional[str] = None
    thesis_improvement: Optional[str] = None
    # Conviction bucket derived from confidence + signal agreement (UI: 3-bar chart)
    # one of: "low", "medium", "high"
    conviction_label: str = "medium"
    # Uncertainty range around long_probability, in percentage points (e.g., 12.5
    # means buy_prob ± 12.5pp). Used by the UI to render conviction bars.
    uncertainty_pct: float = 15.0


# ──────────────────────────────────────────────
# API Request/Response Schemas
# ──────────────────────────────────────────────


class PortfolioCreate(BaseModel):
    ticker: str
    name: Optional[str] = None
    quantity: float
    avg_cost: float
    asset_type: str = "STK"
    currency: str = "USD"
    sector: Optional[str] = None
    notes: Optional[str] = None


class PortfolioUpdate(BaseModel):
    quantity: Optional[float] = None
    avg_cost: Optional[float] = None
    name: Optional[str] = None
    currency: Optional[str] = None
    sector: Optional[str] = None
    notes: Optional[str] = None


class PortfolioResponse(BaseModel):
    id: int
    ticker: str
    name: Optional[str]
    quantity: float
    avg_cost: float
    asset_type: str
    currency: str
    sector: Optional[str] = None
    notes: Optional[str] = None
    added_at: Optional[str] = None
    current_price: Optional[float] = None
    market_value: Optional[float] = None
    unrealized_pnl: Optional[float] = None
    unrealized_pnl_pct: Optional[float] = None
    latest_score: Optional[float] = None
    latest_recommendation: Optional[str] = None

    model_config = {"from_attributes": True}


class AnalysisRunResponse(BaseModel):
    id: int
    ticker: str
    status: str
    current_phase: int
    overall_score: Optional[float]
    recommendation: Optional[str]
    buy_probability: Optional[float]
    confidence: Optional[float]
    target_price: Optional[float]
    stop_loss: Optional[float]
    model_used: Optional[str] = None
    final_report: Optional[FinalReport] = None
    started_at: Optional[str]
    completed_at: Optional[str]
    created_at: str

    model_config = {"from_attributes": True}


class AnalysisTriggerResponse(BaseModel):
    run_id: int
    ticker: str
    status: str
    message: str


class MarketIndex(BaseModel):
    symbol: str
    name: str
    price: float
    change: float
    change_pct: float
    open: Optional[float] = None
    high: Optional[float] = None
    low: Optional[float] = None
    previous_close: Optional[float] = None
    sparkline: list[float] = Field(default_factory=list)


class MarketOverview(BaseModel):
    indices: list[MarketIndex] = Field(default_factory=list)
    updated_at: str = ""


class SettingsUpdate(BaseModel):
    llm_provider: Optional[str] = None
    llm_model: Optional[str] = None
    llm_api_key: Optional[str] = None
    alpha_vantage_key: Optional[str] = None
    fred_api_key: Optional[str] = None
    reddit_client_id: Optional[str] = None
    reddit_client_secret: Optional[str] = None
    scheduler_interval_hours: Optional[int] = None
    scheduler_market_hours_only: Optional[bool] = None
    # High-accuracy mode: 1 = off, 3 = recommended on. Flips both summary and
    # research self-consistency sampling together.
    accuracy_samples: Optional[int] = None
