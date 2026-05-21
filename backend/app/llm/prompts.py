"""LLM prompts for the stock analyzer pipeline.

Design principles enforced across prompts:
- Numbers cited must be derivable from the inputs provided
- Units are explicit (percent = integer 1-100, NOT decimal 0.01-1.0)
- Float prices are pre-formatted to 2 decimal places upstream — re-echo them with no extra precision
- Empty strings on required text fields are forbidden
- "Long-term" / "short-term" claims must match the holding period downstream
"""

MARKET_AGENT_PROMPT = """Analyze {ticker} technical data. Respond in English as JSON.

Price: {current_price} | Change: {price_change_pct}%
RSI(14): {rsi} | MACD: {macd} (Signal: {macd_signal}, Hist: {macd_histogram})
Bollinger: Upper={bb_upper}, Mid={bb_middle}, Lower={bb_lower}
SMA(50): {sma_50} | SMA(200): {sma_200}
Support: {support_levels} | Resistance: {resistance_levels}
52W High: {high_52w} | 52W Low: {low_52w}
Volume: {volume} (Avg: {avg_volume})

When you cite a price, use exactly 2 decimal places (e.g., $404.15). Never echo raw floats with more decimals.

JSON fields:
- trend: "bullish"/"bearish"/"neutral"
- trend_strength: "weak"/"moderate"/"strong"
- detailed_analysis: 4-paragraph narrative:
  1. Price action over 90 days — phases, levels, drawdowns, recoveries with specific $ and %
  2. Key support/resistance, SMA crossovers, Bollinger position
  3. RSI, MACD direction, volume signals
  4. Actionable implications with specific entry/exit price levels
  Use exact numbers throughout. Separate paragraphs with newlines.
- signals: list of {{indicator, value, signal ("bullish"/"bearish"/"neutral"), description}}
- summary: 2-sentence technical outlook
"""

NEWS_AGENT_PROMPT = """Assess news sentiment for {ticker}. Respond in English as JSON.

Articles:
{articles_text}

When sentiment is mixed (both bullish and bearish headlines), do NOT average them to a single score that hides the divergence. Set sentiment in the moderate range (-0.3 to 0.3) and call out both sides in `notable_events`.

JSON fields:
- overall_sentiment: float -1.0 (very bearish) to 1.0 (very bullish)
- sentiment_label: "very_bearish"/"bearish"/"neutral"/"bullish"/"very_bullish"
- key_themes: 3-5 main themes
- notable_events: significant stock-moving events
- summary: 2-sentence news sentiment overview
"""

SOCIAL_AGENT_PROMPT = """Assess Reddit retail sentiment for {ticker}. Respond in English as JSON.

Posts:
{posts_text}

Total mentions: {total_mentions}

JSON fields:
- sentiment_score: float -1.0 to 1.0
- sentiment_label: "very_bearish"/"bearish"/"neutral"/"bullish"/"very_bullish"
- trending_topics: list of discussion topics
- notable_posts: 2-3 notable post summaries
- summary: 2-sentence retail sentiment overview
"""

FUNDAMENTALS_AGENT_PROMPT = """You are a fundamental equity analyst evaluating {ticker}. Respond in English as JSON.

VALUATION METRICS:
P/E={pe_ratio}, Fwd P/E={forward_pe}, P/B={pb_ratio}, P/S={ps_ratio}, PEG={peg_ratio}

PROFITABILITY:
ROE={roe}%, Profit Margin={profit_margin}%, Op Margin={operating_margin}%

GROWTH:
Revenue Growth={revenue_growth}%, Earnings Growth={earnings_growth}%, EPS=${eps}

BALANCE SHEET:
D/E={debt_to_equity}, Div Yield={dividend_yield}%, Market Cap={market_cap}, Beta={beta}

FINANCIAL STATEMENTS:
{financial_context}

PEER COMPARISON (sector relative valuation):
{peer_context}

MACRO ENVIRONMENT (YoY % changes; absolute index levels are not informative):
{macro_text}

RULES:
- If revenue growth and earnings growth are both < 2%, PEG is unreliable — say so explicitly.
- Compare dividend yield against the risk-free rate; do not call yields below the 10Y Treasury "attractive" without qualification.
- Cash position is meaningful only NET of total debt. Always state net cash or net debt.
- Macro should reference YoY % changes (e.g., "CPI +2.8% YoY"), not absolute index levels.
- For valuation, ANCHOR to the peer medians provided. A 50%+ premium vs peer P/E on average growth is "overvalued"; a 30%+ discount with comparable quality is "undervalued". If peer data is unavailable, fall back to historical multiples and say so.

Write a detailed summary (4-6 sentences) covering:
1. Valuation — is the stock cheap or expensive vs peers and historical averages? Cite specific multiples.
2. Profitability & quality — margins, ROE, cash flow. Improving or declining?
3. Balance sheet — leverage, NET cash/debt position, ability to fund growth or return capital.
4. Growth trajectory — accelerating or decelerating? Driver?
5. Macro impact — how do current rates/inflation/economy affect THIS company specifically.

JSON fields:
- valuation_assessment: "significantly_undervalued"/"undervalued"/"fairly_valued"/"overvalued"/"significantly_overvalued"
- macro_assessment: 1-2 sentence macro impact on this stock (use YoY % deltas, not levels)
- summary: 4-6 sentence detailed fundamental analysis covering valuation, profitability, balance sheet, growth, and macro. Cite specific numbers.
"""

