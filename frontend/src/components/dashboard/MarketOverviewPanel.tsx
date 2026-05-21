import type { MarketIndex } from "../../types";
import { Sparkline } from "../Sparkline";
import { formatNum } from "../../lib/format";

interface Props {
  indices: MarketIndex[];
  loading: boolean;
  refreshing: boolean;
  refreshedAt: Date | null;
}

export function MarketOverviewPanel({
  indices,
  loading,
  refreshing,
  refreshedAt,
}: Props) {
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold text-slate-300 uppercase tracking-wide">
            Market Overview
          </h2>
          {refreshing && (
            <svg
              className="animate-spin h-3.5 w-3.5 text-cyan-400"
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
              />
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              />
            </svg>
          )}
        </div>
        {refreshedAt && (
          <span className="text-xs text-slate-500">
            Updated {refreshedAt.toLocaleTimeString()} · auto-refreshes every 2
            min
          </span>
        )}
      </div>
      <div
        className={`grid grid-cols-2 sm:grid-cols-5 gap-3 ${refreshing && indices.length > 0 ? "opacity-60 transition-opacity" : ""}`}
      >
        {loading
          ? Array.from({ length: 5 }).map((_, i) => (
              <div
                key={i}
                className="bg-slate-800/50 rounded-lg p-3 animate-pulse"
              >
                <div className="h-3 w-16 bg-slate-700 rounded mb-2" />
                <div className="h-5 w-20 bg-slate-700 rounded mb-1" />
                <div className="h-3 w-12 bg-slate-700 rounded" />
              </div>
            ))
          : indices.map((idx) => {
              const pos = idx.change_pct >= 0;
              return (
                <div
                  key={idx.symbol}
                  className="bg-slate-800/50 border border-slate-700/50 rounded-lg p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-xs text-slate-400 truncate">
                      {idx.name}
                    </div>
                    <Sparkline data={idx.sparkline} positive={pos} />
                  </div>
                  <div className="flex items-baseline gap-2 mt-1.5">
                    <div className="text-xl font-bold text-slate-100 tabular-nums">
                      {formatNum(idx.price)}
                    </div>
                    <div
                      className={`text-sm font-medium tabular-nums ${pos ? "text-emerald-400" : "text-red-400"}`}
                    >
                      {pos ? "+" : ""}
                      {formatNum(idx.change_pct)}%
                    </div>
                  </div>
                  <div className="mt-2 pt-2 border-t border-slate-700/50 grid grid-cols-2 gap-x-3 gap-y-0.5 text-[11px] text-slate-500">
                    <div className="flex justify-between">
                      <span>O</span>
                      <span className="text-slate-300 tabular-nums">
                        {idx.open != null ? formatNum(idx.open) : "—"}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span>C</span>
                      <span className="text-slate-300 tabular-nums">
                        {idx.previous_close != null
                          ? formatNum(idx.previous_close)
                          : "—"}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span>H</span>
                      <span className="text-slate-300 tabular-nums">
                        {idx.high != null ? formatNum(idx.high) : "—"}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span>L</span>
                      <span className="text-slate-300 tabular-nums">
                        {idx.low != null ? formatNum(idx.low) : "—"}
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
      </div>
    </div>
  );
}
