"""LLM-as-judge thesis quality grader.

Runs AFTER the summary agent produces the final report. Independently
grades the THESIS (not the recommendation) on a 4-axis rubric:
specificity, falsifiability, evidence linkage, internal consistency.

Catches vague handwavy reasoning that deterministic sanity checks
cannot detect — e.g., "strong moat", "robust growth potential",
"well-positioned for the future". These are not arithmetic errors,
they're rigor failures, and need an LLM to evaluate.

The score does NOT change the recommendation directly. Instead it:
  - surfaces low-quality theses for human review via quality_flags
  - shaves confidence on theses scoring ≤ 4 / 10
"""

from __future__ import annotations

import logging
from typing import Optional

from app.agents.base import BaseAgent
from app.llm.prompts import THESIS_JUDGE_PROMPT
from app.models.schemas import FinalReport, LLMThesisJudgeOutput
from app.utils.format import fmt_price

logger = logging.getLogger(__name__)


def _format_action_plan(plan: list) -> str:
    if not plan:
        return "(no action plan)"
    lines = []
    for i, step in enumerate(plan[:6], 1):
        phase = getattr(step, "phase", "") or ""
        trigger = getattr(step, "trigger", "") or ""
        lines.append(f"{i}. {phase}: {trigger}"[:200])
    return "\n".join(lines)


class ThesisJudgeAgent(BaseAgent):
    name = "thesis_judge"
    phase = 5  # runs alongside / after summary

    async def collect_data(self, ticker: str, **kwargs) -> dict:
        return kwargs

    async def analyze(self, ticker: str, data: dict, **kwargs) -> LLMThesisJudgeOutput:
        report: Optional[FinalReport] = data.get("report")
        factor_scores = data.get("factor_scores") or {}

        if not report or not (report.investment_thesis or "").strip():
            return LLMThesisJudgeOutput(
                specificity_score=0,
                falsifiability_score=0,
                evidence_score=0,
                consistency_score=0,
                overall_score=0,
                weakest_link="No thesis provided to grade.",
                improvement_suggestion="Provide an investment thesis.",
            )

        catalysts: list[str] = []
        risks: list[str] = []
        if report.bull_thesis:
            catalysts.extend(report.bull_thesis.catalysts or [])
            risks.extend(report.bull_thesis.risks or [])
        if report.bear_thesis:
            risks.extend(report.bear_thesis.risks or [])
            catalysts.extend(report.bear_thesis.catalysts or [])
        if report.research and report.research.key_factors:
            catalysts.extend(report.research.key_factors[:4])

        catalysts_str = "\n".join(f"- {c}" for c in catalysts[:8]) or "(none)"
        risks_str = "\n".join(f"- {r}" for r in risks[:8]) or "(none)"

        prompt = THESIS_JUDGE_PROMPT.format(
            ticker=ticker,
            recommendation=report.recommendation,
            confidence=report.confidence or 0,
            current_price=fmt_price(report.current_price or 0),
            target_price=fmt_price(report.target_price or 0),
            stop_loss=fmt_price(report.stop_loss or 0),
            investment_thesis=(report.investment_thesis or "")[:1500],
            catalysts=catalysts_str[:1200],
            risks=risks_str[:1200],
            action_plan=_format_action_plan(report.action_plan or []),
            factor_summary=(factor_scores.get("summary") or "n/a")[:200],
        )

        try:
            result = await self.llm_structured(prompt, LLMThesisJudgeOutput)
            # Clamp scores to [0, 10]
            for f in (
                "specificity_score",
                "falsifiability_score",
                "evidence_score",
                "consistency_score",
                "overall_score",
            ):
                v = getattr(result, f, 0) or 0
                setattr(result, f, max(0, min(10, int(v))))
            return result
        except Exception as e:
            logger.warning(f"[thesis_judge] LLM failed for {ticker}: {e}")
            return LLMThesisJudgeOutput(
                specificity_score=0,
                falsifiability_score=0,
                evidence_score=0,
                consistency_score=0,
                overall_score=0,
                weakest_link="Thesis judge unavailable.",
                improvement_suggestion="",
            )


thesis_judge_agent = ThesisJudgeAgent()
