// ── Market ──
export interface MarketIndex {
  symbol: string;
  name: string;
  price: number;
  change: number;
  change_pct: number;
  open: number | null;
  high: number | null;
  low: number | null;
  previous_close: number | null;
  sparkline: number[];
}

export interface MarketOverview {
  indices: MarketIndex[];
  updated_at: string;
}

// ── Portfolio ──
export interface PortfolioHolding {
  id: number;
  ticker: string;
  name: string | null;
  quantity: number;
  avg_cost: number;
  asset_type: string;
  currency: string;
  sector: string | null;
  notes: string | null;
  added_at: string | null;
  current_price: number | null;
  market_value: number | null;
  unrealized_pnl: number | null;
  unrealized_pnl_pct: number | null;
  latest_score: number | null;
  latest_recommendation: string | null;
}

export interface PortfolioCreate {
  ticker: string;
  name?: string;
  quantity: number;
  avg_cost: number;
  asset_type?: string;
  currency?: string;
  sector?: string;
  notes?: string;
}

export interface PortfolioUpdate {
  quantity?: number;
  avg_cost?: number;
  name?: string;
  currency?: string;
  sector?: string;
  notes?: string;
}

// ── Technical / Market Analysis ──
export interface TechnicalSignal {
  indicator: string;
  value: number;
  signal: string;
  description: string;
}

export interface MarketAnalysis {
  ticker: string;
  current_price: number;
  price_change_pct: number;
  volume: number;
  avg_volume: number;
  fifty_two_week_high: number;
  fifty_two_week_low: number;
  sma_50: number | null;
  sma_200: number | null;
  rsi_14: number | null;
  macd_value: number | null;
  macd_signal: number | null;
  macd_histogram: number | null;
  bollinger_upper: number | null;
  bollinger_middle: number | null;
  bollinger_lower: number | null;
  support_levels: number[];
  resistance_levels: number[];
  signals: TechnicalSignal[];
  trend: string;
  trend_strength: string;
  detailed_analysis: string;
  summary: string;
}

// ── News ──
export interface NewsArticle {
  title: string;
  source: string;
  url: string;
  published: string | null;
  sentiment: string | null;
}

export interface NewsAnalysis {
  ticker: string;
  articles: NewsArticle[];
  overall_sentiment: number;
  sentiment_label: string;
  key_themes: string[];
  notable_events: string[];
  summary: string;
}

// ── Social ──
export interface RedditPost {
  title: string;
  subreddit: string;
  score: number;
  num_comments: number;
  url: string;
  sentiment: string | null;
}

export interface SocialAnalysis {
  ticker: string;
  total_mentions: number;
  posts: RedditPost[];
  sentiment_score: number;
  sentiment_label: string;
  trending_topics: string[];
  notable_posts: string[];
  summary: string;
}

// ── Presidential Sentiment ──
export interface PresidentialPost {
  title: string;
  source: string;
  url: string;
  published: string | null;
}

export interface PresidentialSentiment {
  ticker: string;
  total_posts: number;
  posts: PresidentialPost[];
  sentiment_score: number;
  sentiment_label: string;
  market_impact: string;
  key_topics: string[];
  tariff_mentions: string[];
  sector_impacts: string[];
  summary: string;
}

// ── Fundamentals ──
export interface MacroIndicator {
  name: string;
  value: number;
  previous: number | null;
  change: number | null;
  date: string;
  assessment: string;
}

export interface FundamentalsAnalysis {
  ticker: string;
  pe_ratio: number | null;
  forward_pe: number | null;
  pb_ratio: number | null;
  ps_ratio: number | null;
  peg_ratio: number | null;
  roe: number | null;
  profit_margin: number | null;
  operating_margin: number | null;
  debt_to_equity: number | null;
  current_ratio: number | null;
  revenue_growth: number | null;
  earnings_growth: number | null;
  eps: number | null;
  dividend_yield: number | null;
  market_cap: number | null;
  beta: number | null;
  macro_indicators: MacroIndicator[];
  next_fomc_date: string | null;
  fed_funds_rate: number | null;
  // Financials (from yfinance earnings data)
  revenue: number | null;
  gross_profit: number | null;
  operating_income: number | null;
  net_income: number | null;
  ebitda: number | null;
  free_cash_flow: number | null;
  operating_cash_flow: number | null;
  total_debt: number | null;
  cash_and_equivalents: number | null;
  quarter_date: string | null;
  // Company info
  company_name: string | null;
  sector: string | null;
  industry: string | null;
  next_earnings_date: string | null;
  valuation_assessment: string;
  macro_assessment: string;
  summary: string;
}

