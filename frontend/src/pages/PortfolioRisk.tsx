import { useEffect, useState, useCallback } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  ResponsiveContainer,
  Cell,
  Tooltip as RTooltip,
  ReferenceLine,
} from "recharts";
import { getPortfolioRisk } from "../api";
import type { PortfolioRisk } from "../types";

function fmtUSD(n: number | null | undefined, digits = 0) {
  if (n == null) return "—";
  if (Math.abs(n) >= 1e6) return `$${(n / 1e6).toFixed(2)}M`;
  if (Math.abs(n) >= 1e3) return `$${(n / 1e3).toFixed(1)}K`;
  return `$${n.toFixed(digits)}`;
}

function fmtPct(n: number | null | undefined, digits = 1) {
  return n == null ? "—" : `${n.toFixed(digits)}%`;
}

function severityFromFlag(flag: string): "critical" | "warn" | "info" {
  if (/single_name|high_var|high_beta_portfolio/.test(flag)) return "critical";
  if (/sector_(over|under)weight|redundant|low_beta/.test(flag)) return "warn";
  return "info";
}

function StatCard({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: "default" | "good" | "warn" | "bad";
}) {
  const toneStyles: Record<string, string> = {
    default: "text-slate-100",
    good: "text-emerald-400",
    warn: "text-amber-400",
    bad: "text-red-400",
  };
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
      <div className="text-[11px] uppercase tracking-wide text-slate-500 mb-1">
        {label}
      </div>
      <div className={`text-2xl font-bold font-mono ${toneStyles[tone]}`}>
        {value}
      </div>
      {hint && (
        <div className="text-[11px] text-slate-500 mt-1 leading-relaxed">
          {hint}
        </div>
      )}
    </div>
  );
}

function BetaGauge({ beta }: { beta: number | null }) {
  if (beta == null) {
    return <StatCard label="Portfolio β" value="—" hint="Insufficient data" />;
  }
  const tone =
    beta >= 1.4 ? "bad" : beta <= 0.6 ? "warn" : beta >= 1.15 ? "warn" : "good";
  const hint =
    beta >= 1.4
      ? "High beta — overweight cyclicality vs SPY"
      : beta <= 0.6
        ? "Low beta — defensive vs SPY"
        : "In-line with broad market";
  return (
    <StatCard
      label="Portfolio β (vs SPY)"
      value={beta.toFixed(2)}
      hint={hint}
      tone={tone}
    />
  );
}

