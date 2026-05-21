import type { FinalReport } from "../../types";

function fmt(n: number | null | undefined, d = 2) {
  return n != null ? n.toFixed(d) : "—";
}

export default function TabStrategy({ report }: { report: FinalReport }) {
  const { strategy, trader } = report;

  if (!strategy) {
    return (
      <p className="text-slate-500 text-sm">No strategy data available.</p>
    );
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-400 leading-relaxed">
        {strategy.summary}
      </p>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Aggressive */}
        <div
          className="bg-red-500/5 border border-red-500/20 rounded-lg p-5"
          style={{
            backgroundColor: "rgba(239,68,68,0.05)",
            borderColor: "rgba(239,68,68,0.2)",
          }}
        >
          <h4 className="text-sm font-semibold text-red-400 mb-3">
            🔥 Concentrated
          </h4>
          <div className="space-y-2 text-sm">
            <div className="flex justify-between">
              <span className="text-slate-500">Fair-value target</span>
              <span className="text-slate-200 font-medium">
                ${fmt(strategy.aggressive_target)}
              </span>
            </div>
            <div className="flex justify-between">
              <span
                className="text-slate-500 cursor-help underline decoration-dotted decoration-slate-700 underline-offset-4"
                title="Thesis re-evaluation level — not a hard stop. If price breaks this, revisit the bull case rather than panic-sell."
              >
                Re-evaluate at
              </span>
              <span className="text-slate-200 font-medium">
                ${fmt(strategy.aggressive_stop_loss)}
              </span>
            </div>
            <div className="flex justify-between">
              <span
                className="text-slate-500 cursor-help underline decoration-dotted decoration-slate-700 underline-offset-4"
                title="Suggested portfolio allocation, as a percent of total portfolio value. e.g. 5% on a $100k portfolio = $5,000 position."
              >
                Position Size
              </span>
              <span className="text-slate-200 font-medium">
                {fmt(strategy.aggressive_position_pct, 1)}%
              </span>
            </div>
          </div>
          {strategy.aggressive_rationale && (
            <p className="text-xs text-slate-500 mt-3">
              {strategy.aggressive_rationale}
            </p>
          )}
        </div>

        {/* Recommended */}
        <div
          className="bg-cyan-500/5 border border-cyan-500/30 rounded-lg p-5 ring-1 ring-cyan-500/10"
          style={{ backgroundColor: "rgba(6,182,212,0.05)" }}
        >
          <h4 className="text-sm font-semibold text-cyan-400 mb-3">
            ⭐ Recommended
          </h4>
          <div className="space-y-2 text-sm">
            <div className="flex justify-between">
              <span className="text-slate-500">Fair-value target</span>
              <span className="text-slate-200 font-medium">
                ${fmt(strategy.recommended_target)}
              </span>
            </div>
            <div className="flex justify-between">
              <span
                className="text-slate-500 cursor-help underline decoration-dotted decoration-slate-700 underline-offset-4"
                title="Thesis re-evaluation level — not a hard stop. If price breaks this, revisit the bull case rather than panic-sell."
              >
                Re-evaluate at
              </span>
              <span className="text-slate-200 font-medium">
                ${fmt(strategy.recommended_stop_loss)}
              </span>
            </div>
            <div className="flex justify-between">
              <span
                className="text-slate-500 cursor-help underline decoration-dotted decoration-slate-700 underline-offset-4"
                title="Suggested portfolio allocation, as a percent of total portfolio value. e.g. 5% on a $100k portfolio = $5,000 position."
              >
                Position Size
              </span>
              <span className="text-slate-200 font-medium">
                {fmt(strategy.recommended_position_pct, 1)}%
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Risk/Reward</span>
              <span className="text-slate-200 font-medium">
                {fmt(strategy.risk_reward_ratio)}
              </span>
            </div>
          </div>
        </div>

        {/* Conservative */}
        <div
          className="bg-emerald-500/5 border border-emerald-500/20 rounded-lg p-5"
          style={{
            backgroundColor: "rgba(16,185,129,0.05)",
            borderColor: "rgba(16,185,129,0.2)",
          }}
        >
          <h4 className="text-sm font-semibold text-emerald-400 mb-3">
            🛡️ Cautious
          </h4>
          <div className="space-y-2 text-sm">
            <div className="flex justify-between">
              <span className="text-slate-500">Fair-value target</span>
              <span className="text-slate-200 font-medium">
                ${fmt(strategy.conservative_target)}
              </span>
            </div>
            <div className="flex justify-between">
              <span
                className="text-slate-500 cursor-help underline decoration-dotted decoration-slate-700 underline-offset-4"
                title="Thesis re-evaluation level — not a hard stop. If price breaks this, revisit the bull case rather than panic-sell."
              >
                Re-evaluate at
              </span>
              <span className="text-slate-200 font-medium">
                ${fmt(strategy.conservative_stop_loss)}
              </span>
            </div>
            <div className="flex justify-between">
              <span
                className="text-slate-500 cursor-help underline decoration-dotted decoration-slate-700 underline-offset-4"
                title="Suggested portfolio allocation, as a percent of total portfolio value. e.g. 5% on a $100k portfolio = $5,000 position."
              >
                Position Size
              </span>
              <span className="text-slate-200 font-medium">
                {fmt(strategy.conservative_position_pct, 1)}%
              </span>
            </div>
          </div>
          {strategy.conservative_rationale && (
            <p className="text-xs text-slate-500 mt-3">
              {strategy.conservative_rationale}
            </p>
          )}
        </div>
      </div>

      {/* Position Scenarios */}
      {trader && trader.scenarios.length > 0 && (
        <div className="mt-6">
          <h3 className="text-sm font-semibold text-slate-300 uppercase tracking-wide mb-3 flex items-center gap-2">
            <span>📊</span> Position Scenarios by Horizon
          </h3>
          <p className="text-sm text-slate-400 mb-3">{trader.summary}</p>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            {trader.scenarios.map((s, i) => {
              const isBest = s.holding_period === trader.best_scenario;
              return (
                <div
                  key={i}
                  className={`rounded-lg p-4 border text-sm ${isBest ? "bg-cyan-500/5 border-cyan-500/30 ring-1 ring-cyan-500/10" : "bg-slate-800/40 border-slate-700/50"}`}
                >
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-semibold text-slate-300 uppercase">
                      {s.holding_period}
                    </span>
                    {isBest && (
                      <span className="text-[10px] bg-cyan-500/20 text-cyan-400 px-1.5 py-0.5 rounded">
                        Best
                      </span>
                    )}
                  </div>
                  <div className="space-y-1.5">
                    <div className="flex justify-between">
                      <span className="text-slate-500">Target</span>
                      <span className="text-emerald-400 font-medium">
                        ${fmt(s.target_price)}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span
                        className="text-slate-500 cursor-help underline decoration-dotted decoration-slate-700 underline-offset-4"
                        title="Thesis re-evaluation level—revisit position sizing if breached, not a hard stop"
                      >
                        Re-eval
                      </span>
                      <span className="text-red-400 font-medium">
                        ${fmt(s.stop_loss)}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Return</span>
                      <span
                        className={`font-medium ${s.expected_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}
                      >
                        {s.expected_return_pct >= 0 ? "+" : ""}
                        {fmt(s.expected_return_pct, 1)}%
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Net ($10k)</span>
                      <span className="text-slate-200">
                        ${fmt(s.net_return)}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">R/R</span>
                      <span className="text-slate-200">
                        {fmt(s.risk_reward_ratio)}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span
                        className="text-slate-500 cursor-help underline decoration-dotted decoration-slate-700 underline-offset-4"
                        title="Expected value = (P(win) × upside%) − (P(loss) × downside%). Positive EV means the bet has positive expectancy after weighting by probability of profit."
                      >
                        EV
                      </span>
                      {(() => {
                        const pWin = (s.probability_of_profit ?? 0) / 100;
                        const pLoss = 1 - pWin;
                        const upPct = s.expected_return_pct ?? 0;
                        // downside derived from stop vs current via target ratio when available
                        const downPct =
                          report.current_price && s.stop_loss
                            ? ((s.stop_loss - report.current_price) /
                                report.current_price) *
                              100
                            : -Math.abs(upPct) / 2;
                        const ev = pWin * upPct + pLoss * downPct;
                        return (
                          <span
                            className={`font-medium ${ev >= 0 ? "text-emerald-400" : "text-red-400"}`}
                          >
                            {ev >= 0 ? "+" : ""}
                            {fmt(ev, 1)}%
                          </span>
                        );
                      })()}
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Conviction</span>
                      <span className="text-slate-200">
                        {fmt(s.probability_of_profit, 0)}%
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
          {trader.upcoming_catalysts.length > 0 && (
            <div className="mt-3">
              <div className="text-xs text-slate-500 font-medium mb-1">
                Upcoming Catalysts
              </div>
              <div className="flex flex-wrap gap-1.5">
                {trader.upcoming_catalysts.map((c, i) => (
                  <span
                    key={i}
                    className="text-xs px-2 py-0.5 rounded bg-amber-500/15 text-amber-400"
                  >
                    {c}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
