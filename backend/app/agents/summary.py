from app.agents.base import BaseAgent
from app.models.schemas import FinalReport, LLMFinalReport, ActionStep
from app.llm.prompts import SUMMARY_AGENT_PROMPT
from app.llm.sector_overlays import get_sector_overlay
from app.utils.sector_norms import get_sector_context
import logging

logger = logging.getLogger(__name__)


def _trim(text: str, max_chars: int) -> str:
    """Truncate at a word boundary to keep summary prompt cost predictable.

    Each Phase-1 agent already produces a *summary* string; sometimes the
    LLM returns multi-paragraph essays. Long inputs inflate the summary call
    (the largest prompt in the pipeline) and dilute the structured-data signal.
    """
    if not text or len(text) <= max_chars:
        return text
    cut = text[: max_chars - 1]
    # back off to last whitespace for cleaner cut
    sp = cut.rfind(" ")
    if sp > max_chars * 0.7:
        cut = cut[:sp]
    return cut.rstrip(",.;: ") + "…"


class SummaryAgent(BaseAgent):
    name = "summary"
    phase = 5

    async def collect_data(self, ticker: str, **kwargs) -> dict:
        return kwargs

    async def analyze(self, ticker: str, data: dict, **kwargs) -> FinalReport:
        phase1 = data.get("phase1_data", {})
        market = phase1.get("market")
        news = phase1.get("news")
        social = phase1.get("social")
        fundamentals = phase1.get("fundamentals")
        presidential = phase1.get("presidential")
        bull = data.get("bull_thesis")
        bear = data.get("bear_thesis")
        research = data.get("research")
        trader = data.get("trader")
        strategy = data.get("strategy")
        portfolio_ctx = data.get("portfolio_context", "")
        options_implied = data.get("options_implied") or {}
        calibration_prior = data.get("calibration_prior")
        edgar_8k = data.get("edgar_8k") or {}
        macro_regime = data.get("macro_regime") or {}
        vol_regime = data.get("vol_regime") or {}
        red_team = data.get("red_team")
        factor_scores = data.get("factor_scores") or {}
        cross_asset = data.get("cross_asset") or {}

        current_price = market.current_price if market else 0

        portfolio_text = ""
        if portfolio_ctx:
            portfolio_text = f"Portfolio Context: {portfolio_ctx}"

        # Enrich summary prompt with raw data from all agents
        news_themes = (
            ", ".join(news.key_themes[:5]) if news and news.key_themes else "N/A"
        )

        earnings_summary_text = "No earnings data."
        earnings_thesis = "N/A"
        if fundamentals and fundamentals.revenue:

            def _fmt_money(val):
                if val is None:
                    return "N/A"
                if abs(val) >= 1e9:
                    return f"${val/1e9:.2f}B"
                if abs(val) >= 1e6:
                    return f"${val/1e6:.1f}M"
                return f"${val:,.0f}"

            earnings_summary_text = (
                f"Revenue: {_fmt_money(fundamentals.revenue)} | Net Income: {_fmt_money(fundamentals.net_income)} | "
                f"FCF: {_fmt_money(fundamentals.free_cash_flow)} | Quarter: {fundamentals.quarter_date or 'N/A'}"
            )
            earnings_thesis = f"Revenue {_fmt_money(fundamentals.revenue)}, Net Income {_fmt_money(fundamentals.net_income)}"

        key_factors_text = (
            ", ".join(research.key_factors[:5])
            if research and research.key_factors
            else "N/A"
        )

        prompt = SUMMARY_AGENT_PROMPT.format(
            ticker=ticker,
            current_price=current_price,
            market_detailed_analysis=_trim(
                (
                    market.detailed_analysis
                    if market and market.detailed_analysis
                    else "No detailed analysis available."
                ),
                600,
            ),
            trend=market.trend if market else "N/A",
            trend_strength=market.trend_strength if market else "N/A",
            rsi=market.rsi_14 if market else "N/A",
            macd_histogram=market.macd_histogram if market else "N/A",
            support_levels=market.support_levels if market else "N/A",
            resistance_levels=market.resistance_levels if market else "N/A",
            sma_50=market.sma_50 if market else "N/A",
            sma_200=market.sma_200 if market else "N/A",
            news_summary=_trim(news.summary if news else "No news data.", 400),
            news_themes=news_themes,
            social_summary=_trim(social.summary if social else "No social data.", 300),
            fundamentals_summary=_trim(
                fundamentals.summary if fundamentals else "No fundamental data.",
                500,
            ),
            valuation_assessment=(
                fundamentals.valuation_assessment if fundamentals else "N/A"
            ),
            pe_ratio=fundamentals.pe_ratio if fundamentals else "N/A",
            forward_pe=fundamentals.forward_pe if fundamentals else "N/A",
            pb_ratio=fundamentals.pb_ratio if fundamentals else "N/A",
            revenue_growth=fundamentals.revenue_growth if fundamentals else "N/A",
            earnings_growth=fundamentals.earnings_growth if fundamentals else "N/A",
            roe=fundamentals.roe if fundamentals else "N/A",
            profit_margin=fundamentals.profit_margin if fundamentals else "N/A",
            debt_to_equity=fundamentals.debt_to_equity if fundamentals else "N/A",
            market_cap=fundamentals.market_cap if fundamentals else "N/A",
            beta=fundamentals.beta if fundamentals else "N/A",
            earnings_summary=earnings_summary_text,
            earnings_thesis=earnings_thesis,
            presidential_summary=_trim(
                (
                    presidential.summary
                    if presidential
                    else "No presidential sentiment data."
                ),
                300,
            ),
            bull_thesis=_trim(
                bull.thesis_statement if bull else "No bull thesis.", 400
            ),
            bull_confidence=f"{bull.confidence * 100:.0f}%" if bull else "N/A",
            bear_thesis=_trim(
                bear.thesis_statement if bear else "No bear thesis.", 400
            ),
            bear_confidence=f"{bear.confidence * 100:.0f}%" if bear else "N/A",
            long_probability=research.long_probability if research else 50,
            short_probability=research.short_probability if research else 50,
            confidence=research.confidence if research else 30,
            recommendation=research.recommendation if research else "hold",
            key_factors=key_factors_text,
            trader_summary=trader.summary if trader else "No trader analysis.",
            stop_loss=(
                strategy.recommended_stop_loss if strategy else current_price * 0.93
            ),
            target_price=(
                strategy.recommended_target if strategy else current_price * 1.10
            ),
            position_pct=strategy.recommended_position_pct if strategy else 5.0,
            portfolio_context=portfolio_text,
            options_implied=(
                options_implied.get("summary") or "Options-implied move unavailable."
            ),
            edgar_8k=(edgar_8k.get("summary") or "No 8-K filings in the last 14 days."),
            calibration_prior=(
                calibration_prior
                or "Insufficient historical data — track record will populate as more analyses complete."
            ),
            macro_regime=(macro_regime.get("summary") or "Macro regime unavailable."),
            vol_regime=(vol_regime.get("summary") or "Vol regime unavailable."),
            red_team=(
                f"[{red_team.severity.upper()}] {red_team.finding} "
                f"(evidence: {red_team.evidence})"
                if red_team
                and getattr(red_team, "finding", None)
                and "unavailable"
                not in (getattr(red_team, "finding", "") or "").lower()
                else "Red team review unavailable."
            ),
            factor_scores=(
                factor_scores.get("summary") or "Factor scores unavailable."
            ),
            cross_asset=(
                cross_asset.get("summary") or "Cross-asset signal unavailable."
            ),
            sector_overlay=get_sector_overlay(
                fundamentals.sector if fundamentals else None,
                fundamentals.industry if fundamentals else None,
            ),
            sector_context=get_sector_context(
                fundamentals.sector if fundamentals else None
            ),
        )

        try:
            llm_result = await self._sampled_summary(prompt)

            # Parse action_plan from LLM output
            action_steps = []
            for step in llm_result.action_plan:
                if isinstance(step, dict):
                    action_steps.append(
                        ActionStep(
                            phase=step.get("phase", ""),
                            trigger=step.get("trigger", ""),
                            action=step.get("action", ""),
                            position_pct=float(step.get("position_pct", 0)),
                        )
                    )

            # If LLM didn't produce action_plan, build one from strategy data
            if not action_steps:
                action_steps = self._build_fallback_action_plan(
                    ticker, current_price, strategy
                )

            return FinalReport(
                ticker=ticker,
                overall_score=llm_result.overall_score,
                momentum_score=llm_result.momentum_score,
                value_score=llm_result.value_score,
                quality_score=llm_result.quality_score,
                recommendation=llm_result.recommendation,
                buy_probability=(
                    research.long_probability
                    if research
                    else llm_result.buy_probability
                ),
                sell_probability=(
                    research.short_probability
                    if research
                    else llm_result.sell_probability
                ),
                confidence=research.confidence if research else llm_result.confidence,
                current_price=current_price,
                target_price=(
                    strategy.recommended_target
                    if strategy
                    else (llm_result.target_price or current_price * 1.10)
                ),
                stop_loss=(
                    strategy.recommended_stop_loss
                    if strategy
                    else (llm_result.stop_loss or current_price * 0.93)
                ),
                holding_period=llm_result.holding_period or "",
                action_plan=action_steps,
                action_summary=llm_result.action_summary,
                investment_thesis=llm_result.investment_thesis or "",
                market_analysis=market,
                news_analysis=news,
                social_analysis=social,
                fundamentals_analysis=fundamentals,
                presidential_sentiment=presidential,
                bull_thesis=bull,
                bear_thesis=bear,
                research=research,
                trader=trader,
                strategy=strategy,
            )
        except Exception as e:
            logger.error(f"[summary] LLM failed for {ticker}: {e}")
            # Build fallback action plan from strategy data
            fallback_plan = self._build_fallback_action_plan(
                ticker, current_price, strategy
            )
            # Fallback with whatever data we have
            return FinalReport(
                ticker=ticker,
                overall_score=50.0,
                momentum_score=50.0,
                value_score=50.0,
                quality_score=50.0,
                recommendation=research.recommendation if research else "hold",
                buy_probability=research.long_probability if research else 50,
                sell_probability=research.short_probability if research else 50,
                confidence=research.confidence if research else 30,
                current_price=current_price,
                target_price=(
                    strategy.recommended_target if strategy else current_price * 1.10
                ),
                stop_loss=(
                    strategy.recommended_stop_loss if strategy else current_price * 0.93
                ),
                holding_period="2-4 weeks",
                action_plan=fallback_plan,
                action_summary="LLM summary failed. Scores are defaults; action plan derived from strategy agent data.",
                market_analysis=market,
                news_analysis=news,
                social_analysis=social,
                fundamentals_analysis=fundamentals,
                presidential_sentiment=presidential,
                bull_thesis=bull,
                bear_thesis=bear,
                research=research,
                trader=trader,
                strategy=strategy,
            )

    async def _sampled_summary(self, prompt: str) -> "LLMFinalReport":
        """Run the Summary LLM call N times (self-consistency sampling) and
        aggregate: median numeric scores, majority-vote recommendation, keep
        prose from the run whose recommendation matched the winning vote.

        Reduces single-call variance on borderline cases (rec swings between
        hold/buy run-to-run; scores drifting 5-10 points). Costs N× — default
        N=1 (off). Set settings.summary_samples=3 to enable.
        """
        from app.config import settings as _cfg
        import asyncio as _aio
        from statistics import median
        from collections import Counter

        n = max(1, int(getattr(_cfg, "summary_samples", 1) or 1))
        if n == 1:
            return await self.llm_structured(prompt, LLMFinalReport)

        # Spread temperatures across samples to encourage diversity. Anchor
        # sample uses the default temperature.
        temps = [0.2, _cfg.llm_temperature, 0.5, 0.4, 0.3][:n]
        tasks = [
            self.llm_structured(prompt, LLMFinalReport, temperature=t) for t in temps
        ]
        results = await _aio.gather(*tasks, return_exceptions=True)
        valid = [r for r in results if not isinstance(r, Exception) and r is not None]

        if not valid:
            for r in results:
                if isinstance(r, Exception):
                    raise r
            raise RuntimeError("self-consistency sampling produced no results")

        if len(valid) == 1:
            return valid[0]

        # Majority-vote recommendation; ties broken by highest-confidence sample
        rec_counts = Counter(r.recommendation for r in valid)
        top_rec, _ = rec_counts.most_common(1)[0]
        anchor_candidates = [r for r in valid if r.recommendation == top_rec]
        anchor = max(anchor_candidates, key=lambda r: r.confidence or 0)

        # Median the numeric scores across ALL valid runs (robust to outliers)
        def _med(field: str) -> float:
            vals = [getattr(r, field, None) for r in valid]
            vals = [float(v) for v in vals if v is not None]
            return median(vals) if vals else float(getattr(anchor, field, 0) or 0)

        anchor.overall_score = round(_med("overall_score"), 2)
        anchor.momentum_score = round(_med("momentum_score"), 2)
        anchor.value_score = round(_med("value_score"), 2)
        anchor.quality_score = round(_med("quality_score"), 2)
        anchor.confidence = round(_med("confidence"), 2)
        # Probabilities: median then renormalize
        buy_med = _med("buy_probability")
        sell_med = _med("sell_probability")
        total = buy_med + sell_med
        if total > 0:
            anchor.buy_probability = round(buy_med / total * 100, 2)
            anchor.sell_probability = round(sell_med / total * 100, 2)

        logger.info(
            "Self-consistency summary: n=%d, rec_votes=%s, picked=%s, conf=%.0f",
            len(valid),
            dict(rec_counts),
            top_rec,
            anchor.confidence or 0,
        )
        return anchor

    @staticmethod
    def _build_fallback_action_plan(ticker, current_price, strategy):
        """Build a long-horizon investor action plan from strategy agent data when LLM fails.

        Phases match the investor framing (accumulate / hold / trim / exit) rather than
        day-trader breakout language.
        """
        target = strategy.recommended_target if strategy else current_price * 1.15
        stop = strategy.recommended_stop_loss if strategy else current_price * 0.85
        pos = strategy.recommended_position_pct if strategy else 5.0
        accumulate_price = round(current_price * 0.95, 2)
        add_price = round(max(stop * 1.05, current_price * 0.85), 2)
        trim_price = round(target * 0.95, 2)
        exit_price = round(target, 2)

        return [
            ActionStep(
                phase="Initial Position",
                trigger=f"Price at or below ${accumulate_price:.2f} (current level acceptable for partial entry)",
                action="Open 1/3 of target position to anchor cost basis",
                position_pct=round(pos / 3, 1),
            ),
            ActionStep(
                phase="Accumulate on Weakness",
                trigger=f"Pullback to ${add_price:.2f} on no material thesis change",
                action="Add the remaining 2/3 of target position; average down on quality",
                position_pct=round(pos, 1),
            ),
            ActionStep(
                phase="Hold Through Volatility",
                trigger="Quarterly earnings confirm thesis (revenue + margins on track)",
                action="Continue holding; ignore short-term price noise",
                position_pct=round(pos, 1),
            ),
            ActionStep(
                phase="Trim into Strength",
                trigger=f"Price reaches ${trim_price:.2f} (~95% of target)",
                action="Trim 1/3 of position to lock in gains; let remainder run",
                position_pct=round(pos * 2 / 3, 1),
            ),
            ActionStep(
                phase="Full Exit",
                trigger=f"Price reaches ${exit_price:.2f} target OR thesis materially breaks (fundamentals deteriorate)",
                action="Exit remaining position; redeploy capital",
                position_pct=0,
            ),
            ActionStep(
                phase="Stop Loss",
                trigger=f"Closing price falls below ${stop:.2f} for 2+ consecutive weeks",
                action="Exit position; thesis invalidated",
                position_pct=0,
            ),
        ]


summary_agent = SummaryAgent()
