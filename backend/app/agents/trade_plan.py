"""Combined Trader+Strategy agent (TradePlan).

Replaces trader_agent + strategy_agent (2 LLM calls) with one call producing
scenarios and recommended risk parameters together. Eliminates the silent-failure
gap where Strategy ran on an empty trader output.
"""

import logging
from typing import Tuple
from app.agents.base import BaseAgent
from app.models.schemas import (
    TraderOutput,
    StrategyOutput,
    TradeScenario,
    LLMTradePlanOutput,
)
from app.llm.prompts import TRADE_PLAN_PROMPT
from app.utils.format import fmt_price, fmt_price_list

logger = logging.getLogger(__name__)


class TradePlanAgent(BaseAgent):
    name = "trade_plan"
    phase = 4

    async def collect_data(self, ticker: str, **kwargs) -> dict:
        return kwargs

    async def analyze(
        self, ticker: str, data: dict, **kwargs
    ) -> Tuple[TraderOutput, StrategyOutput]:
        market = data.get("phase1_data", {}).get("market")
        fundamentals = data.get("phase1_data", {}).get("fundamentals")
        research = data.get("research")
        portfolio_ctx = data.get("portfolio_context", "")

        current_price = market.current_price if market else 0
        beta_val = fundamentals.beta if fundamentals and fundamentals.beta else 1.0

        atr_range = "N/A"
        if market and market.bollinger_upper and market.bollinger_lower:
            atr_range = f"${(market.bollinger_upper - market.bollinger_lower):.2f}"

        valuation_assessment = (
            getattr(fundamentals, "valuation_assessment", "N/A")
            if fundamentals
            else "N/A"
        )
        pe_ratio = getattr(fundamentals, "pe_ratio", None) if fundamentals else None
        forward_pe = getattr(fundamentals, "forward_pe", None) if fundamentals else None
        fundamentals_summary = (
            getattr(fundamentals, "summary", "N/A") if fundamentals else "N/A"
        )

        portfolio_text = f"Portfolio Context: {portfolio_ctx}" if portfolio_ctx else ""

        prompt = TRADE_PLAN_PROMPT.format(
            ticker=ticker,
            current_price=fmt_price(current_price),
            long_probability=research.long_probability if research else 50,
            short_probability=research.short_probability if research else 50,
            confidence=research.confidence if research else 30,
            recommendation=research.recommendation if research else "hold",
            beta=f"{beta_val:.2f}",
            atr_range=atr_range,
            support_levels=(fmt_price_list(market.support_levels) if market else "N/A"),
            resistance_levels=(
                fmt_price_list(market.resistance_levels) if market else "N/A"
            ),
            portfolio_context=portfolio_text,
            catalysts=(
                ", ".join(research.key_factors[:3]) if research else "None identified"
            ),
            valuation_assessment=valuation_assessment or "N/A",
            pe_ratio=f"{pe_ratio:.1f}" if pe_ratio else "N/A",
            forward_pe=f"{forward_pe:.1f}" if forward_pe else "N/A",
            fundamentals_summary=fundamentals_summary or "N/A",
        )

        try:
            llm_result = await self.llm_structured(prompt, LLMTradePlanOutput)

            scenarios = [
                TradeScenario(
                    holding_period=s.holding_period,
                    entry_price=s.entry_price or current_price,
                    target_price=s.target_price,
                    stop_loss=s.stop_loss,
                    expected_return_pct=s.expected_return_pct,
                    expected_return_dollar=s.expected_return_dollar,
                    fees_estimate=s.fees_estimate,
                    tax_estimate=s.tax_estimate,
                    net_return=s.net_return,
                    risk_reward_ratio=s.risk_reward_ratio,
                    probability_of_profit=s.probability_of_profit,
                )
                for s in llm_result.scenarios
            ]

            trader_output = TraderOutput(
                ticker=ticker,
                current_price=current_price,
                scenarios=scenarios,
                best_scenario=llm_result.best_scenario,
                upcoming_catalysts=llm_result.upcoming_catalysts,
                summary=llm_result.trader_summary or "Trade scenarios generated.",
            )

            # Normalize position_pct units (decimal → percent) if needed
            agg_p = llm_result.aggressive_position_pct or 0
            con_p = llm_result.conservative_position_pct or 0
            rec_p = llm_result.recommended_position_pct or 0
            if max(agg_p, con_p, rec_p) < 1.0 and max(agg_p, con_p, rec_p) > 0:
                # Looks like decimals — scale to percent
                agg_p *= 100
                con_p *= 100
                rec_p *= 100

            # Recompute risk/reward from levels (don't trust LLM math)
            rr = llm_result.risk_reward_ratio
            if (
                llm_result.recommended_target
                and llm_result.recommended_stop_loss
                and current_price > llm_result.recommended_stop_loss
            ):
                upside = llm_result.recommended_target - current_price
                downside = current_price - llm_result.recommended_stop_loss
                if downside > 0:
                    rr = round(upside / downside, 2)

            strategy_output = StrategyOutput(
                ticker=ticker,
                aggressive_stop_loss=(
                    llm_result.aggressive_stop_loss or current_price * 0.95
                ),
                aggressive_target=(
                    llm_result.aggressive_target or current_price * 1.15
                ),
                aggressive_position_pct=agg_p or 10.0,
                aggressive_rationale=(
                    llm_result.aggressive_rationale
                    or "Aggressive sizing relies on continued upside momentum and accepts wider drawdown risk."
                ),
                conservative_stop_loss=(
                    llm_result.conservative_stop_loss or current_price * 0.93
                ),
                conservative_target=(
                    llm_result.conservative_target or current_price * 1.08
                ),
                conservative_position_pct=con_p or 5.0,
                conservative_rationale=(
                    llm_result.conservative_rationale
                    or "Conservative sizing prioritizes capital preservation with a tighter stop and smaller allocation."
                ),
                recommended_stop_loss=(
                    llm_result.recommended_stop_loss or current_price * 0.94
                ),
                recommended_target=(
                    llm_result.recommended_target or current_price * 1.10
                ),
                recommended_position_pct=rec_p or 7.0,
                risk_reward_ratio=rr or 1.5,
                summary=llm_result.strategy_summary
                or "Balanced risk parameters synthesized from aggressive and conservative views.",
            )
            return trader_output, strategy_output

        except Exception as e:
            logger.error(f"[trade_plan] LLM failed for {ticker}: {e}", exc_info=True)
            trader_output = TraderOutput(
                ticker=ticker,
                current_price=current_price,
                summary="TradePlan LLM failed.",
            )
            strategy_output = StrategyOutput(
                ticker=ticker,
                aggressive_stop_loss=current_price * 0.95,
                aggressive_target=current_price * 1.15,
                aggressive_position_pct=10.0,
                aggressive_rationale="Default aggressive parameters (LLM failed).",
                conservative_stop_loss=current_price * 0.92,
                conservative_target=current_price * 1.08,
                conservative_position_pct=5.0,
                conservative_rationale="Default conservative parameters (LLM failed).",
                recommended_stop_loss=current_price * 0.93,
                recommended_target=current_price * 1.10,
                recommended_position_pct=7.0,
                risk_reward_ratio=1.5,
                summary="TradePlan LLM failed. Using default risk parameters.",
            )
            return trader_output, strategy_output


trade_plan_agent = TradePlanAgent()
