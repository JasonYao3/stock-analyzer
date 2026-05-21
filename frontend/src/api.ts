import type {
  MarketOverview,
  PortfolioHolding,
  PortfolioCreate,
  PortfolioUpdate,
  AnalysisRun,
  AnalysisTrigger,
  AppSettings,
  PortfolioRisk,
  ObservabilityPhases,
  ObservabilityCall,
} from "./types";

const BASE = "/api";

async function fetchJSON<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`${res.status}: ${body}`);
  }
  return res.json();
}

// ── Market ──
export const getMarketOverview = () =>
  fetchJSON<MarketOverview>(`${BASE}/market/overview`);

export const getMacroIndicators = () =>
  fetchJSON<{
    indicators: {
      name: string;
      display_name: string;
      value: number;
      date?: string;
    }[];
    updated_at: string;
  }>(`${BASE}/market/macro`);

export const getChartData = (ticker: string, period = "1y", interval = "1d") =>
  fetchJSON<{
    ticker: string;
    period: string;
    interval: string;
    candles: Array<{
      time: string;
      open: number;
      high: number;
      low: number;
      close: number;
      volume: number;
      rsi?: number | null;
      macd?: number | null;
      macd_signal?: number | null;
      macd_hist?: number | null;
    }>;
    info: Record<string, any>;
  }>(`${BASE}/market/chart/${ticker}?period=${period}&interval=${interval}`);

// ── Portfolio ──
export const getPortfolio = () =>
  fetchJSON<PortfolioHolding[]>(`${BASE}/portfolio`);

export const addHolding = (data: PortfolioCreate) =>
  fetchJSON<PortfolioHolding>(`${BASE}/portfolio`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });

export const deleteHolding = (id: number) =>
  fetchJSON<{ message: string }>(`${BASE}/portfolio/${id}`, {
    method: "DELETE",
  });

export const updateHolding = (id: number, data: PortfolioUpdate) =>
  fetchJSON<PortfolioHolding>(`${BASE}/portfolio/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });

export const importCSV = async (file: File) => {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE}/portfolio/import-csv`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`${res.status}: ${body}`);
  }
  return res.json() as Promise<{ message: string; tickers: string[] }>;
};

export const getPortfolioRisk = (
  lookbackDays = 90,
  correlationThreshold = 0.85,
) =>
  fetchJSON<PortfolioRisk>(
    `${BASE}/portfolio/risk?lookback_days=${lookbackDays}&correlation_threshold=${correlationThreshold}`,
  );

// ── Observability ──
export const getObservabilityPhases = (windowHours = 24) =>
  fetchJSON<ObservabilityPhases>(
    `${BASE}/observability/phases?window_hours=${windowHours}`,
  );

export const getObservabilityRecent = (limit = 100) =>
  fetchJSON<{ calls: ObservabilityCall[] }>(
    `${BASE}/observability/recent?limit=${limit}`,
  );

// ── Analysis ──
export const triggerAnalysis = (ticker: string, model?: string) => {
  const params = model ? `?model=${encodeURIComponent(model)}` : "";
  return fetchJSON<AnalysisTrigger>(`${BASE}/analysis/run/${ticker}${params}`, {
    method: "POST",
  });
};

export const triggerAllAnalysis = () =>
  fetchJSON<AnalysisTrigger[]>(`${BASE}/analysis/run-all`, { method: "POST" });

export const cancelAnalysis = (runId: number) =>
  fetchJSON<{ run_id: number; status: string; message: string }>(
    `${BASE}/analysis/cancel/${runId}`,
    { method: "POST" },
  );

export const getLatestAnalysis = (ticker: string) =>
  fetchJSON<AnalysisRun>(`${BASE}/analysis/${ticker}/latest`);

export const getAnalysisHistory = (ticker: string, limit = 20) =>
  fetchJSON<AnalysisRun[]>(`${BASE}/analysis/${ticker}/history?limit=${limit}`);

export const getAnalysisComparison = (ticker: string) =>
  fetchJSON<{
    ticker: string;
    comparisons: Array<{
      model: string;
      run_id: number;
      completed_at: string | null;
      overall_score: number | null;
      recommendation: string | null;
      buy_probability: number | null;
      confidence: number | null;
      target_price: number | null;
      stop_loss: number | null;
      final_report: any;
    }>;
  }>(`${BASE}/analysis/${ticker}/compare`);

export const getAnalysisStatus = (runId: number) =>
  fetchJSON<{
    run_id: number;
    ticker: string;
    status: string;
    current_phase: number;
    recommendation: string;
    error_message: string;
  }>(`${BASE}/analysis/status/${runId}`);

// ── Settings ──
export const getSettings = () => fetchJSON<AppSettings>(`${BASE}/settings`);

export const updateSettings = (data: Partial<AppSettings>) =>
  fetchJSON<{ message: string; updated: Record<string, unknown> }>(
    `${BASE}/settings`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );

export const testLLM = (provider?: string, model?: string) =>
  fetchJSON<{
    ok: boolean;
    model: string;
    provider: string;
    elapsed_ms?: number;
    reply?: string;
    error?: string;
  }>(`${BASE}/settings/test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(provider && model ? { provider, model } : {}),
  });
