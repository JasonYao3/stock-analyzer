import { useEffect, useState, useCallback } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip as RTooltip,
  ResponsiveContainer,
} from "recharts";
import { getObservabilityPhases, getObservabilityRecent } from "../api";
import type {
  ObservabilityPhases,
  ObservabilityCall,
  AgentMetrics,
} from "../types";

function fmtMs(ms: number) {
  if (ms >= 60_000) return `${(ms / 60_000).toFixed(1)}m`;
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)}s`;
  return `${ms}ms`;
}

function fmtCost(usd: number) {
  if (usd >= 1) return `$${usd.toFixed(3)}`;
  if (usd >= 0.001) return `$${usd.toFixed(4)}`;
  return `$${usd.toFixed(6)}`;
}

function fmtTokens(n: number) {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n);
}

function fmtRelTime(ts: number) {
  const seconds = Math.floor(Date.now() / 1000 - ts);
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
}

function StatCard({
  label,
  value,
  hint,
}: {
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
      <div className="text-[11px] uppercase tracking-wide text-slate-500 mb-1">
        {label}
      </div>
      <div className="text-2xl font-bold font-mono text-slate-100">{value}</div>
      {hint && (
        <div className="text-[11px] text-slate-500 mt-1 leading-relaxed">
          {hint}
        </div>
      )}
    </div>
  );
}

function LatencyBars({
  data,
  title,
  hint,
}: {
  data: { name: string; p50: number; p95: number; calls: number }[];
  title: string;
  hint?: string;
}) {
  if (!data.length) return null;
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
      <div className="flex items-baseline justify-between mb-3">
        <h3 className="text-sm font-semibold text-slate-200">{title}</h3>
        {hint && <span className="text-[11px] text-slate-500">{hint}</span>}
      </div>
      <div style={{ height: data.length * 40 + 60 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 5, right: 20, left: 20, bottom: 5 }}
          >
            <CartesianGrid stroke="rgb(30,41,59)" strokeDasharray="3 3" />
            <XAxis
              type="number"
              tick={{ fill: "rgb(148,163,184)", fontSize: 11 }}
              stroke="rgb(71,85,105)"
              tickFormatter={fmtMs}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={120}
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
              formatter={(v, name) => [fmtMs(v as number), name as string]}
            />
            <Bar
              dataKey="p50"
              fill="#06b6d4"
              name="p50"
              radius={[0, 2, 2, 0]}
            />
            <Bar
              dataKey="p95"
              fill="#a855f7"
              name="p95"
              radius={[0, 2, 2, 0]}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function AgentTable({ rows }: { rows: [string, AgentMetrics][] }) {
  if (!rows.length) return null;
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
      <div className="px-5 py-3 border-b border-slate-800">
        <h3 className="text-sm font-semibold text-slate-200">By Agent</h3>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-slate-800/50 text-slate-400">
            <tr>
              <th className="text-left px-4 py-2 font-medium">Agent</th>
              <th className="text-right px-3 py-2 font-medium">Calls</th>
              <th className="text-right px-3 py-2 font-medium">Success</th>
              <th className="text-right px-3 py-2 font-medium">p50</th>
              <th className="text-right px-3 py-2 font-medium">p95</th>
              <th className="text-right px-3 py-2 font-medium">Tokens</th>
              <th className="text-right px-4 py-2 font-medium">Cost</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {rows.map(([name, m]) => (
              <tr key={name} className="hover:bg-slate-800/30">
                <td className="px-4 py-2 text-slate-200 font-mono">{name}</td>
                <td className="text-right px-3 py-2 text-slate-300 font-mono">
                  {m.calls}
                </td>
                <td
                  className={`text-right px-3 py-2 font-mono ${
                    m.success_rate >= 0.99
                      ? "text-emerald-400"
                      : m.success_rate >= 0.9
                        ? "text-amber-400"
                        : "text-red-400"
                  }`}
                >
                  {(m.success_rate * 100).toFixed(1)}%
                </td>
                <td className="text-right px-3 py-2 text-slate-300 font-mono">
                  {fmtMs(m.p50_ms)}
                </td>
                <td className="text-right px-3 py-2 text-slate-300 font-mono">
                  {fmtMs(m.p95_ms)}
                </td>
                <td className="text-right px-3 py-2 text-slate-300 font-mono">
                  {fmtTokens(m.total_tokens)}
                </td>
                <td className="text-right px-4 py-2 text-slate-200 font-mono">
                  {fmtCost(m.cost_usd)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function RecentCallsTable({
  calls,
  filter,
}: {
  calls: ObservabilityCall[];
  filter: string;
}) {
  const filtered = filter
    ? calls.filter(
        (c) =>
          c.agent.toLowerCase().includes(filter.toLowerCase()) ||
          c.model.toLowerCase().includes(filter.toLowerCase()),
      )
    : calls;
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
      <div className="px-5 py-3 border-b border-slate-800 flex items-baseline justify-between">
        <h3 className="text-sm font-semibold text-slate-200">
          Recent Calls ({filtered.length})
        </h3>
      </div>
      <div className="overflow-x-auto max-h-112 overflow-y-auto">
        <table className="w-full text-xs">
          <thead className="bg-slate-800/50 text-slate-400 sticky top-0">
            <tr>
              <th className="text-left px-4 py-2 font-medium">When</th>
              <th className="text-left px-3 py-2 font-medium">Agent</th>
              <th className="text-left px-3 py-2 font-medium">Model</th>
              <th className="text-right px-3 py-2 font-medium">Latency</th>
              <th className="text-right px-3 py-2 font-medium">Tokens</th>
              <th className="text-right px-3 py-2 font-medium">Cost</th>
              <th className="text-center px-4 py-2 font-medium">OK</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {filtered.map((c, i) => (
              <tr key={i} className="hover:bg-slate-800/30">
                <td className="px-4 py-2 text-slate-500">{fmtRelTime(c.ts)}</td>
                <td className="px-3 py-2 text-slate-200 font-mono">
                  {c.agent}
                </td>
                <td className="px-3 py-2 text-slate-400 font-mono truncate max-w-56">
                  {c.model}
                </td>
                <td
                  className={`text-right px-3 py-2 font-mono ${
                    c.latency_ms >= 20000
                      ? "text-red-400"
                      : c.latency_ms >= 8000
                        ? "text-amber-400"
                        : "text-slate-300"
                  }`}
                >
                  {fmtMs(c.latency_ms)}
                </td>
                <td className="text-right px-3 py-2 text-slate-300 font-mono">
                  {fmtTokens(c.prompt_tokens + c.completion_tokens)}
                </td>
                <td className="text-right px-3 py-2 text-slate-300 font-mono">
                  {fmtCost(c.cost_usd)}
                </td>
                <td className="text-center px-4 py-2">
                  {c.success ? (
                    <span className="text-emerald-400">✓</span>
                  ) : (
                    <span className="text-red-400" title={c.error_type ?? ""}>
                      ✗
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function Observability() {
  const [phases, setPhases] = useState<ObservabilityPhases | null>(null);
  const [calls, setCalls] = useState<ObservabilityCall[]>([]);
  const [windowHours, setWindowHours] = useState(24);
  const [filter, setFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [p, r] = await Promise.all([
        getObservabilityPhases(windowHours),
        getObservabilityRecent(100),
      ]);
      setPhases(p);
      setCalls(r.calls);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [windowHours]);

  useEffect(() => {
    load();
  }, [load]);

  const agentRows = phases
    ? Object.entries(phases.by_agent).sort(
        (a, b) => b[1].cost_usd - a[1].cost_usd,
      )
    : [];

  const latencyChartData = agentRows.map(([name, m]) => ({
    name,
    p50: m.p50_ms,
    p95: m.p95_ms,
    calls: m.calls,
  }));

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Observability</h1>
          <p className="text-sm text-slate-400 mt-1">
            Per-agent and per-model LLM call latency, token spend, and error
            rates.
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs">
          <label className="flex items-center gap-1.5">
            <span className="text-slate-500">Window</span>
            <select
              value={windowHours}
              onChange={(e) => setWindowHours(Number(e.target.value))}
              className="bg-slate-900 border border-slate-700 rounded-md px-2 py-1 text-slate-200"
            >
              <option value={1}>1h</option>
              <option value={6}>6h</option>
              <option value={24}>24h</option>
              <option value={72}>3d</option>
              <option value={168}>7d</option>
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

      {phases && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              label="Total Calls"
              value={String(phases.total_calls)}
              hint={`Across ${Object.keys(phases.by_agent).length} agents`}
            />
            <StatCard
              label="Total Cost"
              value={fmtCost(phases.total_cost_usd)}
              hint={`Window: last ${windowHours}h`}
            />
            <StatCard
              label="Unique Models"
              value={String(Object.keys(phases.by_model).length)}
              hint="Distinct LLM endpoints used"
            />
            <StatCard
              label="Avg Cost / Call"
              value={
                phases.total_calls
                  ? fmtCost(phases.total_cost_usd / phases.total_calls)
                  : "—"
              }
            />
          </div>

          {latencyChartData.length > 0 && (
            <LatencyBars
              title="Latency by Agent"
              hint="cyan = p50, purple = p95"
              data={latencyChartData}
            />
          )}

          <AgentTable rows={agentRows} />
        </>
      )}

      <div className="flex items-center justify-between gap-3">
        <h2 className="text-sm font-semibold text-slate-300">Live Tail</h2>
        <input
          type="text"
          placeholder="Filter by agent or model…"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          className="bg-slate-900 border border-slate-700 rounded-md px-3 py-1 text-xs text-slate-200 w-64"
        />
      </div>
      <RecentCallsTable calls={calls} filter={filter} />

      {loading && !phases && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-10 text-center text-slate-400">
          Loading observability metrics…
        </div>
      )}
      {phases && phases.total_calls === 0 && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 text-center text-slate-400 text-sm">
          No LLM calls in the last {windowHours}h. Run an analysis from the
          Dashboard to populate metrics.
        </div>
      )}
    </div>
  );
}