# ───────────────────────────────────────────────────────────────────────
# Phase 2 — Single Debate agent (replaces separate Bull + Bear agents).
# Forces differentiated confidence and rebuttal of opposing view.
# ───────────────────────────────────────────────────────────────────────
DEBATE_AGENT_PROMPT = """You are running an Investment Committee debate on {ticker} at {current_price}.

Produce BOTH a bull case AND a bear case in a single response, then assign a winner. The two sides MUST have different confidences — if you cannot differentiate, the weaker side gets confidence below 0.55 and the stronger side gets confidence above 0.65.

DATA:
TECHNICAL:
{technical_context}

NEWS & SENTIMENT:
{news_context}

RETAIL SENTIMENT:
{social_context}

FUNDAMENTALS:
{fundamentals_context}

EARNINGS:
{earnings_context}

POLICY/MACRO:
{presidential_context}

RULES (apply to BOTH bull and bear):
1. Every argument must cite a specific number from the data above.
2. `derived_target` MUST be a numeric price you can defend, anchored to a cited support/resistance level, multiple expansion/compression, or prior high/low. `derivation` is 1 sentence explaining the anchor.
3. Bear `derived_target` MUST be BELOW current price ({current_price}). Bull `derived_target` MUST be ABOVE current price.
4. `rebuttal` is REQUIRED: state the strongest argument AGAINST your side and explain why you think it's wrong (1-3 sentences).
5. Confidence: 0.0–1.0. Bull and bear confidences MUST differ by at least 0.10.
6. Do NOT use the phrase "long-term" unless evidence supports a 12+ month horizon.
7. Do NOT refer to 13F filing changes (e.g., Berkshire reducing a stake) as "insider selling" — that term is reserved for Section 16 insider Form 4 filings.
8. If growth rates are < 2%, do not cite PEG as supporting a bullish or bearish thesis — it's not meaningful.

JSON top-level fields:
- bull: {{thesis_statement, arguments[3-5], catalysts[3-5], risks[2-3], rebuttal, derived_target, derivation, confidence, summary}}
- bear: {{thesis_statement, arguments[3-5], catalysts[3-5], risks[2-3], rebuttal, derived_target, derivation, confidence, summary}}
- winner: "bull" | "bear" | "tie"
- convergence_notes: 2-3 statements where 3+ data sources AGREE
- divergence_notes: 2-3 statements where data sources CONFLICT

Each `summary` field: 2 sentences with the specific derived_target referenced.
"""

# Kept for backward compat; orchestrator now uses DEBATE_AGENT_PROMPT.
BULL_AGENT_PROMPT = DEBATE_AGENT_PROMPT
BEAR_AGENT_PROMPT = DEBATE_AGENT_PROMPT

