import { useEffect, useState, useCallback, useRef } from "react";
import { useNavigate } from "react-router-dom";
import {
  getMarketOverview,
  getPortfolio,
  getMacroIndicators,
  triggerAnalysis,
  triggerAllAnalysis,
  cancelAnalysis,
  deleteHolding,
  updateHolding,
  importCSV,
  addHolding,
  getChartData,
} from "../api";
import { useAnalysisTracker } from "../context/AnalysisContext";
import { useToast } from "../context/ToastContext";
import type { MarketIndex, PortfolioHolding } from "../types";
import { formatNum } from "../lib/format";
import { MarketOverviewPanel } from "../components/dashboard/MarketOverviewPanel";
import { MacroIndicatorsBar } from "../components/dashboard/MacroIndicatorsBar";
import { QuickAnalyze } from "../components/dashboard/QuickAnalyze";
import { SectorAllocationPanel } from "../components/dashboard/SectorAllocationPanel";
import {
  PortfolioTable,
  type SortDir,
} from "../components/dashboard/PortfolioTable";
import {
  HoldingEditModal,
  type EditForm,
} from "../components/dashboard/HoldingEditModal";
import { CSVImportModal } from "../components/dashboard/CSVImportModal";
import { AddHoldingForm } from "../components/dashboard/AddHoldingForm";

