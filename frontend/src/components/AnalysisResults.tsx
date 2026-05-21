import { useState } from "react";
import {
  Radar,
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  ResponsiveContainer,
} from "recharts";
import type { AnalysisRun } from "../types";
import TabAnalysts from "./tabs/TabAnalysts";
import TabDebate from "./tabs/TabDebate";
import TabResearch from "./tabs/TabResearch";
import TabStrategy from "./tabs/TabStrategy";
import TabActionPlan from "./tabs/TabActionPlan";

function fmt(n: number | null | undefined, d = 2) {
  return n != null ? n.toFixed(d) : "—";
}

const recColors: Record<string, { bg: string; text: string; border: string }> =
  {
    strong_buy: {
      bg: "bg-emerald-500/20",
      text: "text-emerald-400",
      border: "border-emerald-500/40",
    },
    buy: {
      bg: "bg-green-500/20",
      text: "text-green-400",
      border: "border-green-500/40",
    },
    hold: {
      bg: "bg-yellow-500/20",
      text: "text-yellow-400",
      border: "border-yellow-500/40",
    },
    sell: {
      bg: "bg-orange-500/20",
      text: "text-orange-400",
      border: "border-orange-500/40",
    },
    strong_sell: {
      bg: "bg-red-500/20",
      text: "text-red-400",
      border: "border-red-500/40",
    },
  };

function ScoreCircle({
  label,
  value,
  color,
  tooltip,
}: {
  label: string;
  value: number;
  color: string;
  tooltip?: string;
}) {
  const pct = Math.min(value, 100);
  const circumference = 2 * Math.PI * 36;
  const offset = circumference - (pct / 100) * circumference;

  const content = (
    <div className="flex flex-col items-center gap-2 min-w-0">
      <div className="relative w-16 h-16 sm:w-20 sm:h-20 shrink-0">
        <svg className="w-full h-full -rotate-90" viewBox="0 0 80 80">
          <circle
            cx="40"
            cy="40"
            r="36"
            fill="none"
            stroke="rgb(30,41,59)"
            strokeWidth="6"
          />
          <circle
            cx="40"
            cy="40"
            r="36"
            fill="none"
            stroke={color}
            strokeWidth="6"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            className="transition-all duration-1000"
          />
        </svg>
        <span className="absolute inset-0 flex items-center justify-center text-base sm:text-lg font-bold text-slate-100">
          {value.toFixed(1)}
        </span>
      </div>
      <span className="text-[11px] sm:text-xs text-slate-400 text-center">
        {label}
      </span>
    </div>
  );

  if (!tooltip) return content;
  return <Tooltip text={tooltip}>{content}</Tooltip>;
}

function Tooltip({
  text,
  children,
}: {
  text: string;
  children: React.ReactNode;
}) {
  return (
    <span className="relative group cursor-help">
      {children}
      <span className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 hidden group-hover:block w-56 bg-slate-800 border border-slate-700 text-xs text-slate-300 rounded-lg px-3 py-2 shadow-lg z-50 text-left leading-relaxed">
        {text}
        <span className="absolute top-full left-1/2 -translate-x-1/2 -mt-px border-4 border-transparent border-t-slate-700" />
      </span>
    </span>
  );
}

function ConvictionBars({ label }: { label: "low" | "medium" | "high" }) {
  const filled = label === "high" ? 3 : label === "medium" ? 2 : 1;
  const color =
    label === "high"
      ? "bg-emerald-500"
      : label === "medium"
        ? "bg-amber-500"
        : "bg-slate-500";
  const tip =
    label === "high"
      ? "High conviction: bull/bear theses converge, data is complete"
      : label === "medium"
        ? "Medium conviction: some disagreement among signals"
        : "Low conviction: weak signal agreement or missing data — treat as exploratory";
  return (
    <Tooltip text={tip}>
      <span className="ml-2 inline-flex items-end gap-0.5 align-middle">
        {[1, 2, 3].map((i) => (
          <span
            key={i}
            className={`block w-1 rounded-sm ${
              i <= filled ? color : "bg-slate-700"
            }`}
            style={{ height: `${4 + i * 3}px` }}
          />
        ))}
      </span>
    </Tooltip>
  );
}