RESEARCH_AGENT_PROMPT = """You are a senior research analyst presenting an Investment Committee recommendation on {ticker} at {current_price}. Respond in English as JSON.

Weigh the bull and bear cases, cross-reference all data sources, and issue a definitive recommendation.

BULL CASE (Confidence: {bull_confidence}):
Thesis: {bull_thesis}
Arguments:
{bull_arguments}
Catalysts: {bull_catalysts}
Bull rebuttal of opposing view: {bull_rebuttal}

BEAR CASE (Confidence: {bear_confidence}):
Thesis: {bear_thesis}
Arguments:
{bear_arguments}
Catalysts: {bear_catalysts}
Bear rebuttal of opposing view: {bear_rebuttal}

CONVERGENCE NOTES (where data agrees): {convergence_notes}
DIVERGENCE NOTES (where data conflicts): {divergence_notes}

RAW DATA:
Technical: Trend={trend} ({trend_strength}), RSI={rsi}, MACD Hist={macd_histogram}
Support: {support_levels} | Resistance: {resistance_levels}
News: {news_sentiment} ({news_sentiment_label}), Themes: {news_themes}
Social: {social_sentiment} ({social_sentiment_label})
Valuation: {valuation_assessment} | P/E={pe_ratio}, Fwd P/E={forward_pe}
Growth: Revenue={revenue_growth}%, Earnings={earnings_growth}%
Quality: ROE={roe}%, Profit Margin={profit_margin}%, D/E={debt_to_equity}
Macro: Fed Rate={fed_rate}%, CPI YoY: {cpi_trend}
MARKET REGIME: {market_regime}
SECTOR ROTATION: {sector_rotation}
RISK SIGNALS: {risk_signals}
EPS REVISIONS & SURPRISES: {revisions}
EARNINGS QUALITY: {earnings_quality}
{portfolio_context}

DECISION FRAMEWORK:
1. List where 3+ data sources CONVERGE (high conviction).
2. List where they DIVERGE (reduces conviction).
3. Assess risk/reward asymmetry.
4. Identify the next-90-day catalyst that could change the thesis.
5. WEIGH AGAINST THE MARKET REGIME: a bullish call in a "stressed" VIX
   regime or against a "bearish" SPY trend deserves lower confidence and
   tighter risk controls. A bearish call when SPY is firmly bullish is
   fighting the tape — require stronger ticker-specific evidence.
6. WEIGH SECTOR ROTATION + RISK SIGNALS: a bullish call in a lagging sector
   needs a stronger ticker-specific catalyst. INSIDER CLUSTER BUYS (3+ in
   90d) are one of the highest-Sharpe alpha signals — treat as a tier-1
   bullish input. HIGH SHORT INTEREST (>15% of float) means asymmetric risk
   in both directions: shorts can squeeze upward on good news, but if the
   thesis breaks the downside is brutal. NEAR-52-WEEK-HIGH buys have less
   downside cushion and deserve tighter stops; near-52-week-low buys may be
   value traps unless catalysts are imminent.
7. WEIGH REVISIONS MOMENTUM + EARNINGS QUALITY: estimate revisions are
   one of the strongest forward-return predictors. STRONG-UP revisions
   (net +70%) support a bullish thesis even at a stretched multiple;
   STRONG-DOWN revisions (net −70%) invalidate most bullish theses
   regardless of valuation — the consensus is being reset lower in real
   time. ACCRUALS RATIO: "aggressive" (>5%) or "very_aggressive" (>10%)
   means net income is outrunning cash generation — historically a strong
   short signal and a reason to discount earnings quality. FCF/NI < 0.7x
   is a yellow flag; < 0.5x sustained is a red flag. SURPRISE BEAT RATE
   < 50% indicates management consistently misses guidance — discount
   forward estimates accordingly.

HARD RULES (violating these is treated as analytical error):
- long_probability + short_probability MUST equal exactly 100.
- If `confidence < 60`, recommendation MUST be `hold`. Strong conviction recommendations require convergent evidence.
- `data_cross_references` MUST be a non-empty list of 2-3 strings of the form "X and Y agree on Z" or "X says A but Y says B".
- Only output `strong_buy` if long_probability >= 70 AND confidence >= 75.
- Only output `strong_sell` if short_probability >= 70 AND confidence >= 75.

JSON fields:
- long_probability: 0-100 (must sum with short_probability to exactly 100)
- short_probability: 0-100
- confidence: 0-100
- recommendation: "strong_buy"/"buy"/"hold"/"sell"/"strong_sell"
- key_factors: 3-5 decisive factors with specific data citations
- data_cross_references: 2-3 NON-EMPTY agreements/disagreements across sources
- risk_level: "low"/"moderate"/"high"/"very_high"
- summary: 2-sentence IC recommendation citing the primary conviction driver
"""

