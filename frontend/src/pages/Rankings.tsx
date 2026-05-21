import { useEffect, useState, useCallback, useMemo, Fragment } from "react";
import { useNavigate } from "react-router-dom";
import { getPortfolio, getLatestAnalysis, triggerAnalysis } from "../api";
import { useToast } from "../context/ToastContext";
import type { PortfolioHolding, AnalysisRun } from "../types";

interface RankedStock {
  holding: PortfolioHolding;
  analysis: AnalysisRun | null;
}

type SortKey =
  | "rank"
  | "ticker"
  | "position"
  | "pct"
  | "score"
  | "momentum"
  | "value"
  | "quality"
  | "signal"
  | "confidence"
  | "analyzed";

type SortDir = "asc" | "desc";

const REC_RANK: Record<string, number> = {
  strong_buy: 5,
  buy: 4,
  hold: 3,
  sell: 2,
  strong_sell: 1,
};

function fmtDollar(n: number) {
  if (n >= 1_000_000) return `$${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `$${(n / 1_000).toFixed(1)}K`;
  return `$${n.toFixed(0)}`;
}

function daysSince(iso: string | null): number | null {
  if (!iso) return null;
  const diff = Date.now() - new Date(iso).getTime();
  return Math.floor(diff / (1000 * 60 * 60 * 24));
}

function ScoreBar({ value, color }: { value: number; color: string }) {
  const pct = Math.min(value, 100);
  return (
    <div className="w-20 h-2 bg-slate-800 rounded-full overflow-hidden">
      <div
        className={`h-full rounded-full ${color}`}
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}

function SortIcon({ active, dir }: { active: boolean; dir: SortDir }) {
  if (!active) return <span className="text-slate-700 ml-1">↕</span>;
  return (
    <span className="text-cyan-400 ml-1">{dir === "asc" ? "↑" : "↓"}</span>
  );
}

const STALE_WARN_DAYS = 7;
const STALE_DANGER_DAYS = 30;

export default function Rankings() {
  const navigate = useNavigate();
  const { toast } = useToast();
  const [stocks, setStocks] = useState<RankedStock[]>([]);
  const [loading, setLoading] = useState(true);
  const [sortKey, setSortKey] = useState<SortKey>("score");
  const [sortDir, setSortDir] = useState<SortDir>("desc");
  const [bulkRunning, setBulkRunning] = useState(false);
  const [hideUnanalyzed, setHideUnanalyzed] = useState(false);

  const load = useCallback(async () => {
    try {
      const holdings = await getPortfolio();
      const results = await Promise.allSettled(
        holdings.map((h) => getLatestAnalysis(h.ticker)),
      );
      const ranked: RankedStock[] = holdings.map((h, i) => ({
        holding: h,
        analysis: results[i].status === "fulfilled" ? results[i].value : null,
      }));
      setStocks(ranked);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir(key === "ticker" ? "asc" : "desc");
    }
  };

  const totalValue = useMemo(
    () =>
      stocks.reduce((sum, s) => {
        const price = s.analysis?.final_report?.current_price ?? 0;
        return sum + price * s.holding.quantity;
      }, 0),
    [stocks],
  );

  const sortedStocks = useMemo(() => {
    const list = hideUnanalyzed ? stocks.filter((s) => s.analysis) : stocks;
    const mult = sortDir === "asc" ? 1 : -1;
    const get = (s: RankedStock): number | string => {
      const r = s.analysis?.final_report;
      switch (sortKey) {
        case "ticker":
          return s.holding.ticker;
        case "position":
          return (r?.current_price ?? 0) * s.holding.quantity;
        case "pct":
          return (r?.current_price ?? 0) * s.holding.quantity;
        case "score":
          return r?.overall_score ?? -1;
        case "momentum":
          return r?.momentum_score ?? -1;
        case "value":
          return r?.value_score ?? -1;
        case "quality":
          return r?.quality_score ?? -1;
        case "signal":
          return REC_RANK[s.analysis?.recommendation ?? ""] ?? 0;
        case "confidence":
          return r?.confidence ?? -1;
        case "analyzed":
          return s.analysis?.completed_at
            ? new Date(s.analysis.completed_at).getTime()
            : -1;
        default:
          return r?.overall_score ?? -1;
      }
    };
    return [...list].sort((a, b) => {
      // Always group unanalyzed at the bottom, regardless of sort direction
      const aUn = !a.analysis;
      const bUn = !b.analysis;
      if (aUn !== bUn) return aUn ? 1 : -1;
      const av = get(a);
      const bv = get(b);
      if (typeof av === "string" && typeof bv === "string") {
        return av.localeCompare(bv) * mult;
      }
      return ((av as number) - (bv as number)) * mult;
    });
  }, [stocks, sortKey, sortDir, hideUnanalyzed]);

  const staleCount = useMemo(
    () =>
      stocks.filter((s) => {
        const d = daysSince(s.analysis?.completed_at ?? null);
        return d == null || d >= STALE_WARN_DAYS;
      }).length,
    [stocks],
  );

  const handleAnalyze = async (ticker: string) => {
    try {
      await triggerAnalysis(ticker);
      navigate(`/stock/${ticker}`);
    } catch (e) {
      console.error(e);
    }
  };

  const handleReanalyzeStale = async () => {
    const stale = stocks.filter((s) => {
      const d = daysSince(s.analysis?.completed_at ?? null);
      return d == null || d >= STALE_WARN_DAYS;
    });
    if (stale.length === 0) {
      toast("No stale analyses to refresh", "info");
      return;
    }
    setBulkRunning(true);
    let started = 0;
    let failed = 0;
    for (const s of stale) {
      try {
        await triggerAnalysis(s.holding.ticker);
        started++;
      } catch {
        failed++;
      }
    }
    setBulkRunning(false);
    toast(
      `Re-analysis started for ${started} ticker${started === 1 ? "" : "s"}` +
        (failed > 0 ? ` (${failed} failed)` : ""),
      failed > 0 ? "error" : "info",
    );
    load();
  };

  const recColor: Record<string, string> = {
    strong_buy: "text-emerald-400",
    buy: "text-green-400",
    hold: "text-yellow-400",
    sell: "text-orange-400",
    strong_sell: "text-red-400",
  };

  const StaleBadge = ({ days }: { days: number | null }) => {
    if (days == null) return <span className="text-slate-600">—</span>;
    const danger = days >= STALE_DANGER_DAYS;
    const warn = days >= STALE_WARN_DAYS;
    const color = danger
      ? "text-red-400"
      : warn
        ? "text-amber-400"
        : "text-slate-500";
    const label = days === 0 ? "today" : days === 1 ? "1d ago" : `${days}d ago`;
    return <span className={`text-xs ${color}`}>{label}</span>;
  };

  const TH = ({
    label,
    sk,
    align = "center",
    cls = "px-4 py-3",
  }: {
    label: string;
    sk: SortKey;
    align?: "left" | "center" | "right";
    cls?: string;
  }) => (
    <th
      onClick={() => handleSort(sk)}
      className={`text-${align} ${cls} font-medium cursor-pointer select-none hover:text-slate-200 transition-colors`}
    >
      {label}
      <SortIcon active={sortKey === sk} dir={sortDir} />
    </th>
  );

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-4">
      <div className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Stock Rankings</h2>
          <p className="text-sm text-slate-500">
            {stocks.length} holdings · {stocks.length - staleCount} fresh ·{" "}
            <span className="text-amber-400">{staleCount}</span> stale (≥
            {STALE_WARN_DAYS}d)
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label className="flex items-center gap-2 text-xs text-slate-400 cursor-pointer">
            <input
              type="checkbox"
              checked={hideUnanalyzed}
              onChange={(e) => setHideUnanalyzed(e.target.checked)}
              className="accent-cyan-500"
            />
            Hide unanalyzed
          </label>
          <button
            onClick={handleReanalyzeStale}
            disabled={bulkRunning || staleCount === 0}
            className="bg-amber-500/10 text-amber-400 border border-amber-500/30 hover:bg-amber-500/20 disabled:opacity-40 disabled:cursor-not-allowed px-3 py-1.5 rounded text-xs font-medium transition-colors"
          >
            {bulkRunning ? "Queuing…" : `Re-analyze stale (${staleCount})`}
          </button>
        </div>
      </div>

      {loading ? (
        <div className="text-center text-slate-500 py-20">
          Loading rankings...
        </div>
      ) : (
        <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm min-w-[760px]">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400 text-xs uppercase">
                  <th className="text-left px-3 py-2.5 font-medium w-10">#</th>
                  <TH label="Ticker" sk="ticker" align="left" />
                  <TH label="Position" sk="position" align="right" />
                  <TH label="Score" sk="score" />
                  <TH label="Momentum" sk="momentum" cls="px-2 py-2.5" />
                  <TH label="Val" sk="value" cls="px-2 py-2.5" />
                  <TH label="Quality" sk="quality" cls="px-2 py-2.5" />
                  <TH label="Signal" sk="signal" />
                  <TH label="Analyzed" sk="analyzed" />
                  <th className="text-center px-3 py-2.5 font-medium">
                    Action
                  </th>
                </tr>
              </thead>
              <tbody>
                {sortedStocks.map((s, i) => {
                  const r = s.analysis?.final_report;
                  const rec = s.analysis?.recommendation ?? null;
                  const price = r?.current_price ?? 0;
                  const posValue = price * s.holding.quantity;
                  const pctPort =
                    totalValue > 0 ? (posValue / totalValue) * 100 : 0;
                  const days = daysSince(s.analysis?.completed_at ?? null);
                  const prev = i > 0 ? sortedStocks[i - 1] : null;
                  const showDivider =
                    !s.analysis && prev && prev.analysis !== null;
                  return (
                    <Fragment key={s.holding.id}>
                      {showDivider && (
                        <tr className="bg-slate-900/80">
                          <td
                            colSpan={9}
                            className="px-3 py-2 text-[11px] uppercase tracking-wider text-slate-500 border-y border-slate-800"
                          >
                            Not yet analyzed
                          </td>
                        </tr>
                      )}
                      <tr
                        onClick={() => navigate(`/stock/${s.holding.ticker}`)}
                        className="border-b border-slate-800/50 hover:bg-slate-800/50 cursor-pointer transition-colors"
                      >
                        <td className="px-4 py-3 text-slate-500 font-mono">
                          {i + 1}
                        </td>
                        <td className="px-4 py-3">
                          <span className="font-semibold text-slate-100">
                            {s.holding.ticker}
                          </span>
                          {s.holding.name && (
                            <span className="text-xs text-slate-500 ml-2">
                              {s.holding.name}
                            </span>
                          )}
                        </td>
                        <td className="text-right px-3 py-2.5">
                          {price > 0 ? (
                            <span className="text-slate-200 font-medium">
                              {fmtDollar(posValue)}
                            </span>
                          ) : (
                            <span className="text-slate-600">—</span>
                          )}
                        </td>
                        <td className="text-center px-3 py-2.5">
                          {r ? (
                            <div className="flex flex-col items-center gap-1">
                              <span className="font-bold text-lg text-cyan-400 tabular-nums">
                                {r.overall_score.toFixed(1)}
                              </span>
                              <ScoreBar
                                value={r.overall_score}
                                color="bg-cyan-500"
                              />
                            </div>
                          ) : (
                            <span className="text-slate-600">—</span>
                          )}
                        </td>
                        <td className="text-center px-3 py-3">
                          {r ? (
                            <span className="text-blue-400 text-sm font-medium tabular-nums">
                              {r.momentum_score.toFixed(0)}
                            </span>
                          ) : (
                            <span className="text-slate-600">—</span>
                          )}
                        </td>
                        <td className="text-center px-3 py-3">
                          {r ? (
                            <span className="text-purple-400 text-sm font-medium tabular-nums">
                              {r.value_score.toFixed(0)}
                            </span>
                          ) : (
                            <span className="text-slate-600">—</span>
                          )}
                        </td>
                        <td className="text-center px-3 py-3">
                          {r ? (
                            <span className="text-amber-400 text-sm font-medium tabular-nums">
                              {r.quality_score.toFixed(0)}
                            </span>
                          ) : (
                            <span className="text-slate-600">—</span>
                          )}
                        </td>
                        <td className="text-center px-4 py-3">
                          {rec ? (
                            <span
                              className={`font-semibold uppercase text-xs ${recColor[rec] ?? "text-slate-400"}`}
                            >
                              {rec.replace("_", " ")}
                            </span>
                          ) : (
                            <span className="text-slate-600">—</span>
                          )}
                        </td>
                        <td className="text-center px-4 py-3">
                          <StaleBadge days={days} />
                        </td>
                        <td className="text-center px-4 py-3">
                          {!s.analysis ? (
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                handleAnalyze(s.holding.ticker);
                              }}
                              className="bg-cyan-600/20 text-cyan-400 border border-cyan-500/30 hover:bg-cyan-600/30 px-3 py-1 rounded text-xs font-medium transition-colors"
                            >
                              Analyze
                            </button>
                          ) : (
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                navigate(`/stock/${s.holding.ticker}`);
                              }}
                              className="text-cyan-400 hover:text-cyan-300 text-xs font-medium"
                            >
                              View →
                            </button>
                          )}
                        </td>
                      </tr>
                    </Fragment>
                  );
                })}
                {sortedStocks.length === 0 && (
                  <tr>
                    <td
                      colSpan={10}
                      className="text-center py-12 text-slate-500"
                    >
                      {hideUnanalyzed
                        ? "No analyzed stocks. Uncheck the filter to see all holdings."
                        : "No stocks in portfolio yet."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