const TABS = [
  { key: "action", label: "Action Plan" },
  { key: "strategy", label: "Strategy" },
  { key: "research", label: "Research" },
  { key: "debate", label: "Bull vs Bear" },
  { key: "analysts", label: "Analyst Reports" },
];

// ── Severity-ranked quality flags (F3) ──
type FlagSeverity = "critical" | "warn" | "info";

interface ParsedFlag {
  raw: string;
  severity: FlagSeverity;
  label: string;
  detail: string;
}

const CRITICAL_FLAG_PATTERNS = [
  /^red_team/,
  /^factor_disagrees/,
  /^downgrade/,
  /^kill_shot/,
  /^stress$/,
  /single_name_concentration/,
  /high_var/,
];
const WARN_FLAG_PATTERNS = [
  /^low_conviction/,
  /^thesis_weak/,
  /^missing_/,
  /^stale_/,
  /high_beta/,
  /sector_(over|under)weight/,
  /redundant_pair/,
  /caution/,
];

function parseFlag(raw: string): ParsedFlag {
  let severity: FlagSeverity = "info";
  if (CRITICAL_FLAG_PATTERNS.some((re) => re.test(raw))) severity = "critical";
  else if (WARN_FLAG_PATTERNS.some((re) => re.test(raw))) severity = "warn";
  const [head, ...rest] = raw.split(":");
  return {
    raw,
    severity,
    label: head.replace(/_/g, " "),
    detail: rest.join(":").replace(/_/g, " "),
  };
}