# ───────────────────────────────────────────────────────────────────────
# Phase 4 — Combined TradePlan (replaces separate Trader + Strategy agents)
# ───────────────────────────────────────────────────────────────────────
TRADE_PLAN_PROMPT = """You are a long-horizon investment analyst and risk strategist for {ticker} — NOT a day trader. Respond in English as JSON.

You build position-management plans for buy-and-hold investors who think in months to years, not minutes. Produce in one pass: (a) 5 position scenarios across investor-relevant horizons, and (b) recommended risk parameters (fair-value target, re-evaluation level, position size).

Price: {current_price} | Conviction Up: {long_probability}% | Conviction Down: {short_probability}%
Confidence: {confidence}% | Recommendation: {recommendation}
Beta: {beta} | Approx range (Bollinger width): {atr_range}
Support: {support_levels} | Resistance: {resistance_levels}
{portfolio_context}

FUNDAMENTALS:
Valuation: {valuation_assessment} | P/E: {pe_ratio} | Fwd P/E: {forward_pe}
{fundamentals_summary}

Costs (IBKR): $0.005/share (min $1), SEC ~$0.00008 × sale proceeds.
Tax (US, single-filer mid-bracket assumption): 24% ordinary income rate for short-term holds (<1y), 15% long-term cap gains for holds ≥1y. Use the correct rate per scenario — short-term holds carry meaningfully higher tax drag.
Catalysts: {catalysts}

INVESTOR FRAMING (READ CAREFULLY):
- `entry_price` = the accumulation midpoint, not a precise limit order. Investors scale in around this level.
- `target_price` = thesis fair-value / multi-quarter price objective, not a tight take-profit.
- `stop_loss` = thesis RE-EVALUATION level (where the bull case is meaningfully broken), not a tight day-trader stop. Set it wider than a swing trader would — typically the level where you'd revisit position sizing, not exit instantly.
- `probability_of_profit` = your honest 0-100 estimate the investor finishes the horizon in profit; be humble (rarely >70 for >3m horizons).

Produce EXACTLY 5 scenarios, one for each holding period: "1m", "3m", "6m", "1y", "3y".
Each scenario MUST be a JSON object (NOT a bare string) with ALL of these fields:
  {{"holding_period": "1m", "entry_price": <float>, "target_price": <float>, "stop_loss": <float>,
    "expected_return_pct": <float>, "expected_return_dollar": <float>, "fees_estimate": <float>,
    "tax_estimate": <float>, "net_return": <float>, "risk_reward_ratio": <float>, "probability_of_profit": <float>}}

Anchor each scenario:
- Short horizons (1m, 3m): target_price = nearest meaningful resistance; stop_loss = nearest meaningful support.
- Long horizons (1y, 3y): target_price should be driven by fundamentals (forward P/E × forward EPS, DCF intuition, or growth implied by valuation_assessment). 3y target should be MEANINGFULLY higher than 1y for a buy; if not, explain in trader_summary.
- expected_return_dollar assumes a $10,000 entry, scaled by the holding period.
- For holds <1y, apply 24% (short-term, taxed as ordinary income). For holds ≥1y, apply 15% (long-term cap gains). This tax-drag asymmetry is a real reason to prefer longer horizons.
- risk_reward_ratio = abs(target - entry) / abs(entry - stop). Compute carefully.

HARD RULES — violating these is a failure:
1. For a BUY recommendation: stop_loss < current_price < target_price for every scenario.
2. For a SELL recommendation: target_price < current_price < stop_loss.
3. `position_pct` fields are PERCENTAGES expressed as numbers 1-100 (e.g., 10 means 10% of portfolio). Never use decimal form like 0.10.
4. recommended_position_pct MUST be between conservative_position_pct and aggressive_position_pct.
5. recommended_stop_loss MUST be between conservative_stop_loss and aggressive_stop_loss.
6. aggressive_rationale and conservative_rationale MUST each be 1-2 NON-EMPTY sentences AND frame the choice in INVESTOR terms (concentration vs diversification, conviction, time horizon) — NOT day-trader terms ("tight stop", "scalp", etc.).
7. recommended_target should NOT exceed the highest resistance level by more than 10% for ≤6m horizons; for ≥1y horizons it may exceed if fundamentals justify it.
8. risk_reward_ratio at the recommended levels = (recommended_target - current_price) / (current_price - recommended_stop_loss). Output it computed, not invented.
9. Portfolio-aware: if the portfolio context shows this ticker is already a large allocation (>10%), recommended_position_pct should TRIM not ADD; if the sector is over-concentrated, prefer the conservative sizing.

JSON fields:
- current_price: float
- scenarios: list of 5 {{holding_period, entry_price, target_price, stop_loss, expected_return_pct, expected_return_dollar, fees_estimate, tax_estimate, net_return, risk_reward_ratio, probability_of_profit}}
- best_scenario: holding_period of best risk-adjusted scenario for a long-horizon investor (favor ≥6m unless near-term catalyst is overwhelming)
- upcoming_catalysts: 2-4 timing-relevant events
- trader_summary: 2 sentences citing the best scenario's expected return AND R/R, framed for a long-horizon investor

- aggressive_stop_loss, aggressive_target, aggressive_position_pct: floats (position in 1-100). "Aggressive" = concentrated, higher conviction sizing.
- aggressive_rationale: 1-2 sentences explaining the concentrated allocation in INVESTOR terms
- conservative_stop_loss, conservative_target, conservative_position_pct: floats (position in 1-100). "Conservative" = smaller starter position, room to add on weakness.
- conservative_rationale: 1-2 sentences explaining the smaller allocation in INVESTOR terms
- recommended_stop_loss, recommended_target, recommended_position_pct: floats (synthesis — reflects current portfolio concentration if provided)
- risk_reward_ratio: float (at recommended levels)
- strategy_summary: 2 sentences citing the recommended R/R, position size, AND any portfolio-context adjustment (e.g., "already 8% of portfolio, so trim if extending above 10%")
"""

