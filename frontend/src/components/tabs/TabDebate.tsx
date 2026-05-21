import type { FinalReport, DebateThesis } from "../../types";

function ThesisCard({
  thesis,
  side,
}: {
  thesis: DebateThesis;
  side: "bull" | "bear";
}) {
  const isBull = side === "bull";

  return (
    <div
      className="rounded-lg p-5 border"
      style={{
        backgroundColor: isBull
          ? "rgba(16,185,129,0.05)"
          : "rgba(239,68,68,0.05)",
        borderColor: isBull ? "rgba(16,185,129,0.2)" : "rgba(239,68,68,0.2)",
      }}
    >
      <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
        <h4
          className={`text-sm font-semibold ${isBull ? "text-emerald-400" : "text-red-400"}`}
        >
          {isBull ? "🐂 Bull Case" : "🐻 Bear Case"}
        </h4>
        <div className="flex items-center gap-3 text-xs text-slate-500">
          {thesis.derived_target != null && (
            <span>
              Implied:{" "}
              <span
                className={`font-medium tabular-nums ${isBull ? "text-emerald-400" : "text-red-400"}`}
              >
                ${thesis.derived_target.toFixed(2)}
              </span>
            </span>
          )}
          <span>
            Confidence:{" "}
            <span
              className={`font-medium ${isBull ? "text-emerald-400" : "text-red-400"}`}
            >
              {(thesis.confidence * 100).toFixed(0)}%
            </span>
          </span>
        </div>
      </div>

      <p className="text-sm text-slate-300 font-medium mb-3">
        {thesis.thesis_statement}
      </p>
      <p className="text-sm text-slate-400 mb-4">{thesis.summary}</p>

      {thesis.arguments.length > 0 && (
        <div className="mb-3">
          <div className="text-xs text-slate-500 font-medium mb-2">
            Key Arguments
          </div>
          <div className="space-y-2">
            {thesis.arguments.map((arg, i) => (
              <div
                key={i}
                className="bg-slate-900/50 rounded px-3 py-2 text-xs"
              >
                <div className="text-slate-300">
                  {typeof arg === "string" ? arg : (arg as any).point}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 mb-3">
        {thesis.catalysts.length > 0 && (
          <div>
            <div className="text-xs text-slate-500 font-medium mb-1.5">
              Catalysts
            </div>
            <ul className="text-xs text-slate-400 space-y-1">
              {thesis.catalysts.map((c, i) => (
                <li key={i} className="flex gap-1.5">
                  <span
                    className={isBull ? "text-emerald-500" : "text-red-500"}
                  >
                    →
                  </span>
                  {c}
                </li>
              ))}
            </ul>
          </div>
        )}

        {thesis.risks.length > 0 && (
          <div>
            <div className="text-xs text-slate-500 font-medium mb-1.5">
              Risks
            </div>
            <ul className="text-xs text-slate-400 space-y-1">
              {thesis.risks.map((r, i) => (
                <li key={i} className="flex gap-1.5">
                  <span className="text-yellow-500">⚠</span>
                  {r}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {thesis.rebuttal && (
        <div className="mt-3 pt-3 border-t border-slate-800/60">
          <div className="text-xs text-slate-500 font-medium mb-1.5">
            Rebuttal to {isBull ? "Bear" : "Bull"}
          </div>
          <p className="text-xs text-slate-400 leading-relaxed">
            {thesis.rebuttal}
          </p>
        </div>
      )}

      {thesis.derivation && (
        <div className="mt-3 pt-3 border-t border-slate-800/60">
          <div className="text-xs text-slate-500 font-medium mb-1">
            Target Derivation
          </div>
          <p className="text-xs text-slate-400 leading-relaxed">
            {thesis.derivation}
          </p>
        </div>
      )}
    </div>
  );
}

export default function TabDebate({ report }: { report: FinalReport }) {
  const { bull_thesis, bear_thesis, convergence_notes, divergence_notes } =
    report;

  if (!bull_thesis && !bear_thesis) {
    return <p className="text-slate-500 text-sm">No debate data available.</p>;
  }

  const hasConv = convergence_notes && convergence_notes.length > 0;
  const hasDiv = divergence_notes && divergence_notes.length > 0;

  return (
    <div className="space-y-4">
      {(hasConv || hasDiv) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {hasConv && (
            <div className="bg-slate-900/40 border border-slate-800 rounded-lg p-4">
              <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wide mb-2">
                Where Bull & Bear Agree
              </div>
              <ul className="text-xs text-slate-300 space-y-1.5 leading-relaxed">
                {convergence_notes!.map((n, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="text-cyan-500">✓</span>
                    <span>{n}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {hasDiv && (
            <div className="bg-slate-900/40 border border-slate-800 rounded-lg p-4">
              <div className="text-xs font-semibold text-amber-400 uppercase tracking-wide mb-2">
                Where They Disagree
              </div>
              <ul className="text-xs text-slate-300 space-y-1.5 leading-relaxed">
                {divergence_notes!.map((n, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="text-amber-500">↔</span>
                    <span>{n}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {bull_thesis && <ThesisCard thesis={bull_thesis} side="bull" />}
        {bear_thesis && <ThesisCard thesis={bear_thesis} side="bear" />}
      </div>
    </div>
  );
}