function SectorGapChart({ gaps }: { gaps: Record<string, number> }) {
  const data = Object.entries(gaps)
    .map(([sector, gap]) => ({ sector, gap }))
    .sort((a, b) => Math.abs(b.gap) - Math.abs(a.gap));
  if (!data.length) return null;
  const max = Math.max(20, ...data.map((d) => Math.abs(d.gap)));
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
      <div className="flex items-baseline justify-between mb-3">
        <h3 className="text-sm font-semibold text-slate-200">
          Sector Tilt vs SPY
        </h3>
        <span className="text-[11px] text-slate-500">
          Active bets (pp over/under benchmark)
        </span>
      </div>
      <div style={{ height: data.length * 32 + 40 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 5, right: 30, left: 20, bottom: 5 }}
          >
            <CartesianGrid stroke="rgb(30,41,59)" strokeDasharray="3 3" />
            <XAxis
              type="number"
              domain={[-max, max]}
              tick={{ fill: "rgb(148,163,184)", fontSize: 11 }}
              stroke="rgb(71,85,105)"
            />
            <YAxis
              type="category"
              dataKey="sector"
              width={140}
              tick={{ fill: "rgb(203,213,225)", fontSize: 11 }}
              stroke="rgb(71,85,105)"
            />
            <RTooltip
              cursor={{ fill: "rgba(30,41,59,0.5)" }}
              contentStyle={{
                background: "rgb(15,23,42)",
                border: "1px solid rgb(51,65,85)",
                borderRadius: 8,
                fontSize: 12,
                color: "rgb(226,232,240)",
              }}
              labelStyle={{ color: "rgb(203,213,225)", fontWeight: 600 }}
              itemStyle={{ color: "rgb(226,232,240)" }}
              formatter={(v) => [
                `${(v as number) >= 0 ? "+" : ""}${(v as number).toFixed(1)} pp`,
                "Gap vs SPY",
              ]}
            />
            <ReferenceLine x={0} stroke="rgb(100,116,139)" />
            <Bar dataKey="gap" radius={[0, 4, 4, 0]}>
              {data.map((d, i) => (
                <Cell
                  key={i}
                  fill={
                    d.gap >= 15
                      ? "#ef4444"
                      : d.gap >= 5
                        ? "#f59e0b"
                        : d.gap <= -10
                          ? "#fb923c"
                          : "#06b6d4"
                  }
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function SectorWeightsList({ weights }: { weights: Record<string, number> }) {
  const entries = Object.entries(weights);
  if (!entries.length) return null;
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
      <h3 className="text-sm font-semibold text-slate-200 mb-3">
        Sector Weights
      </h3>
      <div className="space-y-2">
        {entries.map(([sector, pct]) => (
          <div key={sector}>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-slate-300">{sector}</span>
              <span className="font-mono text-slate-200">
                {pct.toFixed(1)}%
              </span>
            </div>
            <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
              <div
                className="h-full bg-cyan-500 rounded-full"
                style={{ width: `${Math.min(100, pct)}%` }}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function RedundantPairs({
  pairs,
}: {
  pairs: PortfolioRisk["redundant_pairs"];
}) {
  if (!pairs.length) {
    return (
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
        <h3 className="text-sm font-semibold text-slate-200 mb-2">
          Redundant Pairs
        </h3>
        <p className="text-xs text-slate-500">
          No pairs above the correlation threshold. Positions are reasonably
          differentiated.
        </p>
      </div>
    );
  }
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
      <div className="flex items-baseline justify-between mb-3">
        <h3 className="text-sm font-semibold text-slate-200">
          Redundant Pairs
        </h3>
        <span className="text-[11px] text-slate-500">
          ρ ≥ threshold over lookback
        </span>
      </div>
      <ul className="space-y-1.5">
        {pairs.map((p, i) => (
          <li
            key={i}
            className="flex items-center justify-between bg-slate-800/40 border border-slate-800 rounded-md px-3 py-1.5 text-xs"
          >
            <span className="font-mono text-slate-200">
              {p.pair[0]} <span className="text-slate-500">↔</span> {p.pair[1]}
            </span>
            <span
              className={`font-mono font-semibold ${
                p.rho >= 0.95
                  ? "text-red-400"
                  : p.rho >= 0.9
                    ? "text-amber-400"
                    : "text-slate-300"
              }`}
            >
              ρ {p.rho.toFixed(3)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function FlagList({ flags }: { flags: string[] }) {
  if (!flags.length) return null;
  const sorted = [...flags].sort((a, b) => {
    const order = { critical: 0, warn: 1, info: 2 };
    return order[severityFromFlag(a)] - order[severityFromFlag(b)];
  });
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
      <h3 className="text-sm font-semibold text-slate-200 mb-3">Risk Flags</h3>
      <ul className="space-y-1.5">
        {sorted.map((f, i) => {
          const sev = severityFromFlag(f);
          const styles = {
            critical: "bg-red-500/10 border-red-500/40 text-red-300",
            warn: "bg-amber-500/10 border-amber-500/30 text-amber-200",
            info: "bg-slate-800/40 border-slate-700/40 text-slate-300",
          };
          return (
            <li
              key={i}
              className={`border rounded-md px-3 py-1.5 text-xs ${styles[sev]}`}
            >
              <span className="uppercase text-[10px] opacity-70 mr-2">
                {sev}
              </span>
              {f.replace(/_/g, " ")}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export default function PortfolioRiskPage() {
  const [data, setData] = useState<PortfolioRisk | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lookback, setLookback] = useState(90);
  const [threshold, setThreshold] = useState(0.85);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const d = await getPortfolioRisk(lookback, threshold);
      setData(d);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [lookback, threshold]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Portfolio Risk</h1>
          <p className="text-sm text-slate-400 mt-1">
            Concentration, factor exposures, correlation redundancy, and
            parametric VaR.
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs">
          <label className="flex items-center gap-1.5">
            <span className="text-slate-500">Lookback</span>
            <select
              value={lookback}
              onChange={(e) => setLookback(Number(e.target.value))}
              className="bg-slate-900 border border-slate-700 rounded-md px-2 py-1 text-slate-200"
            >
              <option value={30}>30d</option>
              <option value={90}>90d</option>
              <option value={180}>180d</option>
              <option value={365}>1y</option>
            </select>
          </label>
          <label className="flex items-center gap-1.5">
            <span className="text-slate-500">ρ threshold</span>
            <select
              value={threshold}
              onChange={(e) => setThreshold(Number(e.target.value))}
              className="bg-slate-900 border border-slate-700 rounded-md px-2 py-1 text-slate-200"
            >
              <option value={0.7}>0.70</option>
              <option value={0.8}>0.80</option>
              <option value={0.85}>0.85</option>
              <option value={0.9}>0.90</option>
            </select>
          </label>
          <button
            onClick={load}
            disabled={loading}
            className="px-3 py-1 bg-cyan-500/20 border border-cyan-500/40 text-cyan-300 rounded-md hover:bg-cyan-500/30 disabled:opacity-50"
          >
            {loading ? "Loading…" : "Refresh"}
          </button>
        </div>
      </header>

      {error && (
        <div className="bg-red-500/10 border border-red-500/40 text-red-300 rounded-xl p-4 text-sm">
          {error}
        </div>
      )}

      {data && (
        <>
          {data.position_count === 0 ? (
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-10 text-center text-slate-400">
              Portfolio is empty. Add holdings from the Dashboard.
            </div>
          ) : (
            <>
              {/* Top stat row */}
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <StatCard
                  label="Total Value"
                  value={fmtUSD(data.total_value)}
                  hint={`${data.position_count} positions`}
                />
                <BetaGauge beta={data.portfolio_beta} />
                <StatCard
                  label="VaR 95% (1-day)"
                  value={fmtPct(data.var_95_1d_pct, 2)}
                  hint={
                    data.var_95_1d_usd != null
                      ? `≈ ${fmtUSD(Math.abs(data.var_95_1d_usd))} expected worst-case daily loss`
                      : "Insufficient history"
                  }
                  tone={
                    data.var_95_1d_pct == null
                      ? "default"
                      : data.var_95_1d_pct >= 3
                        ? "bad"
                        : data.var_95_1d_pct >= 2
                          ? "warn"
                          : "good"
                  }
                />
                <StatCard
                  label="Concentration Flags"
                  value={String(data.concentration_flags.length)}
                  hint={
                    data.concentration_flags.length
                      ? "Sector overweights or single-name >20%"
                      : "Diversified within limits"
                  }
                  tone={
                    data.concentration_flags.length >= 3
                      ? "bad"
                      : data.concentration_flags.length
                        ? "warn"
                        : "good"
                  }
                />
              </div>

              {/* Summary card */}
              <div className="bg-slate-900/60 border border-slate-800 border-l-4 border-l-cyan-500 rounded-xl p-4">
                <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-2">
                  Risk Read
                </h3>
                <p className="text-sm text-slate-200 leading-relaxed">
                  {data.summary}
                </p>
              </div>

              {/* Charts grid */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <SectorGapChart gaps={data.sector_gaps_vs_spy} />
                <SectorWeightsList weights={data.sector_weights} />
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <RedundantPairs pairs={data.redundant_pairs} />
                <FlagList flags={data.flags} />
              </div>
            </>
          )}
        </>
      )}

      {loading && !data && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-10 text-center text-slate-400">
          Loading portfolio risk…
        </div>
      )}
    </div>
  );
}
