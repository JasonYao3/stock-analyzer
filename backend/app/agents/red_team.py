"""Adversarial red-team agent.

Runs AFTER research, with full knowledge of the IC's recommendation. Job
is to find the SINGLE most damaging fact the analysis missed or
underweighted — the "what would have to be true for this trade to be
catastrophically wrong in 90 days?" check.

Defends against confirmation bias: bull/bear/IC agents are paid to have
opinions; nobody upstream is paid to find the kill shot.
"""

from __future__ import annotations

import logging

from app.agents.base import BaseAgent
from app.llm.prompts import RED_TEAM_AGENT_PROMPT
from app.models.schemas import LLMRedTeamOutput
from app.utils.format import fmt_price

logger = logging.getLogger(__name__)


class RedTeamAgent(BaseAgent):
    name = "red_team"
    phase = 4  # runs alongside trader/strategy, before summary

    async def collect_data(self, ticker: str, **kwargs) -> dict:
        return kwargs

    async def analyze(self, ticker: str, data: dict, **kwargs) -> LLMRedTeamOutput:
        research = data.get("research")
        bull = data.get("bull_thesis")
        bear = data.get("bear_thesis")
        fundamentals = data.get("fundamentals")
        market = data.get("market")
        risk_signals = data.get("risk_signals") or {}
        earnings_quality = data.get("earnings_quality") or {}
        revisions = data.get("revisions") or {}
        edgar_8k = data.get("edgar_8k") or {}
        options_implied = data.get("options_implied") or {}
        macro_regime = data.get("macro_regime") or {}
        peer_comparison = data.get("peer_comparison") or {}

        if not research:
            return LLMRedTeamOutput(
                finding="Red team skipped — no research input.",
                severity="low",
                evidence="",
            )

        current_price = market.current_price if market else 0.0
        key_factors_str = (
            ", ".join(research.key_factors[:5]) if research.key_factors else "N/A"
        )

        prompt = RED_TEAM_AGENT_PROMPT.format(
            ticker=ticker,
            current_price=fmt_price(current_price),
            recommendation=research.recommendation,
            buy_probability=research.long_probability,
            confidence=research.confidence,
            key_factors=key_factors_str,
            bull_summary=(bull.summary if bull else "N/A")[:400],
            bear_summary=(bear.summary if bear else "N/A")[:400],
            fundamentals_summary=(fundamentals.summary if fundamentals else "N/A")[
                :400
            ],
            edgar_8k=(edgar_8k.get("summary") or "No 8-K data.")[:300],
            risk_signals=(risk_signals.get("summary") or "No risk signals.")[:300],
            earnings_quality=(earnings_quality.get("summary") or "N/A")[:200],
            revisions=(revisions.get("summary") or "N/A")[:200],
            peer_comparison=(peer_comparison.get("summary") or "N/A")[:300],
            options_implied=(options_implied.get("summary") or "N/A")[:200],
            macro_regime=(macro_regime.get("summary") or "N/A")[:150],
        )

        try:
            result = await self.llm_structured(prompt, LLMRedTeamOutput)
            # Normalize severity to known values
            sev = (result.severity or "low").strip().lower()
            if sev not in ("low", "med", "medium", "high"):
                sev = "low"
            if sev == "medium":
                sev = "med"
            result.severity = sev
            return result
        except Exception as e:
            logger.warning(f"[red_team] LLM failed for {ticker}: {e}")
            return LLMRedTeamOutput(
                finding="Red team analysis unavailable.",
                severity="low",
                evidence="",
            )


red_team_agent = RedTeamAgent()