// ── Earnings IC Memo ──
export interface MemoPoint {
  point_number: number;
  title: string;
  what_happened: string;
  why_it_matters: string;
  evidence: string;
  model_impact: string;
}

export interface EarningsMetric {
  metric_name: string;
  reported: string | null;
  prior_year: string | null;
  change_pct: string | null;
}

export interface SECFiling {
  form_type: string;
  filing_date: string;
  url: string;
  description: string;
}

export interface EarningsAnalysis {
  ticker: string;
  quarter_date: string;
  company_name: string;
  sector: string;
  industry: string;
  memo_points: MemoPoint[];
  metrics_table: EarningsMetric[];
  bull_arguments: string[];
  bear_arguments: string[];
  key_risks: string[];
  catalysts_90d: string[];
  catalysts_12m: string[];
  diligence_questions: string[];
  investment_thesis: string;
  thesis_recommendation: string;
  entry_price: number | null;
  recent_filings: SECFiling[];
  revenue: number | null;
  gross_profit: number | null;
  operating_income: number | null;
  net_income: number | null;
  ebitda: number | null;
  free_cash_flow: number | null;
  operating_cash_flow: number | null;
  total_debt: number | null;
  cash_and_equivalents: number | null;
  next_earnings_date: string | null;
  summary: string;
}

// ── Debate ──
export interface DebateThesis {
  ticker: string;
  position: string;
  thesis_statement: string;
  arguments: string[];
  catalysts: string[];
  risks: string[];
  rebuttal: string;
  derived_target: number | null;
  derivation: string;
  timeframe: string;
  confidence: number;
  summary: string;
}

// ── Research ──
export interface ResearchOutput {
  ticker: string;
  long_probability: number;
  short_probability: number;
  confidence: number;
  recommendation: string;
  key_factors: string[];
  data_cross_references: string[];
  risk_level: string;
  summary: string;
}

// ── Trader ──
export interface TradeScenario {
  holding_period: string;
  entry_price: number;
  target_price: number;
  stop_loss: number;
  expected_return_pct: number;
  expected_return_dollar: number;
  fees_estimate: number;
  tax_estimate: number;
  net_return: number;
  risk_reward_ratio: number;
  probability_of_profit: number;
}

export interface TraderOutput {
  ticker: string;
  current_price: number;
  scenarios: TradeScenario[];
  best_scenario: string | null;
  upcoming_catalysts: string[];
  summary: string;
}

// ── Strategy ──
export interface StrategyOutput {
  ticker: string;
  aggressive_stop_loss: number;
  aggressive_target: number;
  aggressive_position_pct: number;
  aggressive_rationale: string;
  conservative_stop_loss: number;
  conservative_target: number;
  conservative_position_pct: number;
  conservative_rationale: string;
  recommended_stop_loss: number;
  recommended_target: number;
  recommended_position_pct: number;
  risk_reward_ratio: number;
  summary: string;
}

// ── Action Plan ──
export interface ActionStep {
  phase: string;
  trigger: string;
  action: string;
  position_pct: number;
}