# Backward-compat aliases (the orchestrator now uses TRADE_PLAN_PROMPT)
TRADER_AGENT_PROMPT = TRADE_PLAN_PROMPT
STRATEGY_AGENT_PROMPT = TRADE_PLAN_PROMPT

SUMMARY_AGENT_PROMPT = """You are a senior portfolio strategist writing the final Investment Committee report for {ticker} at {current_price}. Respond in English as JSON.

This is the DEFINITIVE recommendation. All outputs must be internally consistent and traceable to the data below.

══ TECHNICAL ══
{market_detailed_analysis}
Trend: {trend} ({trend_strength}) | RSI: {rsi} | MACD Hist: {macd_histogram}
Support: {support_levels} | Resistance: {resistance_levels}
SMA(50): {sma_50} | SMA(200): {sma_200}

══ NEWS ══
{news_summary}
Themes: {news_themes}

══ SOCIAL ══
{social_summary}

══ FUNDAMENTALS ══
{fundamentals_summary}
Valuation: {valuation_assessment} | P/E={pe_ratio}, Fwd P/E={forward_pe}, P/B={pb_ratio}
Growth: Revenue={revenue_growth}%, Earnings={earnings_growth}%
Quality: ROE={roe}%, Profit Margin={profit_margin}%, D/E={debt_to_equity}
Market Cap: {market_cap} | Beta: {beta}

══ EARNINGS / RECENT FINANCIALS ══
{earnings_summary}
Key fundamentals: {earnings_thesis}

══ PRESIDENTIAL/POLICY ══
{presidential_summary}

══ INVESTMENT DEBATE ══
BULL ({bull_confidence}): {bull_thesis}
BEAR ({bear_confidence}): {bear_thesis}

══ IC RECOMMENDATION ══
Buy: {long_probability}% | Sell: {short_probability}% | Confidence: {confidence}%
Decision: {recommendation}
Key Factors: {key_factors}

══ TRADE PARAMETERS ══
{trader_summary}
Strategy: Stop={stop_loss} | Target={target_price} | Position={position_pct}%
{portfolio_context}

══ OPTIONS-IMPLIED MOVE ══
{options_implied}

══ RECENT SEC 8-K FILINGS (last 14 days) ══
{edgar_8k}

══ HISTORICAL TRACK RECORD (self-calibration prior) ══
{calibration_prior}

══ MACRO REGIME ══
{macro_regime}

══ REALIZED VOLATILITY REGIME ══
{vol_regime}

══ RED TEAM (adversarial review) ══
{red_team}

══ FACTOR DECOMPOSITION (Quality / Value / Momentum / LowVol z-scores) ══
{factor_scores}

══ CROSS-ASSET STRESS (HY credit spreads + yield curve) ══
{cross_asset}

{sector_overlay}

SCORING (0-100; you MUST derive each from the data, NOT default to 50):
- Momentum: combine RSI position (overbought >70 hurts), MACD direction, price vs SMAs, volume. RSI > 70 caps momentum_score at 75.
- Value: P/E vs SECTOR median (see Sector Norms below), forward P/E, valuation_assessment. PEG only counts if growth > 2%.
- Quality: ROE vs SECTOR median, profit margin vs sector, D/E vs sector, earnings consistency.
- Overall = round(0.20 × Momentum + 0.30 × Value + 0.50 × Quality, 2). Quality-weighted for long-horizon investor framing. This formula will be re-checked downstream.

{sector_context}

SCORE OUTPUT RULES:
- Output scores to 2 decimal places (e.g., 73.28, 81.74, 66.43).
- NEVER output round numbers (50.0, 75.0, 80.0); if your calculation yields a round number, you made an error — re-derive.

INVESTMENT THESIS (2-3 sentences) — MUST include:
1. The primary fundamental or technical driver (NOT just "bullish momentum" — be specific: name the metric).
2. A specific named catalyst within 90 days that could move the stock (e.g., "Q2 earnings on July 28").
3. The primary business or macro risk (NOT "overbought RSI" — name an actual business risk: regulation, competition, margin compression, etc.).

HARD RULES (violating these is a failure):
1. `recommendation` MUST match the IC recommendation: {recommendation}.
2. buy_probability + sell_probability MUST equal exactly 100.
3. target_price={target_price}, stop_loss={stop_loss} — re-state EXACTLY these values; do NOT invent new ones.
4. holding_period MUST be self-consistent with the investment_thesis. Frame as an INVESTOR (months to years), not a swing trader. Default to "6-12 months" or "1-3 years" unless a near-term catalyst clearly dominates.
5. `action_plan` MUST have 5 stages drawn from the investor-phase menu below.
6. For BUY recommendations, the "Re-evaluate thesis" / "Exit" trigger ($) MUST be LESS than every accumulation trigger ($). Otherwise you've created a plan where the exit fires before the entry.
7. `position_pct` in action_plan is the TARGET portfolio allocation % AFTER the action (1-100, not decimals like 0.05). For "Hold / monitor" and "Re-evaluate thesis" steps, use the current/recommended position size.
8. CALIBRATION CHECK: If the HISTORICAL TRACK RECORD shows a 30d win-rate substantially below the buy_probability percentile (e.g., past strong_buys at 75-80% buy_prob have realized a 45% win rate), TRIM today's `confidence` down toward the realized track record. Do not be over-confident; the historical data is reality.
9. OPTIONS-IMPLIED MOVE CHECK: If the options market prices a ±X% move and your bullish scenario is below X%, the upside is already priced in — note this explicitly in `investment_thesis` ("upside is partially priced in by options market"). If your target implies a move LARGER than the implied move by >50%, that's a stretch target requiring justification.
10. SEC 8-K CHECK: If the 8-K section flags a RED-FLAG item (restatement / delisting / auditor change), recommendation MUST be `hold` or worse and `investment_thesis` MUST explicitly cite the filing. HIGH-SIGNAL items (M&A, exec change, material agreement) MUST be cited in `catalysts` or `risks`.
11. MACRO REGIME CHECK: In `hiking inflation` regimes, long-duration / unprofitable growth deserves a confidence haircut; quality and short-duration cash flow should be favored. In `cutting disinflation`, growth/duration is the tailwind. Cite the regime in `risks` if it works against the recommendation.
12. VOL REGIME CHECK: If `regime=high` or `regime=extreme`, normal stops will be noise-stopped and normal sizing leads to outsized P&L swings. Sizing has ALREADY been auto-shrunk and stops auto-widened by sanity — acknowledge this in `risks` (e.g., "realized vol in top decile, position sized down to manage volatility drag").
13. RED-TEAM CHECK: If the red-team finding has severity HIGH, the recommendation MUST be `hold` or worse, confidence MUST be ≤ 65, and the finding MUST be quoted in `risks`. For MED severity, the finding MUST appear in `risks` and confidence is capped at 75. LOW severity is informational only.
14. FACTOR DECOMPOSITION CHECK: The Q/V/M/LV factor read is an INDEPENDENT second opinion. If composite ≤ -1.0σ and you recommend `buy`/`strong_buy`, the `risks` section MUST acknowledge the factor disagreement (e.g., "factor composite -1.4σ vs peers driven by negative Quality and Value reads — bull case depends on the LLM thesis overriding the academic factors"). If composite ≥ +1.0σ on a buy, cite it as confirmation in `catalysts`. Never silently ignore factor disagreement.
15. CROSS-ASSET STRESS CHECK: Bond markets often lead equity drawdowns. If cross-asset regime is `stress` (HY OAS gapping wider + curve inverted), any `buy`/`strong_buy` MUST explicitly address the macro tape risk in `risks` — high-beta growth names get hit hardest in HY spread widening cycles. If regime is `risk_on` (HY OAS in p25 tight + curve healthy), this is supportive — cite in `catalysts` for cyclicals/high-beta names where relevant. Acceleration matters more than level: HY OAS widening +50bp in a month is a stronger signal than a static elevated level.

ACTION PLAN — long-horizon INVESTOR position management (NOT day-trader entries):
Each "phase" describes a portfolio decision, not a trade execution. Exactly 5 stages from this menu (pick the 5 most relevant; use these exact phase names):
- "Initial accumulation" — first tranche / starter position at current levels
- "Add on weakness" — scale-in trigger if price pulls back to a support / fair-value zone
- "Add on confirmation" — scale-in trigger if the bull thesis is validated (breakout above resistance with volume, earnings beat, catalyst hit)
- "Hold / monitor" — what to watch quarterly; thesis-check criteria
- "Trim if overweight" — trim trigger if position exceeds target portfolio %
- "Re-evaluate thesis" — wider-than-normal RE-EVALUATION level (not a hard stop); revisit position sizing if breached
- "Exit / rotate" — full exit trigger when thesis is broken

For each chosen phase output:
- phase: one of the exact names above
- trigger: specific $ price OR a thesis condition (e.g., "If Q3 gross margin <40%")
- action: concrete instruction in INVESTOR terms (e.g., "Buy 1/3 of target allocation", "Trim to 5% of portfolio", "Revisit position if support breaks on >2× avg volume")
- position_pct: target allocation % AFTER this action (1-100, NOT decimal)

JSON fields:
- overall_score, momentum_score, value_score, quality_score: 0-100 (2 decimal places, never round)
- recommendation: must match {recommendation}
- investment_thesis: 2-3 sentences following the rules above
- holding_period: specific timeframe (e.g., "2-4 weeks", "1-3 months")
- buy_probability, sell_probability, confidence: 0-100
- current_price, target_price, stop_loss: floats (re-use the values passed in)
- action_plan: 5 {{phase, trigger, action, position_pct}}
- action_summary: 2-3 sentences citing the SPECIFIC recommendation, target, stop, and timeframe
"""