export default function Home() {
  const navigate = useNavigate();
  const { startTracking, stopTracking, running, getRunning } =
    useAnalysisTracker();
  const { toast } = useToast();

  const [indices, setIndices] = useState<MarketIndex[]>([]);
  const [holdings, setHoldings] = useState<PortfolioHolding[]>([]);
  const [loading, setLoading] = useState(true);
  const [analyzing, setAnalyzing] = useState<Record<string, boolean>>({});
  const [search, setSearch] = useState("");
  const [pSortKey, setPSortKey] = useState<string>("ticker");
  const [pSortDir, setPSortDir] = useState<SortDir>("asc");
  const [editHolding, setEditHolding] = useState<PortfolioHolding | null>(null);
  const csvInputRef = useRef<HTMLInputElement>(null);
  const [marketRefreshedAt, setMarketRefreshedAt] = useState<Date | null>(null);
  const [marketRefreshing, setMarketRefreshing] = useState(false);
  const [showAddForm, setShowAddForm] = useState(false);
  const [showCsvModal, setShowCsvModal] = useState(false);
  const [miniCharts, setMiniCharts] = useState<Record<string, number[]>>({});
  const [macroIndicators, setMacroIndicators] = useState<
    { name: string; display_name: string; value: number; date?: string }[]
  >([]);

  const loadPortfolio = useCallback(async () => {
    try {
      setHoldings(await getPortfolio());
    } catch {
      /* silent */
    }
  }, []);

  const loadMarket = useCallback(async () => {
    setMarketRefreshing(true);
    try {
      const [overview, macro] = await Promise.all([
        getMarketOverview(),
        getMacroIndicators().catch(() => ({ indicators: [] })),
      ]);
      setIndices(overview.indices);
      setMacroIndicators(macro.indicators);
      setMarketRefreshedAt(new Date());
    } catch {
      /* silent */
    } finally {
      setMarketRefreshing(false);
    }
  }, []);

  useEffect(() => {
    Promise.all([loadMarket(), loadPortfolio()]).finally(() =>
      setLoading(false),
    );
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Auto-refresh market overview every 2 minutes
  useEffect(() => {
    const id = setInterval(loadMarket, 2 * 60 * 1000);
    return () => clearInterval(id);
  }, [loadMarket]);

  // Fetch mini chart data for portfolio holdings (1-month closes).
  useEffect(() => {
    if (holdings.length === 0) return;
    const missing = holdings.filter((h) => !miniCharts[h.ticker]);
    if (missing.length === 0) return;
    let cancelled = false;
    (async () => {
      const results: Record<string, number[]> = {};
      await Promise.allSettled(
        missing.map(async (h) => {
          try {
            const data = await getChartData(h.ticker, "1mo", "1d");
            if (!cancelled) {
              results[h.ticker] = data.candles.map((c) => c.close);
            }
          } catch {
            /* skip */
          }
        }),
      );
      if (!cancelled) setMiniCharts((prev) => ({ ...prev, ...results }));
    })();
    return () => {
      cancelled = true;
    };
  }, [holdings]); // eslint-disable-line react-hooks/exhaustive-deps

  const handlePSort = (key: string) => {
    if (pSortKey === key) setPSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setPSortKey(key);
      setPSortDir(key === "ticker" ? "asc" : "desc");
    }
  };

  const handleAnalyze = async (ticker: string) => {
    setAnalyzing((p) => ({ ...p, [ticker]: true }));
    try {
      const res = await triggerAnalysis(ticker);
      startTracking(ticker, res.run_id);
      toast(`Analysis started for ${ticker}`, "info");
      setTimeout(() => navigate(`/stock/${ticker}`), 300);
    } catch (e) {
      console.error(e);
      toast(`Failed to start analysis for ${ticker}`, "error");
      setAnalyzing((p) => ({ ...p, [ticker]: false }));
    }
  };

  const handleAnalyzeAll = async () => {
    const expected = holdings.length;
    if (!expected) {
      toast("No holdings to analyze", "info");
      return;
    }
    toast(`Queuing analysis for ${expected} stocks...`, "info");
    try {
      const results = await triggerAllAnalysis();
      results.forEach((r) => startTracking(r.ticker, r.run_id));
      const started = results.length;
      const skipped = expected - started;
      if (skipped > 0) {
        toast(
          `Started ${started} of ${expected} — ${skipped} skipped (already running or queued)`,
          "info",
        );
      } else {
        toast(`Analysis started for all ${started} stocks`, "success");
      }
    } catch {
      toast("Failed to start analysis for all stocks", "error");
    }
  };

  const handleCancelAnalysis = async (e: React.MouseEvent, ticker: string) => {
    e.stopPropagation();
    const tracked = getRunning(ticker);
    if (!tracked) return;
    try {
      await cancelAnalysis(tracked.runId);
      stopTracking(ticker);
      toast(`Cancelled analysis for ${ticker}`, "info");
    } catch {
      toast(`Failed to cancel ${ticker}`, "error");
    }
  };

  const handleDelete = async (
    e: React.MouseEvent,
    id: number,
    ticker: string,
  ) => {
    e.stopPropagation();
    try {
      await deleteHolding(id);
      toast(`Removed ${ticker}`, "success");
      loadPortfolio();
    } catch {
      toast("Failed to delete", "error");
    }
  };

  const openEdit = (e: React.MouseEvent, h: PortfolioHolding) => {
    e.stopPropagation();
    setEditHolding(h);
  };

  const handleEditSave = async (form: EditForm, tickerChanged: boolean) => {
    if (!editHolding) return;
    try {
      if (tickerChanged) {
        await deleteHolding(editHolding.id);
        await addHolding({
          ticker: form.ticker,
          quantity: parseFloat(form.quantity),
          avg_cost: parseFloat(form.avg_cost),
          currency: form.currency || "USD",
          name: form.name || undefined,
          notes: form.notes || undefined,
        });
        toast(`Changed ${editHolding.ticker} → ${form.ticker}`, "success");
      } else {
        await updateHolding(editHolding.id, {
          quantity: parseFloat(form.quantity),
          avg_cost: parseFloat(form.avg_cost),
          currency: form.currency || undefined,
          name: form.name || undefined,
          notes: form.notes || undefined,
        });
        toast(`Updated ${editHolding.ticker}`, "success");
      }
      setEditHolding(null);
      loadPortfolio();
    } catch {
      toast("Failed to update", "error");
    }
  };

  const handleCSVImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const result = await importCSV(file);
      toast(result.message, "success");
      loadPortfolio();
    } catch {
      toast("CSV import failed", "error");
    }
    if (csvInputRef.current) csvInputRef.current.value = "";
  };

  const handleQuickAnalyze = async (ticker: string) => {
    try {
      const res = await triggerAnalysis(ticker);
      startTracking(ticker, res.run_id);
      toast(`Analysis started for ${ticker}`, "info");
      setTimeout(() => navigate(`/stock/${ticker}`), 200);
    } catch (err) {
      console.error(err);
      toast(`Failed to analyze ${ticker}`, "error");
    }
  };

  const handleAddHolding = async (data: {
    ticker: string;
    quantity: number;
    avg_cost: number;
    currency: string;
  }) => {
    try {
      await addHolding(data);
      toast(`Added ${data.ticker}`, "success");
      setShowAddForm(false);
      loadPortfolio();
    } catch {
      toast(`Failed to add ${data.ticker}`, "error");
    }
  };

  const totalPortfolioValue = holdings.reduce(
    (sum, h) =>
      sum + (h.market_value && h.market_value > 0 ? h.market_value : 0),
    0,
  );

  const sortedHoldings = [...holdings]
    .filter(
      (h) =>
        h.ticker.toLowerCase().includes(search.toLowerCase()) ||
        (h.name ?? "").toLowerCase().includes(search.toLowerCase()),
    )
    .sort((a, b) => {
      const av =
        (a as unknown as Record<string, unknown>)[pSortKey] ??
        (pSortDir === "asc" ? Infinity : -Infinity);
      const bv =
        (b as unknown as Record<string, unknown>)[pSortKey] ??
        (pSortDir === "asc" ? Infinity : -Infinity);
      if (typeof av === "string" && typeof bv === "string")
        return pSortDir === "asc" ? av.localeCompare(bv) : bv.localeCompare(av);
      const an = av as number;
      const bn = bv as number;
      return pSortDir === "asc" ? an - bn : bn - an;
    });

  return (
    <div className="p-6 space-y-5 max-w-7xl mx-auto">
      <MarketOverviewPanel
        indices={indices}
        loading={loading}
        refreshing={marketRefreshing}
        refreshedAt={marketRefreshedAt}
      />

      <MacroIndicatorsBar indicators={macroIndicators} />

      <QuickAnalyze onSubmit={handleQuickAnalyze} />

      {/* Portfolio header */}
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3">
          <h2 className="text-lg font-semibold text-slate-100">My Portfolio</h2>
          {totalPortfolioValue > 0 && (
            <span className="text-sm font-bold text-emerald-400">
              ${formatNum(totalPortfolioValue)}
            </span>
          )}
          <span className="text-xs text-slate-500">
            {holdings.length} holding{holdings.length !== 1 ? "s" : ""}
          </span>
          <input
            type="text"
            placeholder="Search..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-1.5 text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500 w-44"
          />
        </div>
        <div className="flex items-center gap-2">
          {holdings.length > 0 && (
            <button
              onClick={handleAnalyzeAll}
              className="bg-slate-800 hover:bg-slate-700 text-cyan-400 border border-cyan-500/30 px-4 py-1.5 rounded-lg text-sm font-medium transition-colors"
            >
              Analyze All
            </button>
          )}
          <button
            onClick={() => setShowAddForm((v) => !v)}
            className="bg-cyan-600 hover:bg-cyan-500 text-white px-3 py-1.5 rounded-lg text-sm font-medium transition-colors"
          >
            {showAddForm ? "− Cancel" : "+ Add Stock"}
          </button>
          <button
            onClick={() => setShowCsvModal(true)}
            className="bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors"
            title="Import portfolio from CSV"
          >
            CSV
          </button>
          <input
            ref={csvInputRef}
            type="file"
            accept=".csv"
            onChange={(e) => {
              setShowCsvModal(false);
              handleCSVImport(e);
            }}
            className="hidden"
          />
          <button
            onClick={() => {
              loadMarket();
              loadPortfolio();
            }}
            className="bg-slate-800 hover:bg-slate-700 text-slate-300 px-3 py-1.5 rounded-lg text-sm transition-colors"
            title="Refresh"
          >
            ↻
          </button>
        </div>
      </div>

      {showAddForm && <AddHoldingForm onAdd={handleAddHolding} />}

      <SectorAllocationPanel holdings={holdings} />

      {holdings.length === 0 ? (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-12 text-center text-slate-400 space-y-3">
          <div className="text-4xl">📈</div>
          <div className="text-lg font-medium text-slate-300">
            No stocks in portfolio
          </div>
          <div className="text-sm">
            Import a CSV or add stocks from the stock detail page
          </div>
        </div>
      ) : (
        <PortfolioTable
          holdings={sortedHoldings}
          miniCharts={miniCharts}
          running={running}
          analyzing={analyzing}
          sortKey={pSortKey}
          sortDir={pSortDir}
          onSort={handlePSort}
          onRowClick={(t) => navigate(`/stock/${t}`)}
          onAnalyze={handleAnalyze}
          onCancel={handleCancelAnalysis}
          onEdit={openEdit}
          onDelete={handleDelete}
        />
      )}

      {editHolding && (
        <HoldingEditModal
          holding={editHolding}
          onClose={() => setEditHolding(null)}
          onSave={handleEditSave}
        />
      )}

      {showCsvModal && (
        <CSVImportModal
          onClose={() => setShowCsvModal(false)}
          onChooseFile={() => csvInputRef.current?.click()}
        />
      )}

      <div className="text-xs text-slate-600 text-center">
        Data: Yahoo Finance (free)
      </div>
    </div>
  );
}
