import { useEffect, useRef, useState } from "react";
import {
  createChart,
  ColorType,
  CandlestickSeries,
  HistogramSeries,
  LineSeries,
} from "lightweight-charts";
import { getChartData } from "../api";

function fmtVal(n: number | null | undefined, d = 2) {
  return n != null ? n.toFixed(d) : "—";
}

function fmtPct(n: number | null | undefined) {
  if (n == null) return "—";
  return `${(n * 100).toFixed(2)}%`;
}

function fmtMktCap(n: number | null | undefined) {
  if (n == null) return "—";
  if (n >= 1e12) return `$${(n / 1e12).toFixed(2)}T`;
  if (n >= 1e9) return `$${(n / 1e9).toFixed(2)}B`;
  return `$${(n / 1e6).toFixed(0)}M`;
}

const PERIODS = [
  { label: "1D", value: "1d", interval: "5m" },
  { label: "1W", value: "5d", interval: "30m" },
  { label: "1M", value: "1mo", interval: "1d" },
  { label: "3M", value: "3mo", interval: "1d" },
  { label: "6M", value: "6mo", interval: "1d" },
  { label: "1Y", value: "1y", interval: "1d" },
  { label: "2Y", value: "2y", interval: "1wk" },
];

interface SmaLine {
  key: string;
  label: string;
  period: number;
  color: string;
}

const SMA_OPTIONS: SmaLine[] = [
  { key: "sma7", label: "7D", period: 7, color: "#f59e0b" },
  { key: "sma20", label: "20D", period: 20, color: "#3b82f6" },
  { key: "sma50", label: "50D", period: 50, color: "#a855f7" },
];

function computeSma(closes: { time: any; value: number }[], period: number) {
  const result: { time: any; value: number }[] = [];
  for (let i = period - 1; i < closes.length; i++) {
    let sum = 0;
    for (let j = i - period + 1; j <= i; j++) sum += closes[j].value;
    result.push({ time: closes[i].time, value: sum / period });
  }
  return result;
}