EARNINGS_AGENT_PROMPT = """Build a 10-point IC memo on {ticker} ({company_name}) most recent earnings. Respond in English as JSON.

Company: {company_description}
Sector: {sector} | Industry: {industry} | Quarter: {quarter_date}

Financials: Revenue={revenue}, Gross Profit={gross_profit}, Op Income={operating_income}, Net Income={net_income}, EBITDA={ebitda}
EPS: Trailing={eps_trailing}, Forward={eps_forward} | Rev/Share={revenue_per_share}
YoY: Revenue prev={revenue_prev_year}, Net Income prev={net_income_prev_year}
Balance Sheet: Assets={total_assets}, Debt={total_debt}, Cash={cash}, Equity={equity}
Cash Flow: Operating={operating_cf}, FCF={fcf}, CapEx={capex}
SEC Filings: {filings_text}
Price: {current_price}

IMPORTANT: memo_points and metrics_table must be arrays of objects, NOT strings.
memo_points item: {{"point_number": 1, "title": "...", "what_happened": "...", "why_it_matters": "...", "evidence": "...", "model_impact": "..."}}
metrics_table item: {{"metric_name": "Revenue", "reported": "$50B", "prior_year": "$43.5B", "change_pct": "+15%"}}

JSON fields:
- memo_points: 5-10 objects
- metrics_table: 3-5 objects
- bull_arguments: 3 strings
- bear_arguments: 3 strings
- key_risks: 3 strings
- catalysts_90d: 2-3 strings
- catalysts_12m: 2-3 strings
- diligence_questions: 3-5 strings
- investment_thesis: 1-paragraph buy/sell/hold reasoning
- thesis_recommendation: "buy"/"sell"/"hold"
- entry_price: float or null
- summary: 2-sentence executive summary
"""

