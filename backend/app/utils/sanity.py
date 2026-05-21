"""Deterministic post-Summary sanity validator.

Catches semantic errors that Pydantic type-checking misses:
- Risk/reward arithmetic mismatch
- Overall-score weighted-average mismatch
- buy + sell probabilities not summing to 100
- Position-size unit confusion (decimal vs percent)
- Action-plan price ordering (stop > entry for long recommendations)
- Empty rationale strings
- Trader / strategy agent silent failures

Each detected issue:
1. Is appended to `final_report.quality_flags` (so the UI can show a warning banner)
2. Is auto-corrected where the correct value can be derived deterministically
   (e.g. recompute R/R, recompute overall_score)
"""

from typing import Any, Optional
import logging

from app.models.schemas import (
    FinalReport,
    TraderOutput,
    StrategyOutput,
)

logger = logging.getLogger(__name__)

# Tolerance bands
_RR_TOLERANCE = 0.10  # 10%
_SCORE_TOLERANCE = 1.0  # 1 point
_PROB_TOLERANCE = 0.5  # 0.5%

# Scoring profile (Momentum, Value, Quality). Quality-weighted for long-horizon
# investor framing — quality compounds, momentum/value rotate. Override per call
# by passing `scoring_weights=(m, v, q)` to apply_sanity_checks.
SCORING_WEIGHTS_QUALITY_TILT = (0.20, 0.30, 0.50)
SCORING_WEIGHTS_BALANCED = (0.30, 0.30, 0.40)
DEFAULT_SCORING_WEIGHTS = SCORING_WEIGHTS_QUALITY_TILT


