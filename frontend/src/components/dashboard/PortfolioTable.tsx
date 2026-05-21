import type { PortfolioHolding } from "../../types";
import { Sparkline } from "../Sparkline";
import { RecBadge } from "../RecBadge";
import { formatNum } from "../../lib/format";

export type SortDir = "asc" | "desc";

interface Props {
  holdings: PortfolioHolding[];
  miniCharts: Record<string, number[]>;
  running: Record<string, unknown>;
  analyzing: Record<string, boolean>;
  sortKey: string;
  sortDir: SortDir;
  onSort: (key: string) => void;
  onRowClick: (ticker: string) => void;
  onAnalyze: (ticker: string) => void;
  onCancel: (e: React.MouseEvent, ticker: string) => void;
  onEdit: (e: React.MouseEvent, h: PortfolioHolding) => void;
  onDelete: (e: React.MouseEvent, id: number, ticker: string) => void;
}

function SortIcon({ active, dir }: { active: boolean; dir: SortDir }) {
  return (
    <span
      className={`ml-1 text-[10px] ${active ? "text-cyan-400" : "text-slate-600"}`}
    >
      {active ? (dir === "asc" ? "▲" : "▼") : "⇅"}
    </span>
  );
}

export function PortfolioTable({
  holdings,
  miniCharts,
  running,
  analyzing,
  sortKey,
  sortDir,
  onSort,
  onRowClick,
  onAnalyze,
  onCancel,
  onEdit,
  onDelete,
}: Props) {
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-800 text-xs uppercase">
            <th
              onClick={() => onSort("ticker")}
              className="text-left px-4 py-3 font-medium text-slate-400 cursor-pointer select-none hover:text-slate-200"
            >
              Ticker
              <SortIcon active={sortKey === "ticker"} dir={sortDir} />
            </th>
            <th className="text-left px-4 py-3 font-medium text-slate-400">
              Sector
            </th>
            <th className="px-2 py-3 font-medium text-slate-400">1M</th>
            <th
              onClick={() => onSort("current_price")}
              className="text-right px-4 py-3 font-medium text-slate-400 cursor-pointer select-none hover:text-slate-200"
            >
              Price
              <SortIcon active={sortKey === "current_price"} dir={sortDir} />
            </th>
            <th className="text-right px-4 py-3 font-medium text-slate-400">
              Qty
            </th>
            <th className="text-right px-4 py-3 font-medium text-slate-400">
              Avg Cost
            </th>
            <th
              onClick={() => onSort("market_value")}
              className="text-right px-4 py-3 font-medium text-slate-400 cursor-pointer select-none hover:text-slate-200"
            >
              Mkt Value
              <SortIcon active={sortKey === "market_value"} dir={sortDir} />
            </th>
            <th
              onClick={() => onSort("unrealized_pnl")}
              className="text-right px-4 py-3 font-medium text-slate-400 cursor-pointer select-none hover:text-slate-200"
            >
              P&L
              <SortIcon active={sortKey === "unrealized_pnl"} dir={sortDir} />
            </th>
            <th
              onClick={() => onSort("latest_score")}
              className="text-right px-4 py-3 font-medium text-slate-400 cursor-pointer select-none hover:text-slate-200"
            >
              Score
              <SortIcon active={sortKey === "latest_score"} dir={sortDir} />
            </th>
            <th className="text-center px-4 py-3 font-medium text-slate-400">
              Signal
            </th>
            <th className="text-center px-4 py-3 font-medium text-slate-400">
              Action
            </th>
            <th className="w-10" />
          </tr>
        </thead>
        <tbody>
          {holdings.length === 0 ? (
            <tr>
              <td colSpan={13} className="text-center py-12 text-slate-500">
                <div className="space-y-3">
                  <div className="text-4xl">📈</div>
                  <div className="text-lg font-medium text-slate-400">
                    No matches
                  </div>
                </div>
              </td>
            </tr>
          ) : (
            holdings.map((h) => {
              const isRunning = !!running[h.ticker];
              return (
                <tr
                  key={h.id}
                  onClick={() => onRowClick(h.ticker)}
                  className="border-b border-slate-800/50 hover:bg-slate-800/50 cursor-pointer transition-colors group"
                >
                  <td className="px-4 py-2.5">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-slate-100">
                        {h.ticker}
                      </span>
                      {h.currency !== "USD" && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20">
                          {h.currency}
                        </span>
                      )}
                      {isRunning && (
                        <span className="relative flex h-2 w-2">
                          <span className="animate-ping absolute h-full w-full rounded-full bg-cyan-400 opacity-75" />
                          <span className="relative rounded-full h-2 w-2 bg-cyan-500" />
                        </span>
                      )}
                    </div>
                    {h.name && (
                      <div className="text-xs text-slate-500">{h.name}</div>
                    )}
                  </td>
                  <td
                    className="px-4 py-2.5 text-xs text-slate-400 max-w-40"
                    title={h.sector || undefined}
                  >
                    {h.sector || "—"}
                  </td>
                  <td className="px-2 py-2.5">
                    {miniCharts[h.ticker] ? (
                      <Sparkline
                        data={miniCharts[h.ticker]}
                        width={60}
                        height={24}
                        positive={
                          miniCharts[h.ticker].length >= 2
                            ? miniCharts[h.ticker][
                                miniCharts[h.ticker].length - 1
                              ] >= miniCharts[h.ticker][0]
                            : true
                        }
                      />
                    ) : (
                      <div style={{ width: 60, height: 24 }} />
                    )}
                  </td>
                  <td className="text-right px-4 py-2.5 text-slate-200">
                    {h.current_price ? `$${formatNum(h.current_price)}` : "—"}
                  </td>
                  <td className="text-right px-4 py-2.5 text-slate-300">
                    {h.quantity || "—"}
                  </td>
                  <td className="text-right px-4 py-2.5 text-slate-300">
                    {h.avg_cost ? `$${formatNum(h.avg_cost)}` : "—"}
                  </td>
                  <td className="text-right px-4 py-2.5 text-slate-200 font-medium">
                    {h.market_value != null && h.market_value > 0
                      ? `$${formatNum(h.market_value)}`
                      : "—"}
                  </td>
                  <td className="text-right px-4 py-2.5">
                    {h.unrealized_pnl != null ? (
                      <span
                        className={
                          h.unrealized_pnl >= 0
                            ? "text-emerald-400"
                            : "text-red-400"
                        }
                      >
                        {h.unrealized_pnl >= 0 ? "+" : ""}$
                        {formatNum(h.unrealized_pnl)}
                        {h.unrealized_pnl_pct != null && (
                          <span className="text-xs ml-1">
                            ({h.unrealized_pnl_pct >= 0 ? "+" : ""}
                            {formatNum(h.unrealized_pnl_pct)}%)
                          </span>
                        )}
                      </span>
                    ) : (
                      <span className="text-slate-600">—</span>
                    )}
                  </td>
                  <td className="text-right px-4 py-2.5">
                    {h.latest_score != null ? (
                      <span className="font-semibold text-cyan-400">
                        {h.latest_score.toFixed(1)}
                      </span>
                    ) : (
                      <span className="text-slate-600">—</span>
                    )}
                  </td>
                  <td className="text-center px-4 py-2.5">
                    <RecBadge rec={h.latest_recommendation} />
                  </td>
                  <td className="text-center px-4 py-2.5">
                    {isRunning ? (
                      <button
                        onClick={(e) => onCancel(e, h.ticker)}
                        className="bg-red-600/10 text-red-400 border border-red-500/30 hover:bg-red-600/20 px-3 py-1 rounded text-xs font-medium transition-colors"
                      >
                        Cancel
                      </button>
                    ) : (
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onAnalyze(h.ticker);
                        }}
                        disabled={analyzing[h.ticker]}
                        className="bg-cyan-600/20 text-cyan-400 border border-cyan-500/30 hover:bg-cyan-600/30 px-3 py-1 rounded text-xs font-medium disabled:opacity-50"
                      >
                        {analyzing[h.ticker] ? "Starting..." : "Analyze"}
                      </button>
                    )}
                  </td>
                  <td className="px-2 py-2.5 whitespace-nowrap">
                    <button
                      onClick={(e) => onEdit(e, h)}
                      className="text-slate-600 hover:text-cyan-400 opacity-0 group-hover:opacity-100 p-1"
                      title={`Edit ${h.ticker}`}
                    >
                      <svg
                        xmlns="http://www.w3.org/2000/svg"
                        className="h-4 w-4"
                        viewBox="0 0 20 20"
                        fill="currentColor"
                      >
                        <path d="M13.586 3.586a2 2 0 112.828 2.828l-.793.793-2.828-2.828.793-.793zM11.379 5.793L3 14.172V17h2.828l8.38-8.379-2.83-2.828z" />
                      </svg>
                    </button>
                    <button
                      onClick={(e) => onDelete(e, h.id, h.ticker)}
                      className="text-slate-600 hover:text-red-400 opacity-0 group-hover:opacity-100 p-1"
                      title={`Remove ${h.ticker}`}
                    >
                      <svg
                        xmlns="http://www.w3.org/2000/svg"
                        className="h-4 w-4"
                        viewBox="0 0 20 20"
                        fill="currentColor"
                      >
                        <path
                          fillRule="evenodd"
                          d="M9 2a1 1 0 00-.894.553L7.382 4H4a1 1 0 000 2v10a2 2 0 002 2h8a2 2 0 002-2V6a1 1 0 100-2h-3.382l-.724-1.447A1 1 0 0011 2H9zM7 8a1 1 0 012 0v6a1 1 0 11-2 0V8zm5-1a1 1 0 00-1 1v6a1 1 0 102 0V8a1 1 0 00-1-1z"
                          clipRule="evenodd"
                        />
                      </svg>
                    </button>
                  </td>
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}
