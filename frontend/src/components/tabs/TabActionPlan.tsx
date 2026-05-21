import type { FinalReport, ActionStep } from "../../types";

function phaseAccent(phase: string): { dot: string; text: string } {
  const p = phase.toLowerCase();
  if (p.includes("entry") || p.includes("initial") || p.includes("open"))
    return { dot: "bg-cyan-500", text: "text-cyan-400" };
  if (p.includes("add") || p.includes("scale in") || p.includes("pullback"))
    return { dot: "bg-blue-500", text: "text-blue-400" };
  if (
    p.includes("trim") ||
    p.includes("scale out") ||
    p.includes("target") ||
    p.includes("take profit")
  )
    return { dot: "bg-emerald-500", text: "text-emerald-400" };
  if (p.includes("stop") || p.includes("exit") || p.includes("cut"))
    return { dot: "bg-red-500", text: "text-red-400" };
  if (p.includes("hold") || p.includes("monitor"))
    return { dot: "bg-amber-500", text: "text-amber-400" };
  return { dot: "bg-slate-500", text: "text-slate-300" };
}

function TimelineStep({ step, isLast }: { step: ActionStep; isLast: boolean }) {
  const accent = phaseAccent(step.phase);
  return (
    <div className="flex gap-4">
      {/* Rail */}
      <div className="flex flex-col items-center shrink-0">
        <span
          className={`w-3 h-3 rounded-full ${accent.dot} ring-4 ring-slate-950`}
        />
        {!isLast && <span className="flex-1 w-px bg-slate-800 mt-1" />}
      </div>

      {/* Card */}
      <div className="flex-1 pb-5">
        <div className="bg-slate-900/60 border border-slate-800 rounded-lg p-4">
          <div className="flex items-start justify-between gap-3 mb-2 flex-wrap">
            <span
              className={`text-xs font-semibold uppercase tracking-wide ${accent.text}`}
            >
              {step.phase}
            </span>
            {step.position_pct > 0 && (
              <span className="text-xs font-medium text-slate-200 bg-slate-800 px-2 py-0.5 rounded tabular-nums">
                {step.position_pct.toFixed(0)}% of position
              </span>
            )}
          </div>
          <div className="text-xs text-slate-500 mb-1">Trigger</div>
          <p className="text-xs text-slate-300 leading-relaxed mb-3 tabular-nums">
            {step.trigger}
          </p>
          <div className="text-xs text-slate-500 mb-1">Action</div>
          <p className="text-xs text-slate-200 leading-relaxed">
            {step.action}
          </p>
        </div>
      </div>
    </div>
  );
}

export default function TabActionPlan({ report }: { report: FinalReport }) {
  const { action_plan, action_summary } = report;

  return (
    <div className="space-y-4">
      {action_summary && (
        <div className="bg-slate-900/40 border-l-2 border-cyan-500 rounded-r-lg px-4 py-3">
          <p className="text-sm text-slate-300 leading-relaxed">
            {action_summary}
          </p>
        </div>
      )}

      {action_plan.length > 0 ? (
        <div className="pt-2">
          {action_plan.map((step, i) => (
            <TimelineStep
              key={i}
              step={step}
              isLast={i === action_plan.length - 1}
            />
          ))}
        </div>
      ) : (
        <p className="text-slate-500 text-sm">
          No action plan available. Run analysis to generate scenario-based
          recommendations.
        </p>
      )}
    </div>
  );
}