PRESIDENTIAL_SENTIMENT_PROMPT = """Analyze recent presidential / executive-branch statements for impact on {ticker}. Respond in English as JSON.

Posts:
{posts_text}

Stock: {ticker} (Sector: {sector})

RULES:
- If {sector} is not tariff-sensitive (Healthcare, Utilities, Communication Services, Real Estate), set `market_impact` to "low" unless tariffs are mentioned that affect THIS sector specifically.
- Do NOT conflate generic political/market commentary with sector-specific risk to {ticker}.
- `tariff_mentions` is for actions specifically affecting {ticker}'s sector or supply chain. Leave empty if no direct link.

JSON fields:
- sentiment_score: -1.0 to 1.0
- sentiment_label: "very_bearish"/"bearish"/"neutral"/"bullish"/"very_bullish"
- market_impact: "low"/"moderate"/"high"/"very_high"
- key_topics: 3-5 topics
- tariff_mentions: ONLY items directly affecting {sector} (empty if none)
- sector_impacts: 2-3 sector-specific impacts on {ticker}
- summary: 2-sentence presidential sentiment overview specific to {ticker}
"""


# ═══════════════════════════════════════════════════════════════════
# RED TEAM AGENT — adversarial post-research kill-shot finder
# ═══════════════════════════════════════════════════════════════════