export default function StockChart({
  ticker,
  onInfoLoaded,
}: {
  ticker: string;
  onInfoLoaded?: (info: Record<string, any>) => void;
}) {
  const chartRef = useRef<HTMLDivElement>(null);
  const [period, setPeriod] = useState(PERIODS[5]);
  const [info, setInfo] = useState<Record<string, any>>({});
  const [loading, setLoading] = useState(true);
  const [activeSma, setActiveSma] = useState<Set<string>>(new Set(["sma20"]));
  const candlesRef = useRef<
    {
      time: any;
      open: number;
      high: number;
      low: number;
      close: number;
      volume: number;
    }[]
  >([]);
  const chartInstanceRef = useRef<ReturnType<typeof createChart> | null>(null);
  const smaSeriesRef = useRef<Map<string, any>>(new Map());

  const toggleSma = (key: string) => {
    setActiveSma((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  // Update SMA lines when toggled (without recreating chart)
  useEffect(() => {
    const chart = chartInstanceRef.current;
    const candles = candlesRef.current;
    if (!chart || candles.length === 0) return;

    const closes = candles.map((c) => ({ time: c.time, value: c.close }));

    // Remove all existing SMA series
    for (const [key, series] of smaSeriesRef.current) {
      try {
        chart.removeSeries(series);
      } catch {}
      smaSeriesRef.current.delete(key);
    }

    // Add active ones
    for (const sma of SMA_OPTIONS) {
      if (!activeSma.has(sma.key)) continue;
      if (candles.length < sma.period) continue;
      const smaData = computeSma(closes, sma.period);
      const series = chart.addSeries(LineSeries, {
        color: sma.color,
        lineWidth: 2,
        priceLineVisible: false,
        lastValueVisible: true,
        crosshairMarkerVisible: false,
      });
      series.setData(smaData);
      smaSeriesRef.current.set(sma.key, series);
    }
  }, [activeSma]);

  useEffect(() => {
    if (!chartRef.current) return;
    setLoading(true);

    let cancelled = false;
    let chart: ReturnType<typeof createChart> | null = null;

    // Clear any leftover children from previous chart
    const container = chartRef.current;
    container.innerHTML = "";
    smaSeriesRef.current.clear();
    chartInstanceRef.current = null;
    candlesRef.current = [];

    getChartData(ticker, period.value, period.interval)
      .then((data) => {
        if (cancelled || !chartRef.current) return;
        setInfo(data.info);
        onInfoLoaded?.(data.info);
        setLoading(false);

        if (data.candles.length === 0) return;

        candlesRef.current = data.candles;

        chart = createChart(container, {
          layout: {
            background: { type: ColorType.Solid, color: "#0f172a" },
            textColor: "#94a3b8",
          },
          grid: {
            vertLines: { color: "#1e293b" },
            horzLines: { color: "#1e293b" },
          },
          crosshair: { mode: 0 as any },
          rightPriceScale: { borderColor: "#334155" },
          timeScale: {
            borderColor: "#334155",
            timeVisible: ["5m", "30m", "1h"].includes(period.interval),
          },
          height: 240,
        });

        const candleSeries = chart.addSeries(CandlestickSeries, {
          upColor: "#22c55e",
          downColor: "#ef4444",
          borderDownColor: "#ef4444",
          borderUpColor: "#22c55e",
          wickDownColor: "#ef4444",
          wickUpColor: "#22c55e",
        });
        candleSeries.setData(
          data.candles.map((c) => ({
            time: c.time as any,
            open: c.open,
            high: c.high,
            low: c.low,
            close: c.close,
          })),
        );

        const volSeries = chart.addSeries(HistogramSeries, {
          priceScaleId: "vol",
          priceFormat: { type: "volume" },
          color: "rgba(59,130,246,0.3)",
        });
        volSeries.setData(
          data.candles.map((c) => ({
            time: c.time as any,
            value: c.volume,
            color:
              c.close >= c.open
                ? "rgba(59,130,246,0.25)"
                : "rgba(147,51,234,0.25)",
          })),
        );
        chart
          .priceScale("vol")
          .applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });

        chart.timeScale().fitContent();

        // Store chart ref and draw initial SMA lines
        chartInstanceRef.current = chart;
        const closes = data.candles.map((c) => ({
          time: c.time as any,
          value: c.close,
        }));
        for (const sma of SMA_OPTIONS) {
          if (!activeSma.has(sma.key)) continue;
          if (data.candles.length < sma.period) continue;
          const smaData = computeSma(closes, sma.period);
          const smaSeries = chart.addSeries(LineSeries, {
            color: sma.color,
            lineWidth: 2,
            priceLineVisible: false,
            lastValueVisible: false,
            crosshairMarkerVisible: false,
          });
          smaSeries.setData(smaData);
          smaSeriesRef.current.set(sma.key, smaSeries);
        }
      })
      .catch(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
      chart?.remove();
    };
  }, [ticker, period]);

  return (
    <div className="space-y-4">
      {/* Chart */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold text-slate-300 uppercase tracking-wide">
            Price Chart
          </h3>
          <div className="flex items-center gap-3">
            <div className="flex gap-1 items-center">
              <span className="text-xs text-slate-500 mr-1">SMA</span>
              {SMA_OPTIONS.map((sma) => (
                <button
                  key={sma.key}
                  onClick={() => toggleSma(sma.key)}
                  className={`px-2 py-0.5 text-xs rounded font-medium transition-colors border ${
                    activeSma.has(sma.key)
                      ? "border-current opacity-100"
                      : "border-slate-700 text-slate-500 opacity-50 hover:opacity-80"
                  }`}
                  style={
                    activeSma.has(sma.key)
                      ? { color: sma.color, borderColor: sma.color }
                      : undefined
                  }
                >
                  {sma.label}
                </button>
              ))}
            </div>
            <div className="w-px h-4 bg-slate-700" />
            <div className="flex gap-1">
              {PERIODS.map((p) => (
                <button
                  key={p.value}
                  onClick={() => setPeriod(p)}
                  className={`px-3 py-1 text-xs rounded font-medium transition-colors ${period.value === p.value ? "bg-cyan-600 text-white" : "bg-slate-800 text-slate-400 hover:text-slate-200"}`}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="relative">
          {loading && (
            <div className="absolute inset-0 h-[240px] flex items-center justify-center text-slate-500 bg-slate-900 z-10">
              Loading chart...
            </div>
          )}
          <div ref={chartRef} style={{ minHeight: 240 }} />
        </div>
      </div>

      {/* Fundamentals Grid */}
      {Object.keys(info).length > 0 && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-slate-300 uppercase tracking-wide">
              Fundamentals
            </h3>
            <span className="text-xs text-slate-500">Yahoo Finance</span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
            <MetricCard label="P/E" value={fmtVal(info.pe_ratio, 1)} />
            <MetricCard
              label="Forward P/E"
              value={fmtVal(info.forward_pe, 1)}
            />
            <MetricCard label="P/B" value={fmtVal(info.pb_ratio, 2)} />
            <MetricCard label="P/S" value={fmtVal(info.ps_ratio, 2)} />
            <MetricCard label="ROE" value={fmtPct(info.roe)} />
            <MetricCard
              label="Dividend Yield"
              value={fmtPct(info.dividend_yield)}
            />
            <MetricCard label="Beta" value={fmtVal(info.beta, 2)} />
            <MetricCard label="Market Cap" value={fmtMktCap(info.market_cap)} />
            <MetricCard
              label="52W High"
              value={
                info.fifty_two_week_high != null
                  ? `$${fmtVal(info.fifty_two_week_high)}`
                  : "—"
              }
            />
            <MetricCard
              label="52W Low"
              value={
                info.fifty_two_week_low != null
                  ? `$${fmtVal(info.fifty_two_week_low)}`
                  : "—"
              }
            />
            <MetricCard
              label="Profit Margin"
              value={fmtPct(info.profit_margin)}
            />
            <MetricCard
              label="D/E Ratio"
              value={fmtVal(info.debt_to_equity, 1)}
            />
            {info.treasury_2y != null && (
              <MetricCard
                label="2Y Yield"
                value={`${fmtVal(info.treasury_2y, 2)}%`}
              />
            )}
            {info.treasury_5y != null && (
              <MetricCard
                label="5Y Yield"
                value={`${fmtVal(info.treasury_5y, 2)}%`}
              />
            )}
            {info.treasury_10y != null && (
              <MetricCard
                label="10Y Yield"
                value={`${fmtVal(info.treasury_10y, 2)}%`}
              />
            )}
            {info.treasury_30y != null && (
              <MetricCard
                label="30Y Yield"
                value={`${fmtVal(info.treasury_30y, 2)}%`}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="bg-slate-800/50 rounded-lg px-4 py-3">
      <div className="text-xs text-slate-500 mb-0.5">{label}</div>
      <div className="text-sm font-medium text-slate-200">{value}</div>
    </div>
  );
}