// ── Final Report ──
export interface FinalReport {
  ticker: string;
  generated_at: string;
  overall_score: number;
  momentum_score: number;
  value_score: number;
  quality_score: number;
  recommendation: string;
  buy_probability: number;
  sell_probability: number;
  confidence: number;
  current_price: number;
  target_price: number;
  stop_loss: number;
  holding_period: string | null;
  portfolio_qty: number | null;
  portfolio_avg_cost: number | null;
  unrealized_pnl: number | null;
  unrealized_pnl_pct: number | null;
  action_plan: ActionStep[];
  action_summary: string;
  investment_thesis: string | null;
  market_analysis: MarketAnalysis | null;
  news_analysis: NewsAnalysis | null;
  social_analysis: SocialAnalysis | null;
  fundamentals_analysis: FundamentalsAnalysis | null;
  earnings_analysis: EarningsAnalysis | null;
  presidential_sentiment: PresidentialSentiment | null;
  bull_thesis: DebateThesis | null;
  bear_thesis: DebateThesis | null;
  research: ResearchOutput | null;
  trader: TraderOutput | null;
  strategy: StrategyOutput | null;
  quality_flags: string[];
  convergence_notes: string[];
  divergence_notes: string[];
  conviction_label?: "low" | "medium" | "high";
  uncertainty_pct?: number;
  // ── Round 12: Red team adversarial finding ──
  red_team_finding?: string | null;
  red_team_severity?: "low" | "med" | "high" | null;
  red_team_evidence?: string | null;
  // ── Round 13: Factor decomposition (z-scores vs peers) ──
  factor_quality?: number | null;
  factor_value?: number | null;
  factor_momentum?: number | null;
  factor_low_vol?: number | null;
  factor_composite?: number | null;
  // ── Round 14: Cross-asset stress signal ──
  cross_asset_regime?: "risk_on" | "neutral" | "caution" | "stress" | null;
  cross_asset_stress_score?: number | null;
  cross_asset_hy_oas?: number | null;
  cross_asset_summary?: string | null;
  // ── Round 15: Thesis quality judge (rubric grade) ──
  thesis_quality_score?: number | null;
  thesis_specificity?: number | null;
  thesis_falsifiability?: number | null;
  thesis_evidence?: number | null;
  thesis_consistency?: number | null;
  thesis_weakest_link?: string | null;
  thesis_improvement?: string | null;
}

// ── Round 16: Portfolio risk view (GET /api/portfolio/risk) ──
export interface RedundantPair {
  pair: [string, string];
  rho: number;
}

export interface PortfolioRisk {
  total_value: number;
  position_count: number;
  portfolio_beta: number | null;
  sector_weights: Record<string, number>;
  sector_gaps_vs_spy: Record<string, number>;
  concentration_flags: string[];
  redundant_pairs: RedundantPair[];
  var_95_1d_pct: number | null;
  var_95_1d_usd: number | null;
  flags: string[];
  summary: string;
}

// ── Round 11: Observability dashboard ──
export interface AgentMetrics {
  calls: number;
  success_rate: number;
  error_count: number;
  p50_ms: number;
  p95_ms: number;
  mean_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cost_usd: number;
}

export interface ObservabilityPhases {
  window_seconds: number;
  total_calls: number;
  total_cost_usd: number;
  by_agent: Record<string, AgentMetrics>;
  by_model: Record<string, AgentMetrics>;
}

export interface ObservabilityCall {
  ts: number;
  agent: string;
  model: string;
  prompt_tokens: number;
  completion_tokens: number;
  latency_ms: number;
  success: boolean;
  error_type: string | null;
  cost_usd: number;
}

// ── Analysis Run ──
export interface AnalysisRun {
  id: number;
  ticker: string;
  status: string;
  current_phase: number;
  overall_score: number | null;
  recommendation: string | null;
  buy_probability: number | null;
  confidence: number | null;
  target_price: number | null;
  stop_loss: number | null;
  model_used: string | null;
  final_report: FinalReport | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface AnalysisTrigger {
  run_id: number;
  ticker: string;
  status: string;
  message: string;
}

// ── Settings ──
export interface AppSettings {
  llm_provider: string;
  llm_model: string;
  llm_base_url: string;
  alpha_vantage_key_set: boolean;
  fred_api_key_set: boolean;
  reddit_configured: boolean;
  scheduler_enabled: boolean;
  scheduler_interval_hours: number;
  scheduler_market_hours_only: boolean;
  ibkr_mode: string;
  ibkr_port: number;
  accuracy_samples: number;
}
