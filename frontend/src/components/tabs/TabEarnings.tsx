import type { FinalReport } from "../../types";

function fmt$(n: number | null) {
  if (n == null) return "—";
  if (Math.abs(n) >= 1e9) return `$${(n / 1e9).toFixed(2)}B`;
  if (Math.abs(n) >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
  return `$${n.toLocaleString()}`;
}

const recColors: Record<string, string> = {
  buy: "text-emerald-400 bg-emerald-500/10 border-emerald-500/30",
  sell: "text-red-400 bg-red-500/10 border-red-500/30",
  hold: "text-yellow-400 bg-yellow-500/10 border-yellow-500/30",
};

export default function TabEarnings({ report }: { report: FinalReport }) {
  const e = report.earnings_analysis;

  if (!e || (!e.summary && e.memo_points.length === 0)) {
    return (
      <div className="text-center py-12 text-slate-500">
        <div className="text-3xl mb-3">📋</div>
        <div className="text-sm">
          No earnings data available for this stock.
        </div>
        <div className="text-xs text-slate-600 mt-1">
          This may be an ETF, index, or company without recent SEC filings.
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h3 className="text-lg font-semibold text-slate-100">
            IC Memo — {e.company_name || e.ticker}
          </h3>
          <div className="text-xs text-slate-500 mt-1 space-x-3">
            {e.quarter_date && <span>Quarter: {e.quarter_date}</span>}
            {e.sector && <span>Sector: {e.sector}</span>}
            {e.industry && <span>Industry: {e.industry}</span>}
            {e.next_earnings_date && (
              <span className="text-cyan-400">
                Next Earnings: {e.next_earnings_date}
              </span>
            )}
          </div>
        </div>
        {e.thesis_recommendation && (
          <div
            className={`px-3 py-1.5 rounded-lg border text-sm font-semibold uppercase ${recColors[e.thesis_recommendation] ?? recColors.hold}`}
          >
            {e.thesis_recommendation}
            {e.entry_price != null && (
              <span className="ml-2 font-normal text-xs">
                Entry: ${e.entry_price.toFixed(2)}
              </span>
            )}
          </div>
        )}
      </div>

      {/* Executive Summary */}
      {e.summary && (
        <div className="bg-cyan-500/5 border border-cyan-500/20 rounded-lg p-4">
          <p className="text-sm text-slate-300 leading-relaxed">{e.summary}</p>
        </div>
      )}

      {/* Key Financials Bar */}
      <div className="grid grid-cols-3 sm:grid-cols-5 gap-3">
        {[
          { label: "Revenue", value: fmt$(e.revenue) },
          { label: "Net Income", value: fmt$(e.net_income) },
          { label: "FCF", value: fmt$(e.free_cash_flow) },
          { label: "Cash", value: fmt$(e.cash_and_equivalents) },
          { label: "Debt", value: fmt$(e.total_debt) },
        ].map((m) => (
          <div
            key={m.label}
            className="bg-slate-800/50 rounded-lg px-3 py-2 text-center"
          >
            <div className="text-[10px] text-slate-500 uppercase">
              {m.label}
            </div>
            <div className="text-sm font-semibold text-slate-200 mt-0.5">
              {m.value}
            </div>
          </div>
        ))}
      </div>

      {/* Metrics Table: Reported vs Prior Year */}
      {e.metrics_table.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-slate-300 mb-2">
            Reported vs Prior Year
          </h4>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-500">
                  <th className="text-left py-2 px-3 font-medium">Metric</th>
                  <th className="text-right py-2 px-3 font-medium">Reported</th>
                  <th className="text-right py-2 px-3 font-medium">
                    Prior Year
                  </th>
                  <th className="text-right py-2 px-3 font-medium">Change</th>
                </tr>
              </thead>
              <tbody>
                {e.metrics_table.map((m, i) => (
                  <tr key={i} className="border-b border-slate-800/50">
                    <td className="py-2 px-3 text-slate-300">
                      {m.metric_name}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-200 font-medium">
                      {m.reported ?? "—"}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-400">
                      {m.prior_year ?? "—"}
                    </td>
                    <td className="py-2 px-3 text-right">
                      {m.change_pct ? (
                        <span
                          className={
                            m.change_pct.startsWith("-")
                              ? "text-red-400"
                              : "text-emerald-400"
                          }
                        >
                          {m.change_pct}
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 10-Point IC Memo */}
      {e.memo_points.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-slate-300 mb-3">
            10-Point IC Memo
          </h4>
          <div className="space-y-3">
            {e.memo_points.map((mp) => (
              <div
                key={mp.point_number}
                className="bg-slate-800/40 border border-slate-800 rounded-lg p-4"
              >
                <div className="flex items-start gap-3">
                  <span className="shrink-0 w-6 h-6 rounded-full bg-cyan-500/20 text-cyan-400 text-xs font-bold flex items-center justify-center">
                    {mp.point_number}
                  </span>
                  <div className="flex-1 min-w-0">
                    <h5 className="text-sm font-semibold text-slate-200">
                      {mp.title}
                    </h5>
                    <p className="text-sm text-slate-400 mt-1">
                      {mp.what_happened}
                    </p>
                    <p className="text-sm text-slate-300 mt-1">
                      {mp.why_it_matters}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
                      {mp.evidence && (
                        <span className="text-slate-500">
                          <span className="text-slate-600">Source:</span>{" "}
                          {mp.evidence}
                        </span>
                      )}
                      {mp.model_impact && (
                        <span className="text-amber-400/70">
                          <span className="text-slate-600">Impact:</span>{" "}
                          {mp.model_impact}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Bull / Bear / Risks */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {e.bull_arguments.length > 0 && (
          <div className="bg-emerald-500/5 border border-emerald-500/20 rounded-lg p-4">
            <h4 className="text-xs font-semibold text-emerald-400 uppercase mb-2">
              Bull Arguments
            </h4>
            <ul className="space-y-2">
              {e.bull_arguments.map((a, i) => (
                <li key={i} className="text-sm text-slate-300 flex gap-2">
                  <span className="text-emerald-500 shrink-0">▲</span> {a}
                </li>
              ))}
            </ul>
          </div>
        )}
        {e.bear_arguments.length > 0 && (
          <div className="bg-red-500/5 border border-red-500/20 rounded-lg p-4">
            <h4 className="text-xs font-semibold text-red-400 uppercase mb-2">
              Bear Arguments
            </h4>
            <ul className="space-y-2">
              {e.bear_arguments.map((a, i) => (
                <li key={i} className="text-sm text-slate-300 flex gap-2">
                  <span className="text-red-500 shrink-0">▼</span> {a}
                </li>
              ))}
            </ul>
          </div>
        )}
        {e.key_risks.length > 0 && (
          <div className="bg-amber-500/5 border border-amber-500/20 rounded-lg p-4">
            <h4 className="text-xs font-semibold text-amber-400 uppercase mb-2">
              Key Risks
            </h4>
            <ul className="space-y-2">
              {e.key_risks.map((r, i) => (
                <li key={i} className="text-sm text-slate-300 flex gap-2">
                  <span className="text-amber-500 shrink-0">⚠</span> {r}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* Catalysts */}
      {(e.catalysts_90d.length > 0 || e.catalysts_12m.length > 0) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {e.catalysts_90d.length > 0 && (
            <div className="bg-slate-800/40 border border-slate-800 rounded-lg p-4">
              <h4 className="text-xs font-semibold text-cyan-400 uppercase mb-2">
                Catalysts — Next 90 Days
              </h4>
              <ul className="space-y-1.5">
                {e.catalysts_90d.map((c, i) => (
                  <li key={i} className="text-sm text-slate-300">
                    • {c}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {e.catalysts_12m.length > 0 && (
            <div className="bg-slate-800/40 border border-slate-800 rounded-lg p-4">
              <h4 className="text-xs font-semibold text-slate-400 uppercase mb-2">
                Catalysts — Next 12 Months
              </h4>
              <ul className="space-y-1.5">
                {e.catalysts_12m.map((c, i) => (
                  <li key={i} className="text-sm text-slate-300">
                    • {c}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Diligence Questions */}
      {e.diligence_questions.length > 0 && (
        <div className="bg-slate-800/40 border border-slate-800 rounded-lg p-4">
          <h4 className="text-xs font-semibold text-purple-400 uppercase mb-2">
            Follow-Up Diligence Questions
          </h4>
          <ol className="space-y-1.5 list-decimal list-inside">
            {e.diligence_questions.map((q, i) => (
              <li key={i} className="text-sm text-slate-300">
                {q}
              </li>
            ))}
          </ol>
        </div>
      )}

      {/* Investment Thesis */}
      {e.investment_thesis && (
        <div className="bg-slate-800/60 border border-slate-700 rounded-lg p-5">
          <h4 className="text-sm font-semibold text-slate-200 mb-2">
            Investment Thesis
          </h4>
          <p className="text-sm text-slate-300 leading-relaxed">
            {e.investment_thesis}
          </p>
        </div>
      )}

      {/* SEC Filings */}
      {e.recent_filings.length > 0 && (
        <div>
          <h4 className="text-xs font-semibold text-slate-500 uppercase mb-2">
            Recent SEC Filings
          </h4>
          <div className="space-y-1">
            {e.recent_filings.map((f, i) => (
              <div key={i} className="flex items-center gap-3 text-xs py-1.5">
                <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-400 font-mono">
                  {f.form_type}
                </span>
                <span className="text-slate-500">{f.filing_date}</span>
                <span className="text-slate-400 truncate flex-1">
                  {f.description}
                </span>
                {f.url && (
                  <a
                    href={f.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-cyan-400 hover:text-cyan-300 shrink-0"
                  >
                    View →
                  </a>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
