"""Stock analysis orchestrator (5-phase pipeline).

LLM-call budget per analysis (after cost reduction):
- Phase 1: market, news, fundamentals, optionally presidential (gated by sector), social (skipped if 0 posts)
- Phase 2: ONE debate call (was 2: bull + bear)
- Phase 3: ONE research call
- Phase 4: ONE trade_plan call (was 2: trader + strategy)
- Phase 5: ONE summary call

Typical: ~6-7 LLM calls (was 11).
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.schemas import FinalReport
from app.models.db_models import AnalysisRun, AgentOutput, Portfolio
from app.config import settings
from app.agents.market import market_agent
from app.agents.news import news_agent
from app.agents.social import social_agent
from app.agents.fundamentals import fundamentals_agent
from app.agents.debate import debate_agent
from app.agents.research import research_agent
from app.agents.trade_plan import trade_plan_agent
from app.agents.summary import summary_agent
from app.agents.presidential import presidential_agent
from app.data_sources.yfinance_client import yfinance_client
from app.data_sources.sec_edgar import sec_edgar_client
from app.utils.sanity import apply_sanity_checks
from app.utils.calibration import get_calibration_prior

logger = logging.getLogger(__name__)

# WebSocket connections for progress updates
active_connections: list = []

# Set of run_ids that have been cancelled (checked between phases)
cancelled_runs: set[int] = set()

# In-flight ticker → run_id. If the same ticker is requested again while a run
# is active, the caller can join the existing run instead of double-spending.
# Cleared on completion/failure in the route layer.
in_flight_runs: dict[str, int] = {}

# Per-phase wall-clock timeout (seconds). Soft caps — if a phase exceeds this
# we fail soft into the per-agent fallback paths rather than hanging the run.
# Tuned for hosted LLMs at 8x concurrency; bump for slow local Ollama.
PHASE_TIMEOUTS = {
    1: 90,  # data collection + 4 LLM calls in parallel
    2: 90,  # debate (single LLM call)
    3: 120,  # research (up to research_samples LLM calls in parallel)
    4: 90,  # trade plan (single LLM call)
    5: 120,  # summary (up to summary_samples LLM calls in parallel)
}

# Sectors where executive-branch / tariff sentiment is a meaningful driver.
# Outside these sectors we skip the Presidential LLM call to save tokens & noise.
TARIFF_SENSITIVE_SECTORS = {
    "Technology",
    "Industrials",
    "Consumer Cyclical",
    "Consumer Defensive",
    "Basic Materials",
    "Energy",
    "Financial Services",
}


async def _portfolio_concentration(
    db: AsyncSession, ticker: str, sector: Optional[str]
) -> dict:
    """Compute concentration context for the candidate ticker.

    Returns:
        same_sector_count: existing portfolio holdings in the same sector
        same_sector_tickers: their tickers
        already_held: True if the candidate is already in the portfolio
        summary: prompt-safe string (empty if nothing to report)
    """
    out = {
        "same_sector_count": 0,
        "same_sector_tickers": [],
        "already_held": False,
        "summary": "",
    }
    try:
        result = await db.execute(select(Portfolio))
        holdings = result.scalars().all()
    except Exception as e:
        logger.debug(f"Portfolio concentration query failed: {e}")
        return out

    if not holdings:
        return out

    same = [h.ticker for h in holdings if h.sector == sector and h.ticker != ticker]
    out["same_sector_count"] = len(same)
    out["same_sector_tickers"] = same
    out["already_held"] = any(h.ticker == ticker for h in holdings)

    parts = []
    if out["already_held"]:
        parts.append("Already in portfolio (existing position)")
    if sector and len(same) >= 3:
        parts.append(
            f"Concentration warning: portfolio already holds {len(same)} "
            f"{sector} names ({', '.join(same[:5])}). Adding may increase "
            f"sector concentration risk."
        )
    elif sector and len(same) > 0:
        parts.append(
            f"Portfolio holds {len(same)} other {sector} name(s): " f"{', '.join(same)}"
        )
    out["summary"] = " ".join(parts)
    return out


async def broadcast_progress(
    run_id: int, ticker: str, phase: int, status: str, detail: str = ""
):
    message = {
        "run_id": run_id,
        "ticker": ticker,
        "phase": phase,
        "status": status,
        "detail": detail,
    }
    for ws in active_connections:
        try:
            await ws.send_json(message)
        except Exception:
            pass


async def run_analysis(
    ticker: str,
    db: AsyncSession,
    portfolio_qty: Optional[float] = None,
    portfolio_avg_cost: Optional[float] = None,
    model_override: Optional[str] = None,
    portfolio_summary: str = "",
) -> FinalReport:
    ticker = ticker.upper().strip()

    original_model = None
    if model_override:
        from app.llm.router import llm_router

        original_model = llm_router.model
        llm_router.model = model_override
        logger.info(f"Model override: {model_override} (was {original_model})")

    effective_model = model_override or settings.llm_model

    run = AnalysisRun(
        ticker=ticker,
        status="running",
        current_phase=0,
        started_at=datetime.utcnow(),
        model_used=effective_model,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    run_id = run.id

    portfolio_context = ""
    if portfolio_qty and portfolio_avg_cost:
        portfolio_context = (
            f"POSITION REVIEW MODE: You already own {portfolio_qty} shares at avg cost "
            f"${portfolio_avg_cost:.2f}. This is NOT a fresh-buy analysis — frame the "
            f"output as a thesis review for an existing holder. Key questions to answer "
            f"explicitly in the investment_thesis: (1) Is the original thesis still intact "
            f"or has it broken? (2) Is the current setup attractive enough to ADD to the "
            f"position, HOLD, TRIM, or fully EXIT? (3) Where is the line that flips your "
            f"answer? Action plan must reflect this — prioritize 'Hold / monitor', 'Trim "
            f"if overweight', 'Re-evaluate thesis', and 'Exit / rotate' phases over "
            f"'Initial accumulation'."
        )
    if portfolio_summary:
        portfolio_context += f"\n{portfolio_summary}"

    try:
        # ── Phase 1: Data Collection ──
        await _update_phase(db, run, 1, "Phase 1: Collecting data...")
        await broadcast_progress(
            run_id,
            ticker,
            1,
            "running",
            "Collecting market, news, social, fundamental, and presidential data",
        )

        # Fundamentals previously ran SEQUENTIALLY before Phase 1 just to extract
        # the sector for the Presidential gate. With the yfinance TTL cache,
        # `get_stock_info` is effectively free on the second call — so we now
        # peek at the sector cheaply and let fundamentals fan out in parallel
        # with the other Phase-1 agents.
        loop = asyncio.get_event_loop()
        try:
            yf_info = await loop.run_in_executor(
                None, yfinance_client.get_stock_info, ticker
            )
            sector = (yf_info or {}).get("sector", "") or ""
        except Exception as e:
            logger.warning(f"Sector pre-fetch failed for {ticker}: {e}")
            sector = ""

        # Market regime snapshot (SPY trend + VIX) — cached 5min, very cheap.
        # Used to contextualize per-ticker recommendations against the tape.
        try:
            market_regime = await loop.run_in_executor(
                None, yfinance_client.get_market_regime
            )
        except Exception as e:
            logger.debug(f"Market regime fetch failed: {e}")
            market_regime = {"summary": "Market regime data unavailable."}

        # Risk signals (insider activity, short interest, 52w range pos),
        # sector rotation (XL? ETF vs SPY), estimate revisions, earnings
        # quality (Sloan accruals), and ATR. All cached, no LLM cost.
        try:
            risk_task = loop.run_in_executor(
                None, yfinance_client.get_risk_signals, ticker
            )
            rotation_task = loop.run_in_executor(
                None, yfinance_client.get_sector_rotation, sector
            )
            revisions_task = loop.run_in_executor(
                None, yfinance_client.get_estimate_revisions, ticker
            )
            quality_task = loop.run_in_executor(
                None, yfinance_client.get_earnings_quality, ticker
            )
            atr_task = loop.run_in_executor(None, yfinance_client.get_atr, ticker)
            options_task = loop.run_in_executor(
                None, yfinance_client.get_options_implied_move, ticker
            )
            vol_regime_task = loop.run_in_executor(
                None, yfinance_client.get_vol_regime, ticker
            )
            edgar_task = sec_edgar_client.get_recent_8k_filings(ticker)
            concentration_task = _portfolio_concentration(db, ticker, sector)
            (
                risk_signals,
                sector_rotation,
                revisions,
                earnings_quality,
                atr,
                options_implied,
                vol_regime,
                edgar_8k,
                concentration,
            ) = await asyncio.gather(
                risk_task,
                rotation_task,
                revisions_task,
                quality_task,
                atr_task,
                options_task,
                vol_regime_task,
                edgar_task,
                concentration_task,
                return_exceptions=True,
            )
            if isinstance(risk_signals, Exception):
                risk_signals = {"summary": "Risk signals unavailable."}
            if isinstance(sector_rotation, Exception):
                sector_rotation = {"summary": "Sector rotation unavailable."}
            if isinstance(revisions, Exception):
                revisions = {"summary": "Estimate revisions unavailable."}
            if isinstance(earnings_quality, Exception):
                earnings_quality = {"summary": "Earnings quality unavailable."}
            if isinstance(atr, Exception):
                atr = None
            if isinstance(options_implied, Exception):
                options_implied = {"summary": "Options-implied move unavailable."}
            if isinstance(vol_regime, Exception):
                vol_regime = {"regime": "unknown", "summary": "Vol regime unavailable."}
            if isinstance(edgar_8k, Exception):
                edgar_8k = {
                    "summary": "8-K monitor unavailable.",
                    "has_red_flag": False,
                    "has_high_signal": False,
                }
            if isinstance(concentration, Exception):
                concentration = {"summary": "", "same_sector_count": 0}
        except Exception as e:
            logger.debug(f"Risk/rotation/revisions/quality fetch failed: {e}")
            risk_signals = {"summary": "Risk signals unavailable."}
            sector_rotation = {"summary": "Sector rotation unavailable."}
            revisions = {"summary": "Estimate revisions unavailable."}
            earnings_quality = {"summary": "Earnings quality unavailable."}
            atr = None
            options_implied = {"summary": "Options-implied move unavailable."}
            vol_regime = {"regime": "unknown", "summary": "Vol regime unavailable."}
            edgar_8k = {
                "summary": "8-K monitor unavailable.",
                "has_red_flag": False,
                "has_high_signal": False,
            }
            concentration = {"summary": "", "same_sector_count": 0}

        # Append portfolio-concentration line to the prompt context
        if concentration.get("summary"):
            portfolio_context = (
                f"{portfolio_context}\n{concentration['summary']}".strip()
            )

        # Build the parallel task set — fundamentals now runs alongside
        tasks = [
            market_agent.run(ticker),
            news_agent.run(ticker),
            social_agent.run(ticker),
            fundamentals_agent.run(ticker),
        ]
        # Skip presidential entirely for non-tariff-sensitive sectors (saves 1 LLM call)
        presidential_skipped = sector not in TARIFF_SENSITIVE_SECTORS
        if not presidential_skipped:
            tasks.append(presidential_agent.run(ticker, sector=sector))

        try:
            results = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=PHASE_TIMEOUTS[1],
            )
        except asyncio.TimeoutError:
            logger.error(
                f"Phase 1 timed out after {PHASE_TIMEOUTS[1]}s for {ticker}; "
                f"using fallback stubs for all Phase-1 agents"
            )
            results = [TimeoutError("Phase 1 timeout")] * len(tasks)
        market_result, news_result, social_result, fundamentals_result = (
            results[0],
            results[1],
            results[2],
            results[3],
        )
        presidential_result = results[4] if not presidential_skipped else None

        # Handle exceptions
        if isinstance(market_result, Exception):
            logger.error(f"Market agent failed: {market_result}")
            market_result = await market_agent.analyze(
                ticker, {"technicals": {}, "info": {}}
            )
        if isinstance(news_result, Exception):
            logger.error(f"News agent failed: {news_result}")
            from app.models.schemas import NewsAnalysis

            news_result = NewsAnalysis(ticker=ticker, summary="News analysis failed.")
        if isinstance(social_result, Exception):
            logger.error(f"Social agent failed: {social_result}")
            from app.models.schemas import SocialAnalysis

            social_result = SocialAnalysis(
                ticker=ticker, summary="Social analysis failed."
            )
        if isinstance(fundamentals_result, Exception):
            logger.error(f"Fundamentals agent failed: {fundamentals_result}")
            from app.models.schemas import FundamentalsAnalysis

            fundamentals_result = FundamentalsAnalysis(
                ticker=ticker, summary="Fundamental analysis failed."
            )
        if presidential_result is None or isinstance(presidential_result, Exception):
            from app.models.schemas import PresidentialSentiment

            if presidential_skipped:
                presidential_result = PresidentialSentiment(
                    ticker=ticker,
                    summary=f"Presidential sentiment skipped: {sector} not tariff-sensitive.",
                )
            else:
                logger.error(f"Presidential agent failed: {presidential_result}")
                presidential_result = PresidentialSentiment(
                    ticker=ticker, summary="Presidential sentiment analysis failed."
                )

        phase1_data = {
            "market": market_result,
            "news": news_result,
            "social": social_result,
            "fundamentals": fundamentals_result,
            "presidential": presidential_result,
        }

        await _save_agent_outputs_batch(
            db,
            run_id,
            [
                ("market", 1, market_result),
                ("news", 1, news_result),
                ("social", 1, social_result),
                ("fundamentals", 1, fundamentals_result),
                ("presidential", 1, presidential_result),
            ],
        )

        await broadcast_progress(
            run_id, ticker, 1, "completed", "Data collection complete"
        )
        _check_cancelled(run_id)

        # ── Phase 2: Debate (single LLM call producing both bull & bear) ──
        await _update_phase(db, run, 2, "Phase 2: Bull-Bear debate...")
        await broadcast_progress(
            run_id, ticker, 2, "running", "Running bull/bear debate"
        )

        try:
            bull_result, bear_result, convergence_notes, divergence_notes = (
                await asyncio.wait_for(
                    debate_agent.run(ticker, phase1_data=phase1_data),
                    timeout=PHASE_TIMEOUTS[2],
                )
            )
        except (Exception, asyncio.TimeoutError) as e:
            logger.error(f"Debate agent failed: {e}", exc_info=True)
            from app.models.schemas import DebateThesis

            bull_result = DebateThesis(
                ticker=ticker,
                position="bull",
                thesis_statement="Analysis failed.",
                summary="Failed.",
            )
            bear_result = DebateThesis(
                ticker=ticker,
                position="bear",
                thesis_statement="Analysis failed.",
                summary="Failed.",
            )
            convergence_notes, divergence_notes = [], []

        await _save_agent_outputs_batch(
            db, run_id, [("bull", 2, bull_result), ("bear", 2, bear_result)]
        )
        await broadcast_progress(run_id, ticker, 2, "completed", "Debate complete")
        _check_cancelled(run_id)

        # ── Phase 3: Research & Probability ──
        await _update_phase(db, run, 3, "Phase 3: Research analysis...")
        await broadcast_progress(
            run_id, ticker, 3, "running", "Calculating probabilities"
        )

        try:
            research_result = await asyncio.wait_for(
                research_agent.run(
                    ticker,
                    phase1_data=phase1_data,
                    bull_thesis=bull_result,
                    bear_thesis=bear_result,
                    convergence_notes=convergence_notes,
                    divergence_notes=divergence_notes,
                    portfolio_context=portfolio_context,
                    market_regime=market_regime.get("summary", "N/A"),
                    risk_signals=risk_signals.get("summary", "N/A"),
                    sector_rotation=sector_rotation.get("summary", "N/A"),
                    revisions=revisions.get("summary", "N/A"),
                    earnings_quality=earnings_quality.get("summary", "N/A"),
                ),
                timeout=PHASE_TIMEOUTS[3],
            )
        except (Exception, asyncio.TimeoutError) as e:
            logger.error(f"Research agent failed/timed out: {e}", exc_info=True)
            from app.models.schemas import ResearchOutput

            research_result = ResearchOutput(
                ticker=ticker,
                long_probability=50.0,
                short_probability=50.0,
                confidence=30.0,
                recommendation="hold",
                summary="Research phase failed; defaulting to neutral.",
            )
        _normalize_probabilities(
            research_result, "long_probability", "short_probability"
        )

        await _save_agent_output(db, run_id, "research", 3, research_result)
        await broadcast_progress(
            run_id,
            ticker,
            3,
            "completed",
            f"Buy probability: {research_result.long_probability:.0f}%",
        )
        _check_cancelled(run_id)

        # ── Phase 4: Trade Plan + Red Team (parallel) ──
        # Trade plan: single LLM call producing trader + strategy outputs.
        # Red team: adversarial post-research kill-shot search — runs in
        # parallel since it only depends on phase 1-3 outputs (no trade plan
        # dependency). Net latency cost ≈ 0; the LLM concurrency budget
        # absorbs it.
        await _update_phase(db, run, 4, "Phase 4: Trading simulation + red team...")
        await broadcast_progress(run_id, ticker, 4, "running", "Generating trade plan")

        try:
            from app.agents.red_team import red_team_agent

            phase4_results = await asyncio.wait_for(
                asyncio.gather(
                    trade_plan_agent.run(
                        ticker,
                        phase1_data=phase1_data,
                        research=research_result,
                        portfolio_context=portfolio_context,
                    ),
                    red_team_agent.run(
                        ticker,
                        research=research_result,
                        bull_thesis=bull_result,
                        bear_thesis=bear_result,
                        fundamentals=phase1_data.get("fundamentals"),
                        market=phase1_data.get("market"),
                        risk_signals=risk_signals,
                        earnings_quality=earnings_quality,
                        revisions=revisions,
                        edgar_8k=edgar_8k,
                        options_implied=options_implied,
                        macro_regime=None,  # not yet computed; passed below if available
                        peer_comparison=(
                            getattr(
                                phase1_data.get("fundamentals"), "peer_comparison", None
                            )
                            if phase1_data.get("fundamentals")
                            else None
                        ),
                    ),
                    return_exceptions=True,
                ),
                timeout=PHASE_TIMEOUTS[4],
            )
            trade_plan_result, red_team_result = phase4_results

            if isinstance(trade_plan_result, Exception):
                raise trade_plan_result
            trader_result, strategy_result = trade_plan_result

            if isinstance(red_team_result, Exception):
                logger.warning(f"Red team failed: {red_team_result}")
                from app.models.schemas import LLMRedTeamOutput

                red_team_result = LLMRedTeamOutput(
                    finding="Red team unavailable.", severity="low", evidence=""
                )
        except (Exception, asyncio.TimeoutError) as e:
            logger.error(f"Trade plan failed/timed out: {e}", exc_info=True)
            from app.models.schemas import (
                TraderOutput,
                StrategyOutput,
                LLMRedTeamOutput,
            )

            trader_result = TraderOutput(
                ticker=ticker, summary="Trade plan failed.", scenarios=[]
            )
            strategy_result = StrategyOutput(
                ticker=ticker,
                summary="Strategy failed.",
                aggressive_rationale="",
                conservative_rationale="",
            )
            red_team_result = LLMRedTeamOutput(
                finding="Red team unavailable.", severity="low", evidence=""
            )

        await _save_agent_outputs_batch(
            db,
            run_id,
            [("trader", 4, trader_result), ("strategy", 4, strategy_result)],
        )
        await broadcast_progress(
            run_id, ticker, 4, "completed", "Trading analysis complete"
        )
        _check_cancelled(run_id)

        # ── Phase 5: Summary ──
        await _update_phase(db, run, 5, "Phase 5: Compiling report...")
        await broadcast_progress(
            run_id, ticker, 5, "running", "Generating final report"
        )

        # Calibration prior: how have past calls of THIS recommendation tier
        # and buy-probability bucket actually performed at 30d/90d? Injected
        # into the synthesizer prompt so the model self-corrects.
        try:
            calibration_prior = await get_calibration_prior(
                recommendation=research_result.recommendation,
                buy_probability=research_result.long_probability,
                db=db,
            )
        except Exception as e:
            logger.debug(f"Calibration prior fetch failed: {e}")
            calibration_prior = None

        # Macro regime: classify current Fed/CPI environment into a one-line
        # label (e.g., "hiking inflation (FF 5.25%)") so the synthesizer can
        # apply regime-appropriate rules (growth vs. value tilt, defensive
        # vs. cyclical). Computed deterministically from FRED; LLM-free.
        try:
            from app.data_sources.fred import fred_client as _fred

            loop = asyncio.get_event_loop()
            macro_data = await loop.run_in_executor(None, _fred.get_macro_data)
            macro_regime = _fred.classify_macro_regime(macro_data)
        except Exception as e:
            logger.debug(f"Macro regime classify failed: {e}")
            macro_regime = {"regime": "unknown", "summary": "Macro regime unavailable."}

        # Cross-asset stress: HY credit spreads + yield curve. Bonds frequently
        # see equity drawdowns before the tape does. Pure FRED, ~free.
        try:
            from app.data_sources.cross_asset import get_cross_asset_signal

            loop = asyncio.get_event_loop()
            cross_asset = await loop.run_in_executor(None, get_cross_asset_signal)
        except Exception as e:
            logger.debug(f"Cross-asset signal failed: {e}")
            cross_asset = {
                "regime": "unknown",
                "summary": "Cross-asset signal unavailable.",
            }

        # Factor decomposition: orthogonal Q/V/M/LV read on the name.
        # All inputs are already cached (info, peer_comparison via fundamentals,
        # 1y price history, vol_regime) so this is ~free.
        try:
            from app.utils.factor_scores import compute_factor_scores

            loop = asyncio.get_event_loop()
            _info = await loop.run_in_executor(
                None, yfinance_client.get_stock_info, ticker
            )
            _hist = await loop.run_in_executor(
                None,
                lambda: yfinance_client.get_price_history(
                    ticker, period="1y", interval="1d"
                ),
            )
            # peer_comparison on FundamentalsAnalysis is the LLM-shaped one; pull
            # raw peer dict from yfinance directly (cached → no extra cost)
            _peer_raw = await loop.run_in_executor(
                None, yfinance_client.get_peer_comparison, ticker
            )
            factor_scores = compute_factor_scores(
                ticker=ticker,
                info=_info,
                peer_comparison=_peer_raw,
                price_history=_hist,
                vol_regime=vol_regime,
            )
        except Exception as e:
            logger.debug(f"Factor scores compute failed: {e}")
            factor_scores = {
                "composite": None,
                "summary": "Factor scores unavailable.",
            }

        final_report = await asyncio.wait_for(
            summary_agent.run(
                ticker,
                phase1_data=phase1_data,
                bull_thesis=bull_result,
                bear_thesis=bear_result,
                research=research_result,
                trader=trader_result,
                strategy=strategy_result,
                portfolio_context=portfolio_context,
                options_implied=options_implied,
                calibration_prior=calibration_prior,
                edgar_8k=edgar_8k,
                macro_regime=macro_regime,
                vol_regime=vol_regime,
                red_team=red_team_result,
                factor_scores=factor_scores,
                cross_asset=cross_asset,
            ),
            timeout=PHASE_TIMEOUTS[5],
        )

        # Stash debate convergence/divergence on the report so it can be displayed
        final_report.convergence_notes = convergence_notes
        final_report.divergence_notes = divergence_notes

        # Portfolio context
        if portfolio_qty and portfolio_avg_cost:
            final_report.portfolio_qty = portfolio_qty
            final_report.portfolio_avg_cost = portfolio_avg_cost
            if final_report.current_price > 0:
                final_report.unrealized_pnl = (
                    final_report.current_price - portfolio_avg_cost
                ) * portfolio_qty
                final_report.unrealized_pnl_pct = (
                    (final_report.current_price - portfolio_avg_cost)
                    / portfolio_avg_cost
                ) * 100

        # ── Normalize probabilities + recommendation sanity ──
        _normalize_probabilities(final_report, "buy_probability", "sell_probability")
        _enforce_recommendation_consistency(final_report)

        # ── Deterministic sanity validator: catches arithmetic & unit errors ──
        flags = apply_sanity_checks(
            final_report,
            trader=trader_result,
            strategy=strategy_result,
            risk_signals=risk_signals,
            sector_rotation=sector_rotation,
            concentration=concentration,
            revisions=revisions,
            earnings_quality=earnings_quality,
            atr=atr,
            edgar_8k=edgar_8k,
            vol_regime=vol_regime,
            red_team=red_team_result,
            factor_scores=factor_scores,
            cross_asset=cross_asset,
        )
        final_report.quality_flags = flags

        # Stash factor scores on the report for UI visibility
        if factor_scores:
            final_report.factor_quality = factor_scores.get("quality")
            final_report.factor_value = factor_scores.get("value")
            final_report.factor_momentum = factor_scores.get("momentum")
            final_report.factor_low_vol = factor_scores.get("low_vol")
            final_report.factor_composite = factor_scores.get("composite")

        # Stash cross-asset signal for UI visibility
        if cross_asset:
            final_report.cross_asset_regime = cross_asset.get("regime")
            final_report.cross_asset_stress_score = cross_asset.get("stress_score")
            final_report.cross_asset_hy_oas = cross_asset.get("hy_oas")
            final_report.cross_asset_summary = cross_asset.get("summary")

        # Stash red team finding on the report for UI visibility
        if red_team_result:
            final_report.red_team_finding = red_team_result.finding
            final_report.red_team_severity = red_team_result.severity
            final_report.red_team_evidence = red_team_result.evidence

        # ── Thesis quality judge: independent rubric grade of the THESIS ──
        # Runs after summary on the final report. Catches vague handwavy
        # reasoning that deterministic sanity cannot detect.
        try:
            from app.agents.thesis_judge import thesis_judge_agent

            judge_result = await asyncio.wait_for(
                thesis_judge_agent.run(
                    ticker,
                    report=final_report,
                    factor_scores=factor_scores,
                ),
                timeout=60,
            )
            final_report.thesis_quality_score = judge_result.overall_score
            final_report.thesis_specificity = judge_result.specificity_score
            final_report.thesis_falsifiability = judge_result.falsifiability_score
            final_report.thesis_evidence = judge_result.evidence_score
            final_report.thesis_consistency = judge_result.consistency_score
            final_report.thesis_weakest_link = judge_result.weakest_link
            final_report.thesis_improvement = judge_result.improvement_suggestion

            # Sanity gate: low-quality thesis caps confidence and flags
            jscore = judge_result.overall_score or 0
            if jscore <= 3 and jscore > 0:
                final_report.quality_flags.append(
                    f"thesis_quality_critical:{jscore}/10"
                )
                if final_report.confidence:
                    final_report.confidence = max(40.0, final_report.confidence - 10.0)
                if final_report.recommendation == "strong_buy":
                    final_report.recommendation = "buy"
                    final_report.quality_flags.append(
                        "strong_buy_downgraded_thesis_quality"
                    )
                elif final_report.recommendation == "strong_sell":
                    final_report.recommendation = "sell"
                    final_report.quality_flags.append(
                        "strong_sell_downgraded_thesis_quality"
                    )
            elif jscore <= 5 and jscore > 0:
                final_report.quality_flags.append(f"thesis_quality_weak:{jscore}/10")
                if final_report.confidence:
                    final_report.confidence = max(45.0, final_report.confidence - 5.0)
            elif jscore >= 8:
                final_report.quality_flags.append(f"thesis_quality_strong:{jscore}/10")
        except Exception as e:
            logger.debug(f"Thesis judge failed: {e}")

        # ── Conviction bucket + uncertainty range (drives UI 3-bar chart) ──
        conf = final_report.confidence or 50.0
        n_div = len(final_report.divergence_notes or [])
        n_conv = len(final_report.convergence_notes or [])
        # Base uncertainty inverts confidence (high conf → narrow band)
        base_unc = max(5.0, (100.0 - conf) * 0.35)
        # Divergence widens, convergence narrows
        adj_unc = base_unc + (n_div * 2.0) - (n_conv * 1.5)
        final_report.uncertainty_pct = round(max(5.0, min(adj_unc, 30.0)), 1)
        if conf >= 75 and n_div <= 1:
            final_report.conviction_label = "high"
        elif conf >= 55:
            final_report.conviction_label = "medium"
        else:
            final_report.conviction_label = "low"

        await _save_agent_output(db, run_id, "summary", 5, final_report)

        # Update run record
        run.status = "completed"
        run.current_phase = 5
        run.overall_score = final_report.overall_score
        run.momentum_score = final_report.momentum_score
        run.value_score = final_report.value_score
        run.quality_score = final_report.quality_score
        run.recommendation = final_report.recommendation
        run.buy_probability = final_report.buy_probability
        run.sell_probability = final_report.sell_probability
        run.confidence = final_report.confidence
        run.target_price = final_report.target_price
        run.stop_loss = final_report.stop_loss
        run.final_report = final_report.model_dump()
        # Snapshot the current price for backtest return computation
        run.price_at_run = final_report.current_price
        run.completed_at = datetime.utcnow()
        await db.commit()

        await broadcast_progress(
            run_id,
            ticker,
            5,
            "completed",
            f"Analysis complete: {final_report.recommendation}"
            + (f" ({len(flags)} quality flags)" if flags else ""),
        )
        return final_report

    except CancelledError:
        logger.info(f"Analysis for {ticker} (run {run_id}) was cancelled")
        run.status = "cancelled"
        run.completed_at = datetime.utcnow()
        await db.commit()
        return None
    except Exception as e:
        logger.error(f"Analysis pipeline failed for {ticker}: {e}")
        run.status = "failed"
        run.error_message = str(e)
        run.completed_at = datetime.utcnow()
        await db.commit()
        raise
    finally:
        if original_model is not None:
            from app.llm.router import llm_router

            llm_router.model = original_model


async def run_portfolio_analysis(db: AsyncSession):
    result = await db.execute(select(Portfolio))
    holdings = result.scalars().all()
    if not holdings:
        logger.info("No portfolio holdings to analyze")
        return []
    reports = []
    for holding in holdings:
        try:
            report = await run_analysis(
                ticker=holding.ticker,
                db=db,
                portfolio_qty=holding.quantity,
                portfolio_avg_cost=holding.avg_cost,
            )
            reports.append(report)
        except Exception as e:
            logger.error(f"Portfolio analysis failed for {holding.ticker}: {e}")
    return reports


async def _update_phase(db: AsyncSession, run: AnalysisRun, phase: int, detail: str):
    run.current_phase = phase
    await db.commit()
    logger.info(f"[Run {run.id}] {detail}")


def _check_cancelled(run_id: int):
    if run_id in cancelled_runs:
        cancelled_runs.discard(run_id)
        raise CancelledError(f"Run {run_id} was cancelled")


class CancelledError(Exception):
    pass


async def _save_agent_output(
    db: AsyncSession, run_id: int, agent_name: str, phase: int, output
):
    agent_output = AgentOutput(
        run_id=run_id,
        agent_name=agent_name,
        phase=phase,
        output_data=output.model_dump() if hasattr(output, "model_dump") else {},
    )
    db.add(agent_output)
    await db.commit()


async def _save_agent_outputs_batch(
    db: AsyncSession, run_id: int, entries: list[tuple[str, int, object]]
):
    """Batch-insert agent outputs in a single commit. Phase 1 writes 5 rows;
    one commit instead of five cuts SQLite fsync overhead noticeably."""
    for agent_name, phase, output in entries:
        db.add(
            AgentOutput(
                run_id=run_id,
                agent_name=agent_name,
                phase=phase,
                output_data=(
                    output.model_dump() if hasattr(output, "model_dump") else {}
                ),
            )
        )
    await db.commit()


def _normalize_probabilities(obj, buy_attr: str, sell_attr: str):
    """Ensure buy + sell probabilities sum to exactly 100."""
    buy = getattr(obj, buy_attr, 0) or 0
    sell = getattr(obj, sell_attr, 0) or 0
    total = buy + sell
    if total > 0 and abs(total - 100) > 0.01:
        setattr(obj, buy_attr, round(buy / total * 100, 2))
        setattr(obj, sell_attr, round(sell / total * 100, 2))


def _enforce_recommendation_consistency(final_report: FinalReport) -> None:
    """If the LLM recommendation doesn't align with probabilities, adjust."""
    buy_prob = final_report.buy_probability or 0
    sell_prob = final_report.sell_probability or 0

    if final_report.recommendation in ("strong_buy", "buy"):
        if buy_prob < sell_prob:
            final_report.recommendation = "sell" if sell_prob >= 60 else "hold"
    elif final_report.recommendation in ("strong_sell", "sell"):
        if sell_prob < buy_prob:
            final_report.recommendation = "buy" if buy_prob >= 60 else "hold"
    elif final_report.recommendation == "hold":
        if buy_prob >= 65 and buy_prob > sell_prob:
            final_report.recommendation = "buy"
        elif sell_prob >= 65 and sell_prob > buy_prob:
            final_report.recommendation = "sell"

    # "strong" variants only with dominant probability
    if final_report.recommendation == "strong_buy" and buy_prob < 70:
        final_report.recommendation = "buy"
    elif final_report.recommendation == "strong_sell" and sell_prob < 70:
        final_report.recommendation = "sell"