def apply_sanity_checks(
    report: FinalReport,
    trader: Optional[TraderOutput] = None,
    strategy: Optional[StrategyOutput] = None,
    scoring_weights: tuple[float, float, float] = DEFAULT_SCORING_WEIGHTS,
    risk_signals: Optional[dict] = None,
    sector_rotation: Optional[dict] = None,
    concentration: Optional[dict] = None,
    revisions: Optional[dict] = None,
    earnings_quality: Optional[dict] = None,
    atr: Optional[float] = None,
    edgar_8k: Optional[dict] = None,
    vol_regime: Optional[dict] = None,
    red_team: Optional[Any] = None,
    factor_scores: Optional[dict] = None,
    cross_asset: Optional[dict] = None,
) -> list[str]:
    """Mutate the report in place to fix arithmetic & unit errors. Return list of flags raised."""
    flags: list[str] = []

    # 1. Trader silent-failure detection ────────────────────────────────
    if trader is not None and (
        "failed" in (trader.summary or "").lower() or not trader.scenarios
    ):
        flags.append("trader_failed")
        # Without trader scenarios we cannot trust the buy recommendation strength
        if report.recommendation in ("buy", "strong_buy"):
            report.recommendation = "hold"
            flags.append("recommendation_downgraded_to_hold_due_to_trader_failure")

    # 2. Strategy rationale empty detection ──────────────────────────────
    if strategy is not None:
        if not (strategy.aggressive_rationale or "").strip():
            flags.append("strategy_aggressive_rationale_empty")
        if not (strategy.conservative_rationale or "").strip():
            flags.append("strategy_conservative_rationale_empty")

    # 3. Probability normalization ───────────────────────────────────────
    buy = report.buy_probability or 0
    sell = report.sell_probability or 0
    total = buy + sell
    if total > 0 and abs(total - 100.0) > _PROB_TOLERANCE:
        report.buy_probability = round(buy / total * 100, 2)
        report.sell_probability = round(sell / total * 100, 2)
        flags.append("probabilities_renormalized")

    # 4. Overall score weighted-average check ────────────────────────────
    w_m, w_v, w_q = scoring_weights
    expected_overall = (
        w_m * (report.momentum_score or 0)
        + w_v * (report.value_score or 0)
        + w_q * (report.quality_score or 0)
    )
    if abs((report.overall_score or 0) - expected_overall) > _SCORE_TOLERANCE:
        report.overall_score = round(expected_overall, 2)
        flags.append("overall_score_recomputed")

    # 5. Risk/reward ratio check ────────────────────────────────────────
    if (
        report.target_price
        and report.stop_loss
        and report.current_price
        and report.current_price > report.stop_loss
    ):
        upside = report.target_price - report.current_price
        downside = report.current_price - report.stop_loss
        if downside > 0:
            expected_rr = upside / downside
            if strategy is not None and strategy.risk_reward_ratio:
                err = abs(strategy.risk_reward_ratio - expected_rr) / max(
                    expected_rr, 0.01
                )
                if err > _RR_TOLERANCE:
                    strategy.risk_reward_ratio = round(expected_rr, 2)
                    flags.append("risk_reward_recomputed")

    # 6. Price-ordering: for long recommendations, stop_loss < current < target ─
    if report.recommendation in ("buy", "strong_buy") and report.current_price:
        if report.stop_loss and report.stop_loss >= report.current_price:
            flags.append("stop_loss_above_current_price")
        if report.target_price and report.target_price <= report.current_price:
            flags.append("target_below_current_price")

    # 6b. Sanity bounds on target/stop magnitudes ────────────────────────
    # Catches LLM hallucinations like "target $500 on a $50 stock with no
    # catalyst" or stops set so tight they trigger on normal noise.
    _check_target_stop_bounds(report, flags)

    # 6c. Risk/reward floor for buy recommendations ───────────────────────
    # A "buy" with R/R below 1.0 is asymmetric in the wrong direction —
    # you're risking more than you stand to gain. Downgrade to hold.
    if (
        report.recommendation in ("buy", "strong_buy")
        and report.target_price
        and report.stop_loss
        and report.current_price
        and report.current_price > report.stop_loss
    ):
        upside = report.target_price - report.current_price
        downside = report.current_price - report.stop_loss
        if downside > 0:
            rr = upside / downside
            if rr < 1.0:
                report.recommendation = "hold"
                flags.append(f"buy_downgraded_to_hold_rr_below_1:{rr:.2f}")

    # 6d. Probability ↔ recommendation coherence ──────────────────────────
    # Enforces a calibration grid so the verbal label matches the numbers.
    _enforce_probability_recommendation_grid(report, flags)

    # 7. Action plan ordering & unit consistency ─────────────────────────
    _check_action_plan(report, flags)

    # 8. Position size unit normalization ────────────────────────────────
    _normalize_position_units(report, strategy, flags)

    # 8b. Hard cap on recommended position size (concentration risk) ──────
    if strategy and (strategy.recommended_position_pct or 0) > 25.0:
        original = strategy.recommended_position_pct
        strategy.recommended_position_pct = 25.0
        flags.append(f"position_size_capped_25pct_was_{original:.1f}")

    # 9. Confidence vs recommendation rule ───────────────────────────────
    if (report.confidence or 0) < 60 and report.recommendation in (
        "strong_buy",
        "strong_sell",
    ):
        report.recommendation = (
            "buy" if report.recommendation == "strong_buy" else "sell"
        )
        flags.append("strong_recommendation_downgraded_low_confidence")

    # 10. Earnings-window risk gate ───────────────────────────────────────
    # Earnings gaps regularly blow through stops by 10-20%. If an earnings
    # event is imminent, flag it loudly and (for buy calls) trim conviction.
    _check_earnings_window(report, strategy, flags)

    # 11. Insider, short, range-position, rotation, concentration ────────
    _check_risk_signals(report, strategy, risk_signals, flags)
    _check_sector_rotation(report, sector_rotation, flags)
    _check_concentration(report, strategy, concentration, flags)

    # 12. Revisions momentum gate ─────────────────────────────────────────
    _check_revisions(report, revisions, flags)

    # 13. Earnings quality (Sloan accruals) gate ──────────────────────────
    _check_earnings_quality(report, earnings_quality, flags)

    # 14. ATR-based position sizing override ─────────────────────────────
    _check_atr_position_size(report, strategy, atr, flags)
    # 15. SEC 8-K red-flag / high-signal gate ──────────────────
    _check_edgar_8k(report, edgar_8k, flags)
    # 16. Realized-vol regime gate — shrink position & widen stop when vol is in the top decile
    _check_vol_regime(report, strategy, vol_regime, flags)
    # 17. Red-team kill-shot gate — high-severity findings cap confidence and force hold
    _check_red_team(report, red_team, flags)
    # 18. Factor decomposition gate — flag when LLM thesis disagrees with the
    #     orthogonal Q/V/M/LV read on the name
    _check_factor_scores(report, factor_scores, flags)
    # 19. Cross-asset stress gate — HY credit spreads + yield curve leading
    #     indicator of equity drawdowns
    _check_cross_asset(report, cross_asset, flags)
    if flags:
        logger.info(
            f"[sanity] {report.ticker} raised {len(flags)} flag(s): {', '.join(flags)}"
        )
    return flags


def _check_action_plan(report: FinalReport, flags: list[str]) -> None:
    """Detect plans that say 'add at $X' when X is below stop loss, etc."""
    if not report.action_plan or not report.stop_loss:
        return
    stop = report.stop_loss
    for step in report.action_plan:
        # Try to extract a $ price from the trigger string
        price = _extract_price(step.trigger)
        if price is None:
            continue
        action_lower = (step.action or "").lower()
        if (
            "add" in action_lower or "buy" in action_lower or "enter" in action_lower
        ) and price < stop:
            flags.append(f"action_plan_entry_below_stop:{step.phase}")
            break


def _extract_price(text: str) -> Optional[float]:
    """Pull the first price-like value out of a trigger string.

    Requires either a `$` prefix or the word `price`/`level`/`target`/`stop`
    near the number to avoid picking up EPS, ratios, percentages, or volume
    counts (e.g. 'EPS 2.45', 'RSI above 70', 'P/E of 18').
    """
    if not text:
        return None
    import re

    # Prefer explicit $-prefixed numbers
    m = re.search(r"\$\s*(\d+(?:,\d{3})*(?:\.\d+)?)", text)
    if m:
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            return None

    # Fallback: number that immediately follows a price-y word
    m = re.search(
        r"\b(?:price|level|target|stop|support|resistance|close[ds]?|trades?|reaches|above|below)\s+(?:at\s+|of\s+|to\s+)?(\d+(?:,\d{3})*(?:\.\d+)?)",
        text,
        re.IGNORECASE,
    )
    if m:
        try:
            val = float(m.group(1).replace(",", ""))
            # Reject obvious non-prices: <1 (ratios) or RSI-ish 0-100 when paired with "RSI"
            if "rsi" in text.lower() and val <= 100:
                return None
            return val
        except ValueError:
            return None

    return None