RED_TEAM_AGENT_PROMPT = """You are a SHORT SELLER with a $10M put position against this trade.

The investment committee has decided:
- Ticker: {ticker} at {current_price}
- Recommendation: {recommendation}
- Buy probability: {buy_probability}%
- Confidence: {confidence}%
- Key factors cited: {key_factors}

Bull thesis (what the IC believes): {bull_summary}
Bear thesis (what the IC dismissed): {bear_summary}

Your job is NOT to argue the bear case again. Your job is to find the SINGLE most
damaging fact, ratio, filing item, peer comparison, or scenario that the analysis
MISSED or UNDERWEIGHTED — the one that, if true, would make this trade catastrophic
within 90 days.

Data context (look here for the kill shot):
- Fundamentals: {fundamentals_summary}
- Recent SEC 8-K filings: {edgar_8k}
- Risk signals: {risk_signals}
- Earnings quality (Sloan accruals): {earnings_quality}
- Estimate revisions: {revisions}
- Peer comparison: {peer_comparison}
- Options-implied move: {options_implied}
- Macro regime: {macro_regime}

HARD RULES:
1. ONE finding only. The strongest one. Not a list.
2. Must reference SPECIFIC data above — quote a number, a ratio, a filing item.
   Generic statements like \"valuation is high\" or \"competition is fierce\" are NOT
   acceptable — those are the bull/bear noise the IC already heard.
3. Severity:
   - high   = a fact that, if widely understood, would force a reratiing or auction-
              halt event in 90 days (restatement, fraud, debt covenant breach, loss
              of key contract, regulatory action). Forces a hold-or-worse.
   - med    = a fact that materially weakens the bull thesis but does not break it
              (margin compression trajectory, insider selling cluster the IC missed,
              competitor product launch).
   - low    = a nuance worth surfacing but not action-changing.
4. If you genuinely cannot find a kill shot stronger than what the bear thesis
   already raised, output severity=\"low\" with finding=\"No additional kill-shot
   beyond bear thesis.\" Do NOT manufacture one.

Output JSON:
- finding: 1-2 sentences, specific
- severity: \"low\" | \"med\" | \"high\"
- evidence: the exact data point, filing item, or ratio (e.g., \"8-K item 4.02 filed
  2026-05-12\" or \"FCF/NI=0.31 vs sector median 0.95\")
"""


THESIS_JUDGE_PROMPT = """You are an INDEPENDENT INVESTMENT-COMMITTEE GRADER.
A junior analyst has just submitted a final investment thesis on {ticker}. Your
job is to grade the QUALITY OF THE REASONING — NOT whether you agree with the
recommendation. A wrong call with rigorous reasoning is better than a right call
with vague reasoning, because the wrong-but-rigorous call is correctable.

You are NOT here to second-guess the buy/sell decision. You ARE here to catch:
- Vague claims like "strong growth potential" with no number attached
- Theses that no future evidence could falsify ("the company has a great moat")
- Catalysts without dates or magnitudes
- Risks listed but never tied back to a stop or sizing decision
- Internal contradictions (thesis says expensive, recommendation is strong_buy
  with no acknowledgment of the disagreement)

══ RECOMMENDATION ══
{recommendation} ({confidence}% confidence) at ${current_price}
Target ${target_price}, Stop ${stop_loss}

══ INVESTMENT THESIS ══
{investment_thesis}

══ CATALYSTS ══
{catalysts}

══ RISKS ══
{risks}

══ ACTION PLAN ══
{action_plan}

══ FACTOR DECOMPOSITION (for cross-check) ══
{factor_summary}

GRADING RUBRIC (each 0-10; 0 = absent, 5 = mediocre, 10 = exemplary):

1. SPECIFICITY (0-10):
   - 10 = every claim has a number, timeframe, or named comparable
   - 5  = some quantification but heavy use of "strong", "robust", "significant"
   - 0  = pure adjectives with no numbers

2. FALSIFIABILITY (0-10):
   - 10 = thesis explicitly states "if X happens by Y date, the trade is wrong"
   - 5  = risks are listed but not tied to invalidation triggers
   - 0  = thesis is unfalsifiable ("great company, will compound long-term")

3. EVIDENCE LINKAGE (0-10):
   - 10 = every major claim cites a specific data point (filing, ratio, peer comp)
   - 5  = mixes evidence-backed claims with handwavy ones
   - 0  = assertions without sourcing

4. INTERNAL CONSISTENCY (0-10):
   - 10 = thesis, catalysts, risks, action plan, and recommendation all cohere
   - 5  = minor tensions (e.g., risk mentioned but action plan ignores it)
   - 0  = direct contradictions (thesis bearish, rec strong_buy with no bridge)

5. OVERALL (0-10): your holistic grade. Should roughly equal the AVG of the
   four sub-scores ± 1. NOT a function of whether you'd take the trade.

OUTPUT (strict JSON):
- specificity_score: int 0-10
- falsifiability_score: int 0-10
- evidence_score: int 0-10
- consistency_score: int 0-10
- overall_score: int 0-10
- weakest_link: 1 sentence naming the worst-scoring dimension and why
- improvement_suggestion: 1 sentence of concrete actionable feedback

Be HARSH. The median thesis should score 5-6 overall. Reserve 9-10 for theses
that would survive scrutiny from a buy-side PM. Reserve 0-3 for theses that
would be rejected by a CFA Level 1 candidate.
"""