function SeverityFlags({
  flags,
  mode = "auto",
}: {
  flags: string[];
  mode?: "alert" | "footer" | "auto";
}) {
  const [expanded, setExpanded] = useState(false);
  if (!flags.length) return null;
  const parsed = flags.map(parseFlag);
  parsed.sort((a, b) => {
    const order = { critical: 0, warn: 1, info: 2 };
    return order[a.severity] - order[b.severity];
  });
  const counts = {
    critical: parsed.filter((f) => f.severity === "critical").length,
    warn: parsed.filter((f) => f.severity === "warn").length,
    info: parsed.filter((f) => f.severity === "info").length,
  };

  // Render in the loud "alert" slot only when something critical demands it.
  // Render in the quiet "footer" slot otherwise. This keeps the recommendation
  // and thesis above the fold instead of being pushed down by housekeeping.
  if (mode === "alert" && counts.critical === 0) return null;
  if (mode === "footer" && counts.critical > 0) return null;

  const styles: Record<
    FlagSeverity,
    { bg: string; border: string; dot: string; text: string }
  > = {
    critical: {
      bg: "bg-red-500/10",
      border: "border-red-500/40",
      dot: "bg-red-500",
      text: "text-red-300",
    },
    warn: {
      bg: "bg-amber-500/10",
      border: "border-amber-500/30",
      dot: "bg-amber-500",
      text: "text-amber-200",
    },
    info: {
      bg: "bg-slate-700/30",
      border: "border-slate-600/40",
      dot: "bg-slate-500",
      text: "text-slate-300",
    },
  };
  const headerBg =
    counts.critical > 0
      ? "border-red-500/40 bg-red-500/5"
      : counts.warn > 0
        ? "border-amber-500/30 bg-amber-500/5"
        : "border-slate-700 bg-slate-800/30";

  const isFooter =
    mode === "footer" || (mode === "auto" && counts.critical === 0);
  const showList = !isFooter || expanded;

  return (
    <div
      className={`border ${headerBg} rounded-xl ${showList ? "p-4" : "px-4 py-2.5"}`}
    >
      <button
        type="button"
        onClick={() => isFooter && setExpanded((v) => !v)}
        className={`w-full text-xs font-semibold uppercase tracking-wide flex items-center gap-3 text-slate-300 ${
          isFooter ? "cursor-pointer hover:text-slate-100" : "cursor-default"
        } ${showList ? "mb-3" : ""}`}
      >
        <span>⚠</span>
        <span>Sanity Checks</span>
        {counts.critical > 0 && (
          <span className="text-red-400">{counts.critical} critical</span>
        )}
        {counts.warn > 0 && (
          <span className="text-amber-400">{counts.warn} warn</span>
        )}
        {counts.info > 0 && (
          <span className="text-slate-500">{counts.info} info</span>
        )}
        {isFooter && (
          <span className="ml-auto text-slate-500 normal-case tracking-normal">
            {expanded ? "Hide ▴" : "Show ▾"}
          </span>
        )}
      </button>
      {showList && (
        <ul className="space-y-1.5">
          {parsed.map((f, i) => {
            const s = styles[f.severity];
            return (
              <li
                key={i}
                className={`${s.bg} border ${s.border} rounded-md px-3 py-1.5 text-xs flex items-start gap-2`}
              >
                <span
                  className={`${s.dot} mt-1.5 w-1.5 h-1.5 rounded-full shrink-0`}
                />
                <div className={`${s.text} leading-relaxed`}>
                  <span className="font-medium capitalize">{f.label}</span>
                  {f.detail && (
                    <span className="text-slate-400"> — {f.detail}</span>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

// ── Factor radar (F5) ──
function FactorRadar({
  q,
  v,
  m,
  lv,
  composite,
}: {
  q: number | null | undefined;
  v: number | null | undefined;
  m: number | null | undefined;
  lv: number | null | undefined;
  composite: number | null | undefined;
}) {
  const anyPresent = [q, v, m, lv].some((x) => x != null);
  if (!anyPresent) return null;
  // Map z-scores (-3 to +3) to 0-100 chart scale
  const z2pct = (z: number | null | undefined) =>
    z == null ? 50 : Math.max(0, Math.min(100, (z + 3) * (100 / 6)));
  const data = [
    { axis: "Quality", value: z2pct(q), z: q },
    { axis: "Value", value: z2pct(v), z: v },
    { axis: "Momentum", value: z2pct(m), z: m },
    { axis: "Low-Vol", value: z2pct(lv), z: lv },
  ];
  const compColor =
    composite == null
      ? "text-slate-400"
      : composite >= 0.5
        ? "text-emerald-400"
        : composite <= -0.5
          ? "text-red-400"
          : "text-amber-400";
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
      <div className="flex items-baseline justify-between mb-2">
        <Tooltip text="Factor z-scores vs peer universe. +1 = one stdev better than peers on that factor; -1 = one stdev worse. Composite is the average.">
          <h4 className="text-xs font-semibold text-slate-400 uppercase tracking-wide">
            Factor Profile
          </h4>
        </Tooltip>
        {composite != null && (
          <span className={`text-xs font-mono ${compColor}`}>
            composite {composite >= 0 ? "+" : ""}
            {composite.toFixed(2)}σ
          </span>
        )}
      </div>
      <div className="h-44">
        <ResponsiveContainer width="100%" height="100%">
          <RadarChart data={data}>
            <PolarGrid stroke="rgb(51,65,85)" />
            <PolarAngleAxis
              dataKey="axis"
              tick={{ fill: "rgb(148,163,184)", fontSize: 11 }}
            />
            <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
            <Radar
              name="z-score"
              dataKey="value"
              stroke="rgb(34,211,238)"
              fill="rgb(34,211,238)"
              fillOpacity={0.25}
            />
          </RadarChart>
        </ResponsiveContainer>
      </div>
      <div className="grid grid-cols-4 gap-1 text-[10px] text-center mt-1">
        {data.map((d) => (
          <div key={d.axis} className="text-slate-500">
            <span
              className={
                d.z == null
                  ? "text-slate-500"
                  : d.z >= 0.5
                    ? "text-emerald-400"
                    : d.z <= -0.5
                      ? "text-red-400"
                      : "text-amber-400"
              }
            >
              {d.z == null ? "—" : `${d.z >= 0 ? "+" : ""}${d.z.toFixed(2)}`}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

// ── Cross-asset regime card (F6) ──
function CrossAssetCard({
  regime,
  stress,
  hyOas,
  summary,
}: {
  regime: string | null | undefined;
  stress: number | null | undefined;
  hyOas: number | null | undefined;
  summary: string | null | undefined;
}) {
  if (!regime && stress == null && hyOas == null) return null;
  const regimeStyles: Record<
    string,
    { bg: string; border: string; text: string; label: string }
  > = {
    risk_on: {
      bg: "bg-emerald-500/10",
      border: "border-emerald-500/40",
      text: "text-emerald-400",
      label: "Risk-On",
    },
    neutral: {
      bg: "bg-slate-700/30",
      border: "border-slate-600/40",
      text: "text-slate-300",
      label: "Neutral",
    },
    caution: {
      bg: "bg-amber-500/10",
      border: "border-amber-500/40",
      text: "text-amber-300",
      label: "Caution",
    },
    stress: {
      bg: "bg-red-500/15",
      border: "border-red-500/50",
      text: "text-red-300",
      label: "Stress",
    },
  };
  const s = regimeStyles[regime ?? "neutral"] ?? regimeStyles.neutral;
  const stressPct = Math.max(0, Math.min(100, stress ?? 0));
  const stressColor =
    stressPct >= 70
      ? "bg-red-500"
      : stressPct >= 40
        ? "bg-amber-500"
        : "bg-emerald-500";
  return (
    <div className={`${s.bg} border ${s.border} rounded-xl p-4 space-y-3`}>
      <div className="flex items-baseline justify-between">
        <Tooltip text="Macro risk regime synthesized from credit spreads (HY OAS), yield-curve slope, and equity vol. Drives an overlay on every recommendation.">
          <h4 className="text-xs font-semibold text-slate-400 uppercase tracking-wide">
            Cross-Asset Regime
          </h4>
        </Tooltip>
        <span className={`text-sm font-bold ${s.text}`}>{s.label}</span>
      </div>
      {stress != null && (
        <div>
          <div className="flex justify-between text-[10px] text-slate-500 mb-1">
            <span>Stress score</span>
            <span className="font-mono text-slate-300">{stressPct}/100</span>
          </div>
          <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
            <div
              className={`h-full ${stressColor} rounded-full transition-all`}
              style={{ width: `${stressPct}%` }}
            />
          </div>
        </div>
      )}
      {hyOas != null && (
        <div className="flex justify-between text-xs">
          <Tooltip text="High-yield credit spread over Treasuries. Below 3.5% = complacent; above 5% = credit stress; above 7% = recession-grade.">
            <span className="text-slate-400">HY OAS</span>
          </Tooltip>
          <span className="font-mono text-slate-200">{hyOas.toFixed(2)}%</span>
        </div>
      )}
      {summary && (
        <p className="text-[11px] text-slate-400 leading-relaxed">{summary}</p>
      )}
    </div>
  );
}

// ── Red team card (Round 12) ──
function RedTeamCard({
  finding,
  severity,
  evidence,
}: {
  finding: string | null | undefined;
  severity: string | null | undefined;
  evidence: string | null | undefined;
}) {
  if (!finding) return null;
  const sev = (severity ?? "med").toLowerCase();
  const styles: Record<
    string,
    { bg: string; border: string; text: string; label: string }
  > = {
    high: {
      bg: "bg-red-500/10",
      border: "border-red-500/50",
      text: "text-red-300",
      label: "High",
    },
    med: {
      bg: "bg-amber-500/10",
      border: "border-amber-500/40",
      text: "text-amber-300",
      label: "Medium",
    },
    low: {
      bg: "bg-slate-700/30",
      border: "border-slate-600/40",
      text: "text-slate-300",
      label: "Low",
    },
  };
  const s = styles[sev] ?? styles.med;
  return (
    <div className={`${s.bg} border ${s.border} rounded-xl p-4 space-y-2`}>
      <div className="flex items-baseline justify-between">
        <Tooltip text="Adversarial 'kill-shot' generated post-research. The single strongest argument against the recommendation. If you can't refute it, downsize.">
          <h4 className="text-xs font-semibold text-slate-400 uppercase tracking-wide">
            Red Team Finding
          </h4>
        </Tooltip>
        <span className={`text-xs font-bold ${s.text}`}>{s.label}</span>
      </div>
      <p className="text-sm text-slate-200 leading-relaxed">{finding}</p>
      {evidence && (
        <p className="text-[11px] text-slate-500 italic leading-relaxed border-l-2 border-slate-700 pl-2">
          {evidence}
        </p>
      )}
    </div>
  );
}

// ── Thesis quality badge (F7) ──
function ThesisQualityBadge({
  score,
  specificity,
  falsifiability,
  evidence,
  consistency,
  weakest,
  improvement,
}: {
  score: number | null | undefined;
  specificity: number | null | undefined;
  falsifiability: number | null | undefined;
  evidence: number | null | undefined;
  consistency: number | null | undefined;
  weakest: string | null | undefined;
  improvement: string | null | undefined;
}) {
  if (score == null) return null;
  const color =
    score >= 8
      ? "text-emerald-400 border-emerald-500/40 bg-emerald-500/10"
      : score >= 6
        ? "text-amber-400 border-amber-500/40 bg-amber-500/10"
        : "text-red-400 border-red-500/40 bg-red-500/10";
  const tip = [
    `Thesis quality grade (0-10). Rubric-graded by an independent LLM judge.`,
    specificity != null && `Specificity: ${specificity}/10`,
    falsifiability != null && `Falsifiability: ${falsifiability}/10`,
    evidence != null && `Evidence: ${evidence}/10`,
    consistency != null && `Consistency: ${consistency}/10`,
    weakest && `Weakest link: ${weakest}`,
    improvement && `Improve: ${improvement}`,
  ]
    .filter(Boolean)
    .join("\n");
  return (
    <Tooltip text={tip}>
      <span
        className={`inline-flex items-center gap-1.5 border rounded-full px-2.5 py-0.5 text-xs font-medium ${color}`}
      >
        <span className="text-[10px] uppercase tracking-wide opacity-70">
          Thesis
        </span>
        <span className="font-mono font-bold">{score}/10</span>
      </span>
    </Tooltip>
  );
}

export default function AnalysisResults({ run }: { run: AnalysisRun }) {
  const [activeTab, setActiveTab] = useState("action");
  const r = run.final_report!;
  const rec = r.recommendation;
  const rc = recColors[rec] ?? recColors.hold;

  return (
    <div className="space-y-6">
      {/* Critical-only alert above the fold — quieter footer placement below */}
      <SeverityFlags flags={r.quality_flags ?? []} mode="alert" />

      {/* HERO PANEL — thesis-first (F2 + F7) */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
        <div className="grid grid-cols-1 lg:grid-cols-[260px_1fr]">
          {/* Recommendation column */}
          <div
            className={`${rc.bg} border-b lg:border-b-0 lg:border-r ${rc.border} p-5 flex flex-col items-center justify-center text-center gap-3`}
          >
            <span
              className={`text-2xl sm:text-3xl font-bold uppercase tracking-tight ${rc.text}`}
            >
              {rec.replace("_", " ")}
            </span>
            <div className="w-full grid grid-cols-2 gap-2 text-xs">
              <div className="bg-slate-900/60 rounded-md px-2 py-1.5">
                <Tooltip text="Fair-value / multi-quarter price objective. Investors scale out as price approaches target, they don't all-or-nothing on it.">
                  <div className="text-[10px] text-slate-500 uppercase">
                    Target
                  </div>
                </Tooltip>
                <div className="text-slate-100 font-mono font-semibold">
                  ${fmt(r.target_price)}
                </div>
              </div>
              <div className="bg-slate-900/60 rounded-md px-2 py-1.5">
                <Tooltip text="Thesis re-evaluation level — not a hard stop. If price breaks here, revisit position sizing and the bull case rather than panic-sell.">
                  <div className="text-[10px] text-slate-500 uppercase">
                    Re-eval
                  </div>
                </Tooltip>
                <div className="text-slate-100 font-mono font-semibold">
                  ${fmt(r.stop_loss)}
                </div>
              </div>
              <div className="bg-slate-900/60 rounded-md px-2 py-1.5">
                <Tooltip text="How strongly the agents agree on this recommendation. Based on consistency across bull/bear theses, research probability spread, and data quality.">
                  <div className="text-[10px] text-slate-500 uppercase">
                    Confidence
                  </div>
                </Tooltip>
                <div className="text-slate-100 font-mono font-semibold flex items-center justify-center gap-1">
                  {fmt(r.confidence, 0)}%
                  {r.conviction_label && (
                    <ConvictionBars label={r.conviction_label} />
                  )}
                </div>
              </div>
              <div className="bg-slate-900/60 rounded-md px-2 py-1.5">
                <div className="text-[10px] text-slate-500 uppercase">Hold</div>
                <div className="text-slate-100 font-semibold text-[11px] truncate">
                  {r.holding_period ?? "—"}
                </div>
              </div>
            </div>
          </div>

          {/* Thesis column */}
          <div className="p-5 flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wide">
                Investment Thesis
              </h3>
              <ThesisQualityBadge
                score={r.thesis_quality_score}
                specificity={r.thesis_specificity}
                falsifiability={r.thesis_falsifiability}
                evidence={r.thesis_evidence}
                consistency={r.thesis_consistency}
                weakest={r.thesis_weakest_link}
                improvement={r.thesis_improvement}
              />
            </div>
            <p className="text-[15px] text-slate-100 leading-relaxed">
              {r.investment_thesis || (
                <span className="text-slate-500 italic">
                  No thesis generated.
                </span>
              )}
            </p>
            {(r.thesis_weakest_link || r.thesis_improvement) && (
              <div className="text-xs text-slate-400 border-t border-slate-800 pt-3 space-y-1">
                {r.thesis_weakest_link && (
                  <div>
                    <span className="text-slate-500 uppercase text-[10px] mr-1">
                      Weakest link:
                    </span>
                    {r.thesis_weakest_link}
                  </div>
                )}
                {r.thesis_improvement && (
                  <div>
                    <span className="text-slate-500 uppercase text-[10px] mr-1">
                      Improve:
                    </span>
                    {r.thesis_improvement}
                  </div>
                )}
              </div>
            )}
            {/* Position row */}
            {r.portfolio_qty != null && (
              <div className="text-xs border-t border-slate-800 pt-3 flex items-center justify-between flex-wrap gap-2">
                <span className="text-slate-400">
                  Position:{" "}
                  <span className="text-slate-200 font-medium">
                    {r.portfolio_qty} shares @ ${fmt(r.portfolio_avg_cost)}
                  </span>
                </span>
                {r.unrealized_pnl != null && (
                  <span
                    className={
                      r.unrealized_pnl >= 0
                        ? "text-emerald-400 font-medium"
                        : "text-red-400 font-medium"
                    }
                  >
                    {r.unrealized_pnl >= 0 ? "+" : ""}${fmt(r.unrealized_pnl)} (
                    {fmt(r.unrealized_pnl_pct)}%)
                  </span>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* RISK READ STRIP — cross-asset + red team + factors (F5 + F6 + Round 12) */}
      {(r.cross_asset_regime ||
        r.cross_asset_stress_score != null ||
        r.red_team_finding ||
        r.factor_composite != null ||
        r.factor_quality != null) && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <CrossAssetCard
            regime={r.cross_asset_regime}
            stress={r.cross_asset_stress_score}
            hyOas={r.cross_asset_hy_oas}
            summary={r.cross_asset_summary}
          />
          <RedTeamCard
            finding={r.red_team_finding}
            severity={r.red_team_severity}
            evidence={r.red_team_evidence}
          />
          <FactorRadar
            q={r.factor_quality}
            v={r.factor_value}
            m={r.factor_momentum}
            lv={r.factor_low_vol}
            composite={r.factor_composite}
          />
        </div>
      )}

      {/* SCORES + PROBABILITIES (compressed, demoted below hero) */}
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_1fr] gap-4">
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 grid grid-cols-4 gap-2">
          <ScoreCircle
            label="Overall"
            value={r.overall_score}
            color="#06b6d4"
            tooltip="Quality-weighted blend: 20% Momentum + 30% Value + 50% Quality. Quality is weighted highest because it compounds over long-horizon holding periods."
          />
          <ScoreCircle
            label="Momentum"
            value={r.momentum_score}
            color="#3b82f6"
            tooltip="Price action and trend strength: recent returns, moving averages, RSI, volume confirmation."
          />
          <ScoreCircle
            label="Value"
            value={r.value_score}
            color="#a855f7"
            tooltip="Valuation vs fundamentals: P/E, P/B, P/S, dividend yield, peer comparison."
          />
          <ScoreCircle
            label="Quality"
            value={r.quality_score}
            color="#f59e0b"
            tooltip="Financial health and durability: profit margins, ROE, debt levels, earnings consistency."
          />
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 space-y-3">
          {r.uncertainty_pct != null && (
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Probability estimate</span>
              <Tooltip text="Wider band = less certainty in the directional call. Driven by confidence level + how much the bull/bear theses disagree.">
                <span className="text-slate-400">
                  ± {r.uncertainty_pct.toFixed(1)} pp range
                </span>
              </Tooltip>
            </div>
          )}
          <div>
            <div className="flex justify-between text-sm mb-1">
              <span className="text-slate-400">Conviction Up</span>
              <span className="text-emerald-400 font-medium">
                {fmt(r.buy_probability, 0)}%
              </span>
            </div>
            <div className="w-full h-2.5 bg-slate-800 rounded-full overflow-hidden">
              <div
                className="h-full bg-emerald-500 rounded-full transition-all"
                style={{ width: `${r.buy_probability}%` }}
              />
            </div>
          </div>
          <div>
            <div className="flex justify-between text-sm mb-1">
              <span className="text-slate-400">Conviction Down</span>
              <span className="text-red-400 font-medium">
                {fmt(r.sell_probability, 0)}%
              </span>
            </div>
            <div className="w-full h-2.5 bg-slate-800 rounded-full overflow-hidden">
              <div
                className="h-full bg-red-500 rounded-full transition-all"
                style={{ width: `${r.sell_probability}%` }}
              />
            </div>
          </div>
        </div>
      </div>

      {/* Tabbed detail sections */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
        <div className="flex border-b border-slate-800 overflow-x-auto">
          {TABS.map((tab) => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={`px-5 py-3 text-sm font-medium whitespace-nowrap transition-colors ${
                activeTab === tab.key
                  ? "text-cyan-400 border-b-2 border-cyan-400 bg-cyan-500/5"
                  : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/50"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <div className="p-6">
          {activeTab === "analysts" && <TabAnalysts report={r} />}
          {activeTab === "debate" && <TabDebate report={r} />}
          {activeTab === "research" && <TabResearch report={r} />}
          {activeTab === "strategy" && <TabStrategy report={r} />}
          {activeTab === "action" && <TabActionPlan report={r} />}
        </div>
      </div>

      {/* Footer placement — collapsed by default when no criticals */}
      <SeverityFlags flags={r.quality_flags ?? []} mode="footer" />
    </div>
  );
}