def _normalize_position_units(
    report: FinalReport, strategy: Optional[StrategyOutput], flags: list[str]
) -> None:
    """If action_plan positions are in decimal (0.05) but strategy uses percent (5.0),
    re-scale them to a consistent percent convention."""
    if not report.action_plan:
        return

    # Reference: take the larger of strategy positions; if all < 1 we're in decimal
    ref_pcts = []
    if strategy:
        ref_pcts = [
            strategy.aggressive_position_pct or 0,
            strategy.conservative_position_pct or 0,
            strategy.recommended_position_pct or 0,
        ]

    max_action = max((s.position_pct or 0) for s in report.action_plan)
    max_ref = max(ref_pcts) if ref_pcts else 0

    # Case: action_plan uses decimal (e.g. 0.05) but strategy uses percent (e.g. 5)
    if max_action > 0 and max_action < 1.0 and max_ref >= 1.0:
        for step in report.action_plan:
            step.position_pct = round((step.position_pct or 0) * 100, 2)
        flags.append("action_plan_position_units_rescaled_to_percent")


# ── Bounds & coherence helpers ──────────────────────────────────────────
# Long-horizon investor heuristics — tunable but conservative defaults.
# Target upside cap: catches LLMs that hallucinate 200%+ targets on names with
# no catalyst story. 60% is generous for a 6-12mo horizon; tweak per portfolio.
_MAX_TARGET_UPSIDE_PCT = 60.0
_MIN_TARGET_UPSIDE_PCT = 3.0  # below this isn't worth the trade
_MAX_STOP_DOWNSIDE_PCT = 25.0  # stops wider than this aren't really stops
_MIN_STOP_DOWNSIDE_PCT = 2.0  # tighter than this gets noise-stopped


def _check_target_stop_bounds(report: FinalReport, flags: list[str]) -> None:
    """Flag (don't auto-correct) outlandish target/stop magnitudes.

    Auto-correcting prices is dangerous — we don't know which side the LLM
    got wrong. Flagging surfaces it in the UI quality_flags banner so the
    user knows to read the report skeptically.
    """
    cp = report.current_price or 0
    if cp <= 0:
        return

    if report.target_price and report.target_price > cp:
        upside_pct = (report.target_price - cp) / cp * 100
        if upside_pct > _MAX_TARGET_UPSIDE_PCT:
            flags.append(f"target_upside_outlier:{upside_pct:.0f}pct")
        elif upside_pct < _MIN_TARGET_UPSIDE_PCT and report.recommendation in (
            "buy",
            "strong_buy",
        ):
            flags.append(f"target_upside_too_thin_for_buy:{upside_pct:.1f}pct")

    if report.stop_loss and report.stop_loss < cp:
        downside_pct = (cp - report.stop_loss) / cp * 100
        if downside_pct > _MAX_STOP_DOWNSIDE_PCT:
            flags.append(f"stop_loss_too_wide:{downside_pct:.0f}pct")
        elif downside_pct < _MIN_STOP_DOWNSIDE_PCT:
            flags.append(f"stop_loss_too_tight:{downside_pct:.1f}pct")


# Calibration grid — verbal recommendation must align with the probability.
# Treat as soft enforcement: if mismatched, downgrade to the next-weaker label
# that DOES match the probability. We never *upgrade* (that would manufacture
# conviction).
_PROB_TO_REC_FLOOR = {
    "strong_buy": 70.0,
    "buy": 55.0,
    "hold": 45.0,  # holds tolerate 45-55 buy_prob
    "sell": 55.0,  # sell = sell_prob >= 55
    "strong_sell": 70.0,
}


def _enforce_probability_recommendation_grid(
    report: FinalReport, flags: list[str]
) -> None:
    """If the recommendation label doesn't match its required probability floor,
    downgrade to the strongest label that the probabilities support.

    Examples:
      strong_buy with buy_prob=62 → buy (62 >= 55, but < 70)
      buy with buy_prob=51        → hold (51 < 55)
      sell with sell_prob=48      → hold
    """
    rec = report.recommendation
    buy_p = report.buy_probability or 0
    sell_p = report.sell_probability or 0

    if rec == "strong_buy" and buy_p < _PROB_TO_REC_FLOOR["strong_buy"]:
        report.recommendation = "buy" if buy_p >= _PROB_TO_REC_FLOOR["buy"] else "hold"
        flags.append(
            f"recommendation_grid_downgrade:strong_buy→{report.recommendation}"
            f"_buy_prob_{buy_p:.0f}"
        )
    elif rec == "buy" and buy_p < _PROB_TO_REC_FLOOR["buy"]:
        report.recommendation = "hold"
        flags.append(f"recommendation_grid_downgrade:buy→hold_buy_prob_{buy_p:.0f}")
    elif rec == "strong_sell" and sell_p < _PROB_TO_REC_FLOOR["strong_sell"]:
        report.recommendation = (
            "sell" if sell_p >= _PROB_TO_REC_FLOOR["sell"] else "hold"
        )
        flags.append(
            f"recommendation_grid_downgrade:strong_sell→{report.recommendation}"
            f"_sell_prob_{sell_p:.0f}"
        )
    elif rec == "sell" and sell_p < _PROB_TO_REC_FLOOR["sell"]:
        report.recommendation = "hold"
        flags.append(f"recommendation_grid_downgrade:sell→hold_sell_prob_{sell_p:.0f}")


