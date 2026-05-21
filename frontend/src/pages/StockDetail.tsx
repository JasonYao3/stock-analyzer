import { useEffect, useState, useCallback, useRef } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { getLatestAnalysis, triggerAnalysis, cancelAnalysis } from "../api";
import { useAnalysisTracker } from "../context/AnalysisContext";
import { useToast } from "../context/ToastContext";
import type { AnalysisRun } from "../types";
import AnalysisResults from "../components/AnalysisResults";
import StockChart from "../components/StockChart";

// Module-level cache so analysis survives navigation
const analysisCache = new Map<string, AnalysisRun>();

export default function StockDetail() {
  const { ticker } = useParams<{ ticker: string }>();
  const navigate = useNavigate();
  const { startTracking, stopTracking, getRunning } = useAnalysisTracker();
  const { toast } = useToast();
  const [run, setRun] = useState<AnalysisRun | null>(() =>
    ticker ? (analysisCache.get(ticker) ?? null) : null,
  );
  const [previousRun, setPreviousRun] = useState<AnalysisRun | null>(() =>
    ticker ? (analysisCache.get(ticker) ?? null) : null,
  );
  const [loading, setLoading] = useState(
    () => !(ticker && analysisCache.has(ticker)),
  );
  const [error, setError] = useState("");
  const [chartInfo, setChartInfo] = useState<Record<string, any>>({});

  // Get tracked run from context (context handles all polling)
  const trackedRun = ticker ? getRunning(ticker) : undefined;

  const load = useCallback(async () => {
    if (!ticker) return;
    try {
      const data = await getLatestAnalysis(ticker);
      setRun(data);
      if (data.status === "completed") {
        setPreviousRun(data);
        if (ticker) analysisCache.set(ticker, data);
      }
    } catch (e: any) {
      if (e.message?.includes("404")) {
        setError(
          `No analysis found for ${ticker}. Click "Run Analysis" to start.`,
        );
      } else {
        setError(String(e));
      }
    } finally {
      setLoading(false);
    }
  }, [ticker]);

  useEffect(() => {
    load();
  }, [load]);

  // Sync context run data into local state (context handles polling, not us)
  const lastToastedRunId = useRef<number | null>(null);
  useEffect(() => {
    if (trackedRun?.run) {
      setRun(trackedRun.run);
      setLoading(false);
      setError("");
      // When completed, update previousRun and show toast (once per run_id)
      if (trackedRun.run.status === "completed") {
        setPreviousRun(trackedRun.run);
        if (ticker) analysisCache.set(ticker, trackedRun.run);
        const runId = trackedRun.run.id;
        if (runId != null && lastToastedRunId.current !== runId) {
          lastToastedRunId.current = runId;
          toast(`Analysis for ${ticker} completed!`, "success");
        }
      }
    }
  }, [trackedRun?.run, ticker, toast]);

  const handleRunAnalysis = async () => {
    if (!ticker) return;
    setError("");
    // Save current completed run as previous before starting new analysis
    if (run?.status === "completed") {
      setPreviousRun(run);
    }
    try {
      const res = await triggerAnalysis(ticker);
      startTracking(ticker, res.run_id);
      toast(`Analysis started for ${ticker}`, "info");
      setTimeout(async () => {
        await load();
      }, 1000);
    } catch (e) {
      setError(String(e));
    }
  };

  const handleCancel = async () => {
    if (!ticker || !run) return;
    try {
      await cancelAnalysis(run.id);
      stopTracking(ticker);
      toast(`Analysis cancelled for ${ticker}`, "info");
      // Restore previous run if available
      if (previousRun) {
        setRun(previousRun);
      } else {
        await load();
      }
    } catch {
      toast("Failed to cancel analysis", "error");
    }
  };

  const isRunning = run?.status === "running" || run?.status === "pending";
  // Show completed analysis (either current or previous) while new one is running
  const completedRun = run?.status === "completed" ? run : previousRun;

  // Live elapsed timer while analysis is running
  const [elapsed, setElapsed] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (!isRunning) {
      setElapsed(null);
      return;
    }
    const startMs = trackedRun?.startedAt ?? Date.now();
    const tick = () => {
      const diff = Math.floor((Date.now() - startMs) / 1000);
      const m = Math.floor(diff / 60);
      const s = diff % 60;
      setElapsed(m > 0 ? `${m}m ${s}s` : `${s}s`);
    };
    tick();
    timerRef.current = setInterval(tick, 1000);
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [isRunning, trackedRun?.startedAt]);

  // Extract metadata from chart info (available immediately) or analysis data (after run)
  const fundData = (completedRun ?? run)?.final_report?.fundamentals_analysis;
  const earningsData = (completedRun ?? run)?.final_report?.earnings_analysis;
  const name = chartInfo.name;
  const sector = chartInfo.sector || fundData?.sector || earningsData?.sector;
  const industry =
    chartInfo.industry || fundData?.industry || earningsData?.industry;
  const nextEarnings =
    chartInfo.next_earnings_date ||
    fundData?.next_earnings_date ||
    earningsData?.next_earnings_date;
  const quarter =
    chartInfo.most_recent_quarter ||
    fundData?.quarter_date ||
    earningsData?.quarter_date;
  const currency = chartInfo.currency;
  const exchange = chartInfo.exchange;
  const headerPrice =
    chartInfo.price ?? (completedRun ?? run)?.final_report?.current_price;
  const headerChangePct = chartInfo.change_pct;

  // Compute runtime
  const runtime = (() => {
    const source = completedRun ?? run;
    if (!source?.started_at || !source?.completed_at) return null;
    const ms =
      new Date(source.completed_at).getTime() -
      new Date(source.started_at).getTime();
    if (ms <= 0) return null;
    const secs = Math.floor(ms / 1000);
    const mins = Math.floor(secs / 60);
    const remSecs = secs % 60;
    return mins > 0 ? `${mins}m ${remSecs}s` : `${secs}s`;
  })();

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div className="flex items-start gap-4 min-w-0">
          <button
            onClick={() => navigate("/")}
            className="text-slate-400 hover:text-slate-200 transition-colors mt-1"
          >
            ← Back
          </button>
          <div className="min-w-0">
            {/* Line 1: ticker · price · change · running indicator */}
            <div className="flex items-center gap-3 flex-wrap">
              <h1 className="text-2xl font-bold text-slate-100">{ticker}</h1>
              {headerPrice != null && (
                <span className="text-slate-200 text-xl font-medium tabular-nums">
                  ${Number(headerPrice).toFixed(2)}
                  {currency && currency !== "USD" && (
                    <span className="text-slate-500 text-sm ml-1">
                      {currency}
                    </span>
                  )}
                </span>
              )}
              {headerChangePct != null && (
                <span
                  className={`text-sm font-medium ${headerChangePct >= 0 ? "text-emerald-400" : "text-red-400"}`}
                >
                  {headerChangePct >= 0 ? "+" : ""}
                  {headerChangePct.toFixed(2)}%
                </span>
              )}
              {isRunning && (
                <>
                  <span className="relative flex h-3 w-3">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-cyan-400 opacity-75" />
                    <span className="relative inline-flex rounded-full h-3 w-3 bg-cyan-500" />
                  </span>
                  <span className="text-xs text-cyan-400">
                    Phase {run?.current_phase ?? 0}/5
                  </span>
                  <div className="w-24 h-1.5 bg-slate-800 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 rounded-full transition-all duration-1000"
                      style={{
                        width: `${Math.min(((run?.current_phase ?? 0) / 5) * 100, 100)}%`,
                      }}
                    />
                  </div>
                  {elapsed && (
                    <span className="text-xs text-slate-400 tabular-nums">
                      {elapsed}
                    </span>
                  )}
                </>
              )}
            </div>
            {/* Line 2: company name · sector / industry · exchange */}
            {(name || sector || industry || exchange) && (
              <div className="text-xs text-slate-400 mt-1 truncate">
                {name && <span className="text-slate-300">{name}</span>}
                {(sector || industry) && name && (
                  <span className="text-slate-600 mx-1.5">·</span>
                )}
                {sector && <span>{sector}</span>}
                {industry && <span> / {industry}</span>}
                {exchange && (
                  <>
                    <span className="text-slate-600 mx-1.5">·</span>
                    <span>{exchange}</span>
                  </>
                )}
              </div>
            )}
            {/* Line 3: quarter · next earnings */}
            {(quarter || nextEarnings) && (
              <div className="flex items-center gap-3 mt-0.5 text-xs">
                {quarter && (
                  <span className="text-slate-500">Q: {quarter}</span>
                )}
                {nextEarnings && (
                  <span className="text-amber-400/80 font-medium">
                    Next Earnings: {nextEarnings}
                  </span>
                )}
              </div>
            )}
            {/* Line 4: analysis metadata */}
            {(run?.completed_at || runtime) && (
              <div className="flex items-center gap-3 mt-0.5 text-xs text-slate-500">
                {run?.completed_at && run.status === "completed" && (
                  <span>
                    Analyzed{" "}
                    {new Date(run.completed_at).toLocaleDateString("en-US", {
                      month: "short",
                      day: "numeric",
                      year: "numeric",
                    })}
                  </span>
                )}
                {runtime && <span>Runtime: {runtime}</span>}
                {run?.model_used && (
                  <span className="bg-slate-800 px-1.5 py-0.5 rounded text-slate-400">
                    {run.model_used
                      .replace("openrouter/", "")
                      .replace("ollama/", "")}
                  </span>
                )}
              </div>
            )}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleRunAnalysis}
            disabled={isRunning}
            className="bg-cyan-600 hover:bg-cyan-500 disabled:bg-cyan-800 disabled:text-cyan-400/50 text-white px-5 py-2.5 rounded-lg text-sm font-medium transition-colors"
          >
            {isRunning ? "Analysis Running..." : "Run Analysis"}
          </button>
          {isRunning && (
            <button
              onClick={handleCancel}
              className="bg-slate-800 hover:bg-red-600/20 text-red-400 border border-red-500/30 px-4 py-2.5 rounded-lg text-sm font-medium transition-colors"
            >
              Cancel
            </button>
          )}
        </div>
      </div>

      {/* Chart + Fundamentals */}
      {ticker && <StockChart ticker={ticker} onInfoLoaded={setChartInfo} />}

      {/* Running hint */}
      {isRunning && (
        <div className="text-xs text-slate-500 text-center">
          Analysis running in background — you can navigate away
        </div>
      )}

      {loading && !run && (
        <div className="space-y-4 animate-pulse">
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-3">
            <div className="h-6 w-40 bg-slate-800 rounded" />
            <div className="h-4 w-72 bg-slate-800 rounded" />
            <div className="h-4 w-56 bg-slate-800 rounded" />
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            {[0, 1, 2, 3].map((i) => (
              <div
                key={i}
                className="bg-slate-900 border border-slate-800 rounded-xl p-5 h-32 flex items-center justify-center"
              >
                <div className="w-16 h-16 rounded-full bg-slate-800" />
              </div>
            ))}
          </div>
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-2">
            <div className="h-4 w-2/3 bg-slate-800 rounded" />
            <div className="h-4 w-1/2 bg-slate-800 rounded" />
            <div className="h-4 w-3/4 bg-slate-800 rounded" />
          </div>
        </div>
      )}

      {error && !run && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-12 text-center">
          <div className="text-4xl mb-4">🔍</div>
          <p className="text-slate-400 mb-4">{error}</p>
          <button
            onClick={handleRunAnalysis}
            className="bg-cyan-600 hover:bg-cyan-500 text-white px-6 py-2.5 rounded-lg text-sm font-medium transition-colors"
          >
            Run Analysis
          </button>
        </div>
      )}

      {/* Show completed analysis (current or previous while re-running) */}
      {completedRun?.final_report && (
        <div className={isRunning ? "opacity-60" : ""}>
          {isRunning && (
            <div className="text-xs text-slate-500 mb-2">
              Showing previous analysis — new analysis in progress...
            </div>
          )}
          <AnalysisResults run={completedRun} />
        </div>
      )}

      {run && run.status === "failed" && (
        <div className="bg-red-900/20 border border-red-800 rounded-xl p-6">
          <h3 className="text-red-400 font-semibold mb-2">Analysis Failed</h3>
          <p className="text-slate-400 text-sm">
            The analysis pipeline encountered an error. Try running it again.
          </p>
          <button
            onClick={handleRunAnalysis}
            className="mt-3 bg-red-600 hover:bg-red-500 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
          >
            Retry Analysis
          </button>
        </div>
      )}
    </div>
  );
}
