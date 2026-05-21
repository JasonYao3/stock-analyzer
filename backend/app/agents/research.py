import asyncio
import logging
import statistics
from collections import Counter
from app.agents.base import BaseAgent
from app.config import settings
from app.models.schemas import ResearchOutput, LLMResearchOutput
from app.llm.prompts import RESEARCH_AGENT_PROMPT
from app.utils.format import fmt_price, fmt_price_list

logger = logging.getLogger(__name__)


class ResearchAgent(BaseAgent):
    name = "research"
    phase = 3

    async def collect_data(self, ticker: str, **kwargs) -> dict:
        return kwargs

    async def analyze(self, ticker: str, data: dict, **kwargs) -> ResearchOutput:
        phase1 = data.get("phase1_data", {})
        market = phase1.get("market")
        news = phase1.get("news")
        social = phase1.get("social")
        fundamentals = phase1.get("fundamentals")
        bull = data.get("bull_thesis")
        bear = data.get("bear_thesis")
        convergence_notes = data.get("convergence_notes", []) or []
        divergence_notes = data.get("divergence_notes", []) or []
        portfolio_ctx = data.get("portfolio_context", "")

        current_price = market.current_price if market else 0

        portfolio_text = ""
        if portfolio_ctx:
            portfolio_text = f"\nPortfolio Context: {portfolio_ctx}"

        bull_args = (
            "\n".join(
                f"- {a}" for a in (bull.arguments if bull and bull.arguments else [])
            )
            or "N/A"
        )
        bear_args = (
            "\n".join(
                f"- {a}" for a in (bear.arguments if bear and bear.arguments else [])
            )
            or "N/A"
        )

        news_themes = (
            ", ".join(news.key_themes[:5]) if news and news.key_themes else "N/A"
        )

        prompt = RESEARCH_AGENT_PROMPT.format(
            ticker=ticker,
            current_price=fmt_price(current_price),
            bull_thesis=bull.thesis_statement if bull else "No bull thesis available.",
            bull_confidence=f"{bull.confidence * 100:.0f}%" if bull else "N/A",
            bull_arguments=bull_args,
            bull_catalysts=(
                ", ".join(bull.catalysts[:5]) if bull and bull.catalysts else "N/A"
            ),
            bull_rebuttal=(bull.rebuttal if bull else "N/A") or "N/A",
            bear_thesis=bear.thesis_statement if bear else "No bear thesis available.",
            bear_confidence=f"{bear.confidence * 100:.0f}%" if bear else "N/A",
            bear_arguments=bear_args,
            bear_catalysts=(
                ", ".join(bear.catalysts[:5]) if bear and bear.catalysts else "N/A"
            ),
            bear_rebuttal=(bear.rebuttal if bear else "N/A") or "N/A",
            convergence_notes=(
                "; ".join(convergence_notes) if convergence_notes else "N/A"
            ),
            divergence_notes=(
                "; ".join(divergence_notes) if divergence_notes else "N/A"
            ),
            trend=market.trend if market else "unknown",
            trend_strength=market.trend_strength if market else "unknown",
            rsi=market.rsi_14 if market else "N/A",
            macd_histogram=market.macd_histogram if market else "N/A",
            support_levels=(fmt_price_list(market.support_levels) if market else "N/A"),
            resistance_levels=(
                fmt_price_list(market.resistance_levels) if market else "N/A"
            ),
            news_sentiment=f"{news.overall_sentiment:.2f}" if news else "N/A",
            news_sentiment_label=news.sentiment_label if news else "N/A",
            news_themes=news_themes,
            social_sentiment=f"{social.sentiment_score:.2f}" if social else "N/A",
            social_sentiment_label=social.sentiment_label if social else "N/A",
            valuation_assessment=(
                fundamentals.valuation_assessment if fundamentals else "N/A"
            ),
            pe_ratio=fundamentals.pe_ratio if fundamentals else "N/A",
            forward_pe=fundamentals.forward_pe if fundamentals else "N/A",
            revenue_growth=fundamentals.revenue_growth if fundamentals else "N/A",
            earnings_growth=fundamentals.earnings_growth if fundamentals else "N/A",
            roe=fundamentals.roe if fundamentals else "N/A",
            profit_margin=fundamentals.profit_margin if fundamentals else "N/A",
            debt_to_equity=fundamentals.debt_to_equity if fundamentals else "N/A",
            fed_rate=fundamentals.fed_funds_rate if fundamentals else "N/A",
            cpi_trend=self._get_cpi_trend(fundamentals),
            market_regime=data.get("market_regime", "N/A"),
            risk_signals=data.get("risk_signals", "N/A"),
            sector_rotation=data.get("sector_rotation", "N/A"),
            revisions=data.get("revisions", "N/A"),
            earnings_quality=data.get("earnings_quality", "N/A"),
            portfolio_context=portfolio_text,
        )

        try:
            llm_result = await self._sampled_research(prompt)

            # Derived confidence cap — the LLM tends to over-anchor near 75-85
            # regardless of evidence. Cap by a mechanically-derived ceiling.
            derived_conf = self._derive_confidence(
                bull,
                bear,
                news,
                social,
                fundamentals,
                convergence_notes,
                divergence_notes,
            )
            capped_conf = min(llm_result.confidence or 0, derived_conf)
            if capped_conf < (llm_result.confidence or 0) - 1:
                logger.info(
                    f"[research] {ticker} confidence capped {llm_result.confidence:.0f} → {capped_conf:.0f} (derived={derived_conf:.0f})"
                )
            final_conf = capped_conf

            # Enforce hard rule: confidence < 60 → must be hold
            rec = llm_result.recommendation
            if final_conf < 60 and rec not in ("hold",):
                logger.info(
                    f"[research] {ticker} confidence {final_conf:.0f} < 60, forcing hold"
                )
                rec = "hold"

            # Enforce: data_cross_references must be non-empty — synthesize fallback
            xrefs = llm_result.data_cross_references
            if not xrefs:
                xrefs = self._synthesize_xrefs(market, news, social, fundamentals)

            return ResearchOutput(
                ticker=ticker,
                long_probability=llm_result.long_probability,
                short_probability=llm_result.short_probability,
                confidence=final_conf,
                recommendation=rec,
                key_factors=llm_result.key_factors,
                data_cross_references=xrefs,
                risk_level=llm_result.risk_level,
                summary=llm_result.summary,
            )
        except Exception as e:
            logger.error(f"[research] LLM failed for {ticker}: {e}", exc_info=True)
            return ResearchOutput(
                ticker=ticker,
                long_probability=50.0,
                short_probability=50.0,
                confidence=30.0,
                recommendation="hold",
                summary="LLM analysis failed. Defaulting to neutral.",
            )

    async def _sampled_research(self, prompt: str) -> LLMResearchOutput:
        """Self-consistency sampling for Research. Runs N parallel calls with
        temperature variance, medians numeric outputs (probabilities, confidence),
        and majority-votes the recommendation. Prose/lists come from the
        highest-confidence run whose recommendation matched the winning vote.

        N is controlled by `settings.research_samples`. Set to 1 to disable.
        """
        n = max(1, int(getattr(settings, "research_samples", 1)))
        if n == 1:
            return await self.llm_structured(prompt, LLMResearchOutput)

        temps = [0.2, settings.llm_temperature, 0.5, 0.4, 0.3][:n]
        results = await asyncio.gather(
            *[
                self.llm_structured(prompt, LLMResearchOutput, temperature=t)
                for t in temps
            ],
            return_exceptions=True,
        )
        ok = [r for r in results if isinstance(r, LLMResearchOutput)]
        if not ok:
            # All samples errored — propagate so outer try/except returns neutral fallback
            raise RuntimeError("All research samples failed")
        if len(ok) == 1:
            return ok[0]

        # Majority-vote recommendation; ties → highest confidence
        votes = Counter(r.recommendation for r in ok)
        top_rec, _ = votes.most_common(1)[0]
        matching = [r for r in ok if r.recommendation == top_rec]
        anchor = max(matching, key=lambda r: r.confidence or 0)

        # Median numerics — robust to outlier runs
        long_p = statistics.median([r.long_probability or 0 for r in ok])
        short_p = statistics.median([r.short_probability or 0 for r in ok])
        total = long_p + short_p
        if total > 0:
            long_p = round(long_p / total * 100, 2)
            short_p = round(short_p / total * 100, 2)
        conf = statistics.median([r.confidence or 0 for r in ok])

        logger.info(
            f"[research] self-consistency n={len(ok)} votes={dict(votes)} "
            f"picked={top_rec} conf={conf:.0f} long={long_p:.1f}"
        )

        return LLMResearchOutput(
            long_probability=long_p,
            short_probability=short_p,
            confidence=conf,
            recommendation=top_rec,
            key_factors=anchor.key_factors,
            data_cross_references=anchor.data_cross_references,
            risk_level=anchor.risk_level,
            summary=anchor.summary,
        )

    def _get_cpi_trend(self, fundamentals) -> str:
        if not fundamentals or not fundamentals.macro_indicators:
            return "N/A"
        for ind in fundamentals.macro_indicators:
            if ind.name == "cpi":
                if ind.change is not None and ind.previous:
                    yoy = (ind.change / ind.previous) * 100
                    return f"{yoy:+.2f}% MoM change"
        return "stable"

    @staticmethod
    def _synthesize_xrefs(market, news, social, fundamentals) -> list[str]:
        """When LLM forgets data_cross_references, build a minimal one from raw signals."""
        notes: list[str] = []
        if market and news:
            if market.trend == "bullish" and news.overall_sentiment > 0.2:
                notes.append(
                    "Technical (bullish trend) and News (positive sentiment) agree on near-term direction"
                )
            elif market.trend == "bearish" and news.overall_sentiment < -0.2:
                notes.append(
                    "Technical (bearish trend) and News (negative sentiment) both warn of downside"
                )
            elif market.trend == "bullish" and news.overall_sentiment < 0:
                notes.append(
                    "Technical (bullish trend) conflicts with News (negative sentiment) — direction unclear"
                )
        if fundamentals and market:
            if (
                fundamentals.valuation_assessment
                in ("overvalued", "significantly_overvalued")
                and market.trend == "bullish"
            ):
                notes.append(
                    "Fundamentals (overvalued) conflict with Technical (bullish trend) — momentum-driven rally"
                )
        if not notes:
            notes.append(
                "Insufficient signal convergence; treating as mixed-evidence environment"
            )
        return notes

    @staticmethod
    def _derive_confidence(
        bull,
        bear,
        news,
        social,
        fundamentals,
        convergence_notes: list,
        divergence_notes: list,
    ) -> float:
        """Mechanical confidence ceiling. Caps LLM over-anchoring near 75-85.

        Scale: 0-95. Floor is 35 (some signal always exists).
        Components:
          - Bull/bear thesis spread (wider spread = clearer call)
          - Signal convergence count (more agreeing signals = higher conf)
          - Data completeness (missing data lowers ceiling)
        """
        base = 50.0

        # 1. Thesis confidence spread: |bull - bear| in [0,1] → up to +20
        if bull and bear:
            bc = float(bull.confidence or 0.5)
            br = float(bear.confidence or 0.5)
            spread = abs(bc - br)  # 0..1
            base += spread * 30  # max +30

        # 2. Signal convergence vs divergence: net agrees → up to +15, disagrees → up to -20
        n_conv = len(convergence_notes or [])
        n_div = len(divergence_notes or [])
        base += min(n_conv, 3) * 5  # max +15
        base -= min(n_div, 4) * 5  # max -20

        # 3. Data completeness: each missing source -5
        for src in (news, social, fundamentals):
            if src is None:
                base -= 5

        return max(35.0, min(95.0, base))


research_agent = ResearchAgent()
