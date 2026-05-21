"""Combined Bull+Bear debate agent.

Replaces separate bull_agent + bear_agent (2 LLM calls) with one call that produces
both theses, plus convergence/divergence notes used downstream by Research and Summary.
"""

import logging
from typing import Tuple
from app.agents.base import BaseAgent
from app.models.schemas import DebateThesis, LLMDebateOutput
from app.llm.prompts import DEBATE_AGENT_PROMPT
from app.utils.format import fmt_price, fmt_price_list, fmt_money

logger = logging.getLogger(__name__)


class DebateAgent(BaseAgent):
    name = "debate"
    phase = 2

    async def collect_data(self, ticker: str, **kwargs) -> dict:
        return kwargs.get("phase1_data", {})

    async def analyze(
        self, ticker: str, data: dict, **kwargs
    ) -> Tuple[DebateThesis, DebateThesis, list[str], list[str]]:
        """Returns (bull_thesis, bear_thesis, convergence_notes, divergence_notes)."""
        market = data.get("market")
        news = data.get("news")
        social = data.get("social")
        fundamentals = data.get("fundamentals")
        presidential = data.get("presidential")

        current_price = market.current_price if market else 0
        current_price_str = fmt_price(current_price)

        # Build pre-formatted context blocks
        technical_context = "No technical data available."
        if market:
            technical_context = (
                f"{market.summary}\n"
                f"Trend: {market.trend} ({market.trend_strength}) | "
                f"Price: {fmt_price(market.current_price)} ({market.price_change_pct:+.1f}%)\n"
                f"RSI: {market.rsi_14} | MACD Hist: {market.macd_histogram}\n"
                f"Support: {fmt_price_list(market.support_levels)} | "
                f"Resistance: {fmt_price_list(market.resistance_levels)}\n"
                f"SMA(50): {fmt_price(market.sma_50)} | SMA(200): {fmt_price(market.sma_200)}\n"
                f"52W: {fmt_price(market.fifty_two_week_low)} – {fmt_price(market.fifty_two_week_high)}"
            )

        news_context = "No news data available."
        if news:
            themes = ", ".join(news.key_themes[:5]) if news.key_themes else "None"
            events = (
                ", ".join(news.notable_events[:3]) if news.notable_events else "None"
            )
            news_context = (
                f"{news.summary}\n"
                f"Sentiment: {news.overall_sentiment:.2f} ({news.sentiment_label})\n"
                f"Themes: {themes}\n"
                f"Notable: {events}"
            )

        social_context = "Social data unavailable (0 mentions)."
        if social and social.total_mentions > 0:
            social_context = (
                f"{social.summary}\n"
                f"Sentiment: {social.sentiment_score:.2f} ({social.sentiment_label}) | "
                f"Mentions: {social.total_mentions}"
            )

        fundamentals_context = "No fundamental data available."
        if fundamentals:
            net_debt = None
            if (
                fundamentals.total_debt is not None
                and fundamentals.cash_and_equivalents is not None
            ):
                net_debt = fundamentals.total_debt - fundamentals.cash_and_equivalents
            net_debt_line = (
                f"Net Debt: {fmt_money(net_debt)} (Total Debt {fmt_money(fundamentals.total_debt)} − "
                f"Cash {fmt_money(fundamentals.cash_and_equivalents)})\n"
                if net_debt is not None
                else ""
            )
            fundamentals_context = (
                f"{fundamentals.summary}\n"
                f"Valuation: {fundamentals.valuation_assessment} | "
                f"P/E={fundamentals.pe_ratio}, Fwd P/E={fundamentals.forward_pe}\n"
                f"Growth: Rev={fundamentals.revenue_growth}%, Earnings={fundamentals.earnings_growth}%\n"
                f"Quality: ROE={fundamentals.roe}%, Margin={fundamentals.profit_margin}%, D/E={fundamentals.debt_to_equity}\n"
                f"{net_debt_line}"
                f"Market Cap: {fmt_money(fundamentals.market_cap)} | Beta: {fundamentals.beta}"
            )

        earnings_context = "No recent earnings data."
        if fundamentals and fundamentals.revenue:
            earnings_context = (
                f"Revenue: {fmt_money(fundamentals.revenue)} | "
                f"Net Income: {fmt_money(fundamentals.net_income)} | "
                f"FCF: {fmt_money(fundamentals.free_cash_flow)} | "
                f"Quarter: {fundamentals.quarter_date or 'N/A'}"
            )

        presidential_context = (
            presidential.summary if presidential else "No presidential sentiment data."
        )

        prompt = DEBATE_AGENT_PROMPT.format(
            ticker=ticker,
            current_price=current_price_str,
            technical_context=technical_context,
            news_context=news_context,
            social_context=social_context,
            fundamentals_context=fundamentals_context,
            earnings_context=earnings_context,
            presidential_context=presidential_context,
        )

        try:
            llm_result = await self.llm_structured(prompt, LLMDebateOutput)

            # Force confidence differentiation if the LLM gave equal scores
            bull_c = llm_result.bull.confidence
            bear_c = llm_result.bear.confidence
            if abs(bull_c - bear_c) < 0.10:
                if llm_result.winner == "bull":
                    bull_c, bear_c = max(bull_c, 0.65), min(bear_c, 0.50)
                elif llm_result.winner == "bear":
                    bull_c, bear_c = min(bull_c, 0.50), max(bear_c, 0.65)
                else:
                    # tie -> reduce both to "mixed conviction" zone
                    bull_c = bear_c = 0.50

            bull_thesis = DebateThesis(
                ticker=ticker,
                position="bull",
                thesis_statement=llm_result.bull.thesis_statement,
                arguments=llm_result.bull.arguments,
                catalysts=llm_result.bull.catalysts,
                risks=llm_result.bull.risks,
                rebuttal=llm_result.bull.rebuttal,
                derived_target=llm_result.bull.derived_target or None,
                derivation=llm_result.bull.derivation,
                confidence=bull_c,
                summary=llm_result.bull.summary,
            )
            bear_thesis = DebateThesis(
                ticker=ticker,
                position="bear",
                thesis_statement=llm_result.bear.thesis_statement,
                arguments=llm_result.bear.arguments,
                catalysts=llm_result.bear.catalysts,
                risks=llm_result.bear.risks,
                rebuttal=llm_result.bear.rebuttal,
                derived_target=llm_result.bear.derived_target or None,
                derivation=llm_result.bear.derivation,
                confidence=bear_c,
                summary=llm_result.bear.summary,
            )
            return (
                bull_thesis,
                bear_thesis,
                llm_result.convergence_notes,
                llm_result.divergence_notes,
            )

        except Exception as e:
            logger.error(f"[debate] LLM failed for {ticker}: {e}", exc_info=True)
            bull_thesis = DebateThesis(
                ticker=ticker,
                position="bull",
                thesis_statement="Unable to generate bull thesis.",
                summary="Debate LLM failed.",
            )
            bear_thesis = DebateThesis(
                ticker=ticker,
                position="bear",
                thesis_statement="Unable to generate bear thesis.",
                summary="Debate LLM failed.",
            )
            return bull_thesis, bear_thesis, [], []


debate_agent = DebateAgent()