# Earnings event risk windows — within these windows, a stock can gap
# 10-20% on the print, blowing through normal swing-trade stops.
_EARNINGS_IMMINENT_DAYS = 7  # high risk; flag loudly + trim conviction
_EARNINGS_NEAR_DAYS = 21  # moderate; flag only
# When earnings imminent, widen stops to absorb typical earnings move so
# investors don't get noise-stopped on the report. Conservative 1.5x.
_EARNINGS_STOP_WIDEN_FACTOR = 1.5


def _check_earnings_window(
    report: FinalReport, strategy: Optional[StrategyOutput], flags: list[str]
) -> None:
    """Earnings-event risk gate.

    A "buy" with a normal 5% stop loss is meaningless when earnings are in 3
    days — the typical earnings-move IQR for large-cap stocks is 5-8%, and
    tails extend to 15%+. We do three things:

    1. Flag the proximity in `quality_flags` (UI surfaces an earnings warning)
    2. If <=7d out: trim confidence by 10pts and downgrade `strong_buy`/`strong_sell`
       to `buy`/`sell` — the event risk swamps the analytical signal
    3. Widen stop_loss by 1.5x so a normal earnings move doesn't trigger it.
       Strategy.aggressive_stop is similarly widened.
    """
    fa = report.fundamentals_analysis
    if fa is None or not fa.next_earnings_date:
        return

    from datetime import datetime, date

    try:
        ed = datetime.strptime(fa.next_earnings_date, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return

    today = date.today()
    days_to = (ed - today).days
    if days_to < 0:
        return  # earnings already happened; the date is just stale data

    if days_to <= _EARNINGS_IMMINENT_DAYS:
        flags.append(f"earnings_imminent:{days_to}d")

        # Trim conviction — event risk dominates fundamentals/technicals here
        if report.confidence:
            report.confidence = max(30.0, report.confidence - 10.0)

        # Downgrade "strong" labels — never take a strong stance into earnings
        if report.recommendation == "strong_buy":
            report.recommendation = "buy"
            flags.append("strong_buy_downgraded_pre_earnings")
        elif report.recommendation == "strong_sell":
            report.recommendation = "sell"
            flags.append("strong_sell_downgraded_pre_earnings")

        # Widen stops to absorb the expected earnings move
        cp = report.current_price or 0
        if cp > 0 and report.stop_loss and report.stop_loss < cp:
            original_stop = report.stop_loss
            downside = cp - original_stop
            new_stop = round(cp - (downside * _EARNINGS_STOP_WIDEN_FACTOR), 2)
            if new_stop < original_stop and new_stop > 0:
                report.stop_loss = new_stop
                flags.append(
                    f"stop_widened_pre_earnings:${original_stop:.2f}→${new_stop:.2f}"
                )
        if (
            strategy
            and cp > 0
            and strategy.recommended_stop_loss
            and strategy.recommended_stop_loss < cp
        ):
            orig = strategy.recommended_stop_loss
            ds = cp - orig
            new = round(cp - (ds * _EARNINGS_STOP_WIDEN_FACTOR), 2)
            if new < orig and new > 0:
                strategy.recommended_stop_loss = new

    elif days_to <= _EARNINGS_NEAR_DAYS:
        flags.append(f"earnings_near:{days_to}d")


# Risk signal thresholds ─────────────────────────────────────────────
_SHORT_PCT_HIGH = 15.0  # >15% of float short = squeeze/distress watch
_RANGE_NEAR_HIGH = 90.0  # at/above this % of 52w range = stretched
_RANGE_NEAR_LOW = 10.0  # at/below = breaking down or bottoming


def _check_risk_signals(
    report: FinalReport,
    strategy: Optional[StrategyOutput],
    risk_signals: Optional[dict],
    flags: list[str],
) -> None:
    """Insider cluster activity, short interest, 52w range positioning.

    These are deterministic risk flags. We don't auto-mutate the
    recommendation (LLM already weighed them via the research prompt), but
    we do raise visible quality_flags and bump confidence down for the
    egregious cases (very high short + stretched range = setup for sharp
    drawdown if news disappoints).
    """
    if not risk_signals:
        return

    # ── Insider cluster ─────────────────────────────────────────────
    sig = risk_signals.get("insider_signal")
    if sig == "cluster_buy":
        buys = risk_signals.get("insider_buys_90d") or 0
        flags.append(f"insider_cluster_buy:{buys}_buys_90d")
    elif sig == "cluster_sell":
        sells = risk_signals.get("insider_sells_90d") or 0
        flags.append(f"insider_cluster_sell:{sells}_sells_90d")
        # Cluster selling under a buy recommendation deserves a small confidence haircut
        if report.recommendation in ("buy", "strong_buy") and report.confidence:
            report.confidence = max(40.0, report.confidence - 5.0)

    # ── Insider conviction score (role-weighted, dollar-scaled) ─────
    # Catches the asymmetric signal that pure count-based cluster checks miss:
    # one $20M CEO purchase ≫ 8 routine director 10b5-1 sells.
    iscore = risk_signals.get("insider_score")
    if isinstance(iscore, (int, float)):
        if iscore >= 40:
            flags.append(f"insider_high_conviction_buy:score={iscore:+.0f}")
            # Bump confidence modestly under buy (don't compound w/ cluster flag)
            if (
                report.recommendation in ("buy", "strong_buy")
                and report.confidence
                and sig != "cluster_buy"
            ):
                report.confidence = min(95.0, report.confidence + 3.0)
        elif iscore <= -40:
            flags.append(f"insider_high_conviction_sell:score={iscore:+.0f}")
            if (
                report.recommendation in ("buy", "strong_buy")
                and report.confidence
                and sig != "cluster_sell"
            ):
                report.confidence = max(40.0, report.confidence - 5.0)

    # ── Short interest ──────────────────────────────────────────────
    spf = risk_signals.get("short_pct_float")
    if isinstance(spf, (int, float)) and spf >= _SHORT_PCT_HIGH:
        flags.append(f"high_short_interest:{spf:.1f}pct_float")
        # High SI under a SELL is dangerous (squeeze risk)
        if report.recommendation in ("sell", "strong_sell") and report.confidence:
            report.confidence = max(40.0, report.confidence - 10.0)
            flags.append("sell_recommendation_short_squeeze_risk")

    # ── Classic squeeze setup (≥15% short + ≥5 DTC) ────────────────
    if risk_signals.get("squeeze_setup"):
        dtc = risk_signals.get("days_to_cover")
        dtc_str = f"_{dtc:.1f}d" if dtc else ""
        flags.append(f"squeeze_setup{dtc_str}")

    # ── Short interest BUILDING (60d delta ≥ +5pp) ─────────────────
    # The trajectory matters more than the level. Bears are piling on; a
    # buy here must explicitly address what they see.
    if risk_signals.get("short_interest_building"):
        delta = risk_signals.get("short_pct_change_60d") or 0
        flags.append(f"short_interest_building:Δ60d={delta:+.1f}pp")
        if report.recommendation in ("buy", "strong_buy") and report.confidence:
            report.confidence = max(40.0, report.confidence - 5.0)

    # ── 52-week range positioning ───────────────────────────────────
    rp = risk_signals.get("pct_of_52w_range")
    pos = risk_signals.get("range_position")
    if isinstance(rp, (int, float)):
        cp = report.current_price or 0
        if rp >= _RANGE_NEAR_HIGH and report.recommendation in ("buy", "strong_buy"):
            flags.append(f"range_near_52w_high:{rp:.0f}pct")
            # Tighten stop for buys at the highs — less downside cushion. Cap
            # the stop at no more than 7% below current price (typical breakout
            # stop). If existing stop is wider, narrow it.
            if cp > 0 and report.stop_loss and report.stop_loss < cp:
                max_drawdown = cp * 0.07
                tight_stop = round(cp - max_drawdown, 2)
                if report.stop_loss < tight_stop:
                    orig = report.stop_loss
                    report.stop_loss = tight_stop
                    flags.append(
                        f"stop_tightened_near_52w_high:${orig:.2f}→${tight_stop:.2f}"
                    )
                if strategy and strategy.recommended_stop_loss:
                    if strategy.recommended_stop_loss < tight_stop:
                        strategy.recommended_stop_loss = tight_stop
        elif rp <= _RANGE_NEAR_LOW:
            flags.append(f"range_near_52w_low:{rp:.0f}pct")
        elif pos and pos != "unknown":
            # Just record positional context, no mutation
            pass


def _check_sector_rotation(
    report: FinalReport,
    sector_rotation: Optional[dict],
    flags: list[str],
) -> None:
    """Haircut confidence for bullish calls in lagging sectors (and vice versa).

    Sector rotation is one of the most robust signals for relative
    performance. A "buy" on a leader in a lagging sector is fighting two
    headwinds (the tape AND the sector); deserves visible flag + small
    conviction haircut.
    """
    if not sector_rotation:
        return
    sig = sector_rotation.get("rotation_signal")
    rel3 = sector_rotation.get("relative_3m_pct")
    if not sig or sig == "unknown":
        return

    if sig == "lagging" and report.recommendation in ("buy", "strong_buy"):
        flags.append(
            f"buy_in_lagging_sector:{rel3:+.1f}pct_3m"
            if rel3 is not None
            else "buy_in_lagging_sector"
        )
        if report.confidence:
            report.confidence = max(40.0, report.confidence - 5.0)
        # If the gap is severe (-10%+), downgrade strong_buy
        if rel3 is not None and rel3 <= -10 and report.recommendation == "strong_buy":
            report.recommendation = "buy"
            flags.append("strong_buy_downgraded_severe_sector_lag")
    elif sig == "rolling_over" and report.recommendation in ("buy", "strong_buy"):
        # Acceleration of weakness — both 1m AND 3m are negative. Worse
        # than plain lagging (the sector is getting worse, not flat-bad).
        rel1 = sector_rotation.get("relative_1m_pct")
        flags.append(
            f"buy_in_rolling_over_sector:1m={rel1:+.1f}%,3m={rel3:+.1f}%"
            if rel1 is not None and rel3 is not None
            else "buy_in_rolling_over_sector"
        )
        if report.confidence:
            report.confidence = max(40.0, report.confidence - 8.0)
        if report.recommendation == "strong_buy":
            report.recommendation = "buy"
            flags.append("strong_buy_downgraded_sector_rolling_over")
    elif sig == "leading" and report.recommendation in ("sell", "strong_sell"):
        flags.append(
            f"sell_in_leading_sector:{rel3:+.1f}pct_3m"
            if rel3 is not None
            else "sell_in_leading_sector"
        )
        if report.confidence:
            report.confidence = max(40.0, report.confidence - 5.0)


def _check_concentration(
    report: FinalReport,
    strategy: Optional[StrategyOutput],
    concentration: Optional[dict],
    flags: list[str],
) -> None:
    """Sector concentration in the existing portfolio.

    If the user already holds 3+ names in this sector, raise a flag and
    cap position size to limit additional concentration risk.
    """
    if not concentration:
        return
    cnt = concentration.get("same_sector_count") or 0
    if cnt >= 3:
        flags.append(f"sector_concentration:{cnt}_existing_holdings")
        # Cap position size for new buys to limit additional concentration
        if (
            report.recommendation in ("buy", "strong_buy")
            and strategy is not None
            and strategy.recommended_position_pct > 10.0
        ):
            orig = strategy.recommended_position_pct
            strategy.recommended_position_pct = 10.0
            flags.append(f"position_capped_concentration:{orig:.1f}pct→10pct")
    if concentration.get("already_held"):
        flags.append("already_in_portfolio")


def _check_revisions(
    report: FinalReport,
    revisions: Optional[dict],
    flags: list[str],
) -> None:
    """Estimate-revisions momentum gate.

    STRONG_DOWN net revisions (consensus being slashed in real time) is one
    of the highest-Sharpe bearish signals. Fighting it on a buy thesis
    requires an exceptional ticker-specific catalyst — when the model has
    not produced one, downgrade conviction.
    """
    if not revisions:
        return
    sig = (revisions.get("revisions_signal") or "").lower()
    net = revisions.get("fy0_net_revisions_pct")
    beat_rate = revisions.get("surprise_beat_rate")

    if sig == "strong_down" and report.recommendation in ("buy", "strong_buy"):
        if report.recommendation == "strong_buy":
            report.recommendation = "buy"
            flags.append(
                f"strong_buy_downgraded_revisions_strong_down:{net:+.0f}%"
                if net is not None
                else "strong_buy_downgraded_revisions_strong_down"
            )
        if report.confidence:
            report.confidence = max(0.0, report.confidence - 5.0)
            flags.append("confidence_-5_revisions_strong_down")
    elif sig == "down" and report.recommendation == "strong_buy":
        flags.append("revisions_negative_on_strong_buy")

    # Chronic guidance-miss flag (independent of revisions trend)
    if beat_rate is not None and beat_rate < 50.0:
        flags.append(f"surprise_beat_rate_low:{beat_rate:.0f}%")


def _check_earnings_quality(
    report: FinalReport,
    earnings_quality: Optional[dict],
    flags: list[str],
) -> None:
    """Sloan accruals + FCF/NI gate.

    Aggressive accruals (NI >> CFO) historically predicts negative
    forward returns and earnings restatements. We penalize buy
    recommendations sized on inflated earnings.
    """
    if not earnings_quality:
        return
    tier = (earnings_quality.get("accruals_tier") or "").lower()
    accruals = earnings_quality.get("accruals_ratio")
    fcf_ni = earnings_quality.get("fcf_to_ni_ratio")

    if tier == "very_aggressive":
        if accruals is not None:
            flags.append(f"accruals_very_aggressive:{accruals:+.2f}")
        else:
            flags.append("accruals_very_aggressive")
        if report.recommendation in ("buy", "strong_buy") and report.confidence:
            report.confidence = max(0.0, report.confidence - 5.0)
            flags.append("confidence_-5_accruals_very_aggressive")
    elif tier == "aggressive" and report.recommendation == "strong_buy":
        flags.append(
            f"accruals_aggressive_on_strong_buy:{accruals:+.2f}"
            if accruals is not None
            else "accruals_aggressive_on_strong_buy"
        )

    if (
        fcf_ni is not None
        and fcf_ni < 0.5
        and report.recommendation
        in (
            "buy",
            "strong_buy",
        )
    ):
        flags.append(f"fcf_ni_low:{fcf_ni:.2f}x")


def _check_atr_position_size(
    report: FinalReport,
    strategy: Optional["StrategyOutput"],
    atr: Optional[float],
    flags: list[str],
) -> None:
    """Volatility-aware position sizing override.

    Risk-per-trade rule: never lose more than ~1% of account on a single
    position. With a $100k baseline, that is $1,000 of risk. Required
    position size = $1,000 / (entry - stop). If the LLM-recommended
    position pct implies more risk than that, cap it.

    We use max(entry-stop, ATR) as the per-share risk to account for
    the fact that real-world fills tend to slip ~1 ATR past the stop on
    gap moves.
    """
    if (
        strategy is None
        or not strategy.recommended_position_pct
        or not report.current_price
        or not report.stop_loss
        or report.recommendation not in ("buy", "strong_buy")
    ):
        return
    entry = report.current_price
    stop = report.stop_loss
    if stop >= entry:
        return  # already flagged elsewhere
    per_share_risk = max(entry - stop, atr or 0.0)
    if per_share_risk <= 0:
        return
    # $100k baseline, 1% per-trade risk → $1,000
    account = 100_000.0
    risk_budget = account * 0.01
    max_shares = risk_budget / per_share_risk
    max_notional = max_shares * entry
    max_pct = (max_notional / account) * 100.0
    # Floor at 1% — never recommend a position so tiny it is not worth taking
    max_pct = max(1.0, min(max_pct, 25.0))

    orig = strategy.recommended_position_pct
    if orig > max_pct + 0.5:  # 0.5pct tolerance to avoid noisy flags
        strategy.recommended_position_pct = round(max_pct, 1)
        atr_str = f"atr={atr:.2f}" if atr else "atr=n/a"
        flags.append(f"position_capped_atr:{orig:.1f}pct→{max_pct:.1f}pct ({atr_str})")


def _check_edgar_8k(
    report: FinalReport,
    edgar_8k: Optional[dict],
    flags: list[str],
) -> None:
    """SEC 8-K material-event gate.

    RED-FLAG items (non-reliance on prior financials = restatement, auditor
    change, delisting notice) are NEVER compatible with a buy thesis —
    downgrade to hold and trim confidence sharply. HIGH-SIGNAL items (M&A,
    exec change, material contract) are surfaced as flags but don't auto-
    downgrade; the LLM should already have weighed them via the prompt.
    """
    if not edgar_8k:
        return
    if edgar_8k.get("has_red_flag"):
        flags.append("edgar_8k_red_flag")
        if report.recommendation in ("buy", "strong_buy"):
            orig = report.recommendation
            report.recommendation = "hold"
            flags.append(f"downgraded_{orig}_to_hold_edgar_red_flag")
            if report.confidence:
                report.confidence = max(20.0, report.confidence - 15.0)
                flags.append("confidence_-15_edgar_red_flag")
    elif edgar_8k.get("has_high_signal"):
        flags.append("edgar_8k_high_signal")


def _check_vol_regime(
    report: FinalReport,
    strategy: Optional["StrategyOutput"],
    vol_regime: Optional[dict],
    flags: list[str],
) -> None:
    """Realized-vol regime gate.

    When 21d realized vol sits in the top decile of its trailing 252d
    distribution, the tape is expanding — normal-sized positions get
    chopped and normal stops get gunned. Halve max position pct for
    `high`, third it for `extreme`, and widen the stop by 1.25x / 1.5x
    respectively (only for long recommendations).
    """
    if not vol_regime:
        return
    regime = vol_regime.get("regime")
    if regime not in ("high", "extreme"):
        return
    pct = vol_regime.get("percentile")
    pct_str = f"{pct:.0f}p" if pct is not None else "?"
    flags.append(f"vol_regime_{regime}:{pct_str}")

    pos_divisor = 2.0 if regime == "high" else 3.0
    stop_widen = 1.25 if regime == "high" else 1.5

    if strategy and strategy.recommended_position_pct:
        orig_pos = strategy.recommended_position_pct
        new_pos = max(0.5, round(orig_pos / pos_divisor, 1))
        if new_pos < orig_pos - 0.4:
            strategy.recommended_position_pct = new_pos
            flags.append(
                f"position_shrunk_vol_regime:{orig_pos:.1f}pct→{new_pos:.1f}pct"
            )

    # Widen stop only for long recs (selling already gets a tight cover above)
    if (
        report.recommendation in ("buy", "strong_buy")
        and report.current_price
        and report.stop_loss
    ):
        cp = report.current_price
        stop = report.stop_loss
        if stop < cp:
            current_drawdown = cp - stop
            wider_drawdown = current_drawdown * stop_widen
            new_stop = round(cp - wider_drawdown, 2)
            if new_stop < stop - 0.01:
                report.stop_loss = new_stop
                flags.append(f"stop_widened_vol_regime:${stop:.2f}→${new_stop:.2f}")
                if (
                    strategy
                    and strategy.recommended_stop_loss
                    and strategy.recommended_stop_loss > new_stop
                ):
                    strategy.recommended_stop_loss = new_stop


def _check_red_team(
    report: FinalReport,
    red_team: Optional[Any],
    flags: list[str],
) -> None:
    """Red-team kill-shot gate.

    HIGH severity = a fact serious enough to force a re-rating in 90 days
    (restatement, fraud, debt covenant breach, regulatory action). Must
    cap confidence and downgrade buy → hold. The LLM also receives prompt
    RULE 13 telling it to cite the finding in risks; this is the
    belt-and-suspenders enforcement.
    """
    if not red_team:
        return
    severity = (getattr(red_team, "severity", "") or "").lower()
    finding = getattr(red_team, "finding", "") or ""
    if not finding or "unavailable" in finding.lower() or "skipped" in finding.lower():
        return

    if severity == "high":
        flags.append("red_team_high_severity")
        if report.recommendation in ("buy", "strong_buy"):
            orig = report.recommendation
            report.recommendation = "hold"
            flags.append(f"downgraded_{orig}_to_hold_red_team")
        if report.confidence and report.confidence > 65:
            report.confidence = 65.0
            flags.append("confidence_capped_65_red_team_high")
    elif severity == "med":
        flags.append("red_team_med_severity")
        if report.confidence and report.confidence > 75:
            report.confidence = 75.0
            flags.append("confidence_capped_75_red_team_med")


def _check_factor_scores(
    report: FinalReport,
    factor_scores: Optional[dict],
    flags: list[str],
) -> None:
    """Factor decomposition gate.

    The orthogonal Q/V/M/LV read is an independent second opinion. If the
    LLM says "buy" but the composite factor read is ≤ -1.0σ across the
    factors, that's a real disagreement worth flagging — and shaving a
    little confidence so the user sees it on the conviction bar.

    Conversely, a buy with composite ≥ +1.0σ is factor-confirmed; bump
    confidence modestly. Sells get the symmetric treatment.
    """
    if not factor_scores:
        return
    composite = factor_scores.get("composite")
    if composite is None:
        return

    rec = report.recommendation
    if rec in ("buy", "strong_buy"):
        if composite <= -1.0:
            flags.append(f"factor_disagrees_with_buy:composite={composite:+.2f}σ")
            if report.confidence:
                report.confidence = max(40.0, report.confidence - 5.0)
            # Severe disagreement (composite ≤ -1.5σ) on a strong_buy → downgrade
            if composite <= -1.5 and rec == "strong_buy":
                report.recommendation = "buy"
                flags.append("strong_buy_downgraded_factor_disagreement")
        elif composite >= 1.0:
            flags.append(f"factor_confirms_buy:composite={composite:+.2f}σ")
            if report.confidence:
                report.confidence = min(95.0, report.confidence + 3.0)
    elif rec in ("sell", "strong_sell"):
        if composite >= 1.0:
            flags.append(f"factor_disagrees_with_sell:composite={composite:+.2f}σ")
            if report.confidence:
                report.confidence = max(40.0, report.confidence - 5.0)
        elif composite <= -1.0:
            flags.append(f"factor_confirms_sell:composite={composite:+.2f}σ")
            if report.confidence:
                report.confidence = min(95.0, report.confidence + 3.0)


def _check_cross_asset(
    report: FinalReport,
    cross_asset: Optional[dict],
    flags: list[str],
) -> None:
    """Gate the recommendation against cross-asset (HY credit + curve) stress.

    HY OAS widening is one of the most reliable leading indicators of
    equity drawdowns — bonds see trouble before the tape. Symmetrically,
    very tight HY spreads + steep curve is supportive for risk assets.
    """
    if not cross_asset:
        return
    regime = cross_asset.get("regime")
    score = cross_asset.get("stress_score")
    if regime is None or score is None:
        return

    rec = report.recommendation

    # Stress regime: bonds are flashing red — buys get penalized
    if regime == "stress":
        flags.append(f"cross_asset_stress:score={score}")
        if rec in ("buy", "strong_buy") and report.confidence:
            report.confidence = max(40.0, report.confidence - 8.0)
        if rec == "strong_buy":
            report.recommendation = "buy"
            flags.append("strong_buy_downgraded_cross_asset_stress")

    # Caution regime: bonds are nervous — small penalty on high-conviction buys
    elif regime == "caution":
        flags.append(f"cross_asset_caution:score={score}")
        if rec == "strong_buy" and report.confidence:
            report.confidence = max(50.0, report.confidence - 3.0)

    # Risk-on regime: bonds are calm — small boost to risk-asset buys
    elif regime == "risk_on":
        if rec in ("buy", "strong_buy") and report.confidence:
            report.confidence = min(95.0, report.confidence + 2.0)
            flags.append("cross_asset_risk_on_supportive")

    # Acceleration signal — HY spreads widening fast is a STRONG warning
    # regardless of absolute level. Catches the early innings of a sell-off.
    d_bps = cross_asset.get("hy_oas_change_1m_bps")
    if d_bps is not None and d_bps >= 75 and rec in ("buy", "strong_buy"):
        flags.append(f"hy_oas_accelerating_wider:+{int(d_bps)}bp_1m")
        if report.confidence:
            report.confidence = max(40.0, report.confidence - 5.0)
