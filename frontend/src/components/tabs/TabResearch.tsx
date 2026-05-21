import type { FinalReport } from "../../types";

export default function TabResearch({ report }: { report: FinalReport }) {
  const { research } = report;

  if (!research) {
    return (
      <p className="text-slate-500 text-sm">No research data available.</p>
    );
  }

  return (
    <div className="space-y-4">
      <div className="bg-slate-800/40 border border-slate-800 rounded-lg p-5 space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h4 className="text-sm font-semibold text-slate-300">
            🔬 Research Director
          </h4>
          <span className="text-xs text-slate-500 capitalize">
            Recommendation:{" "}
            <span className="text-slate-300 font-medium">
              {research.recommendation?.replace(/_/g, " ")}
            </span>
          </span>
        </div>

        <p className="text-sm text-slate-400 leading-relaxed">
          {research.summary}
        </p>

        <div className="grid grid-cols-3 gap-3">
          <div className="bg-slate-900/50 rounded px-3 py-2.5">
            <div className="text-xs text-slate-500">Conviction Up</div>
            <div className="text-lg font-bold text-emerald-400 tabular-nums">
              {research.long_probability.toFixed(0)}%
            </div>
          </div>
          <div className="bg-slate-900/50 rounded px-3 py-2.5">
            <div className="text-xs text-slate-500">Conviction Down</div>
            <div className="text-lg font-bold text-red-400 tabular-nums">
              {research.short_probability.toFixed(0)}%
            </div>
          </div>
          <div className="bg-slate-900/50 rounded px-3 py-2.5">
            <div className="text-xs text-slate-500">Confidence</div>
            <div className="text-lg font-bold text-slate-200 tabular-nums">
              {research.confidence.toFixed(0)}%
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <span className="text-xs text-slate-500">Risk Level:</span>
          <span
            className={`text-xs font-medium px-2 py-0.5 rounded capitalize ${
              research.risk_level === "low"
                ? "bg-emerald-500/20 text-emerald-400"
                : research.risk_level === "moderate"
                  ? "bg-yellow-500/20 text-yellow-400"
                  : research.risk_level === "high"
                    ? "bg-orange-500/20 text-orange-400"
                    : "bg-red-500/20 text-red-400"
            }`}
          >
            {research.risk_level}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {research.key_factors.length > 0 && (
          <div className="bg-slate-800/40 border border-slate-800 rounded-lg p-5">
            <div className="text-xs text-slate-500 font-medium mb-2 uppercase tracking-wide">
              Key Factors
            </div>
            <ul className="text-xs text-slate-300 space-y-1.5 leading-relaxed">
              {research.key_factors.map((f, i) => (
                <li key={i} className="flex gap-2">
                  <span className="text-cyan-500">•</span>
                  <span>{f}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {research.data_cross_references &&
          research.data_cross_references.length > 0 && (
            <div className="bg-slate-800/40 border border-slate-800 rounded-lg p-5">
              <div className="text-xs text-slate-500 font-medium mb-2 uppercase tracking-wide">
                Signal Cross-References
              </div>
              <ul className="text-xs text-slate-300 space-y-1.5 leading-relaxed">
                {research.data_cross_references.map((c, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="text-violet-500">↔</span>
                    <span>{c}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
      </div>
    </div>
  );
}
