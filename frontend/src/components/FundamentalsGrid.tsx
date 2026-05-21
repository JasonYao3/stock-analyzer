import type { FundamentalsAnalysis } from '../types'

function fmt(n: number | null | undefined, d = 2) {
  if (n == null) return '—'
  return n.toFixed(d)
}

function fmtPct(n: number | null | undefined) {
  if (n == null) return '—'
  return `${(n * 100).toFixed(2)}%`
}

function fmtMktCap(n: number | null | undefined) {
  if (n == null) return '—'
  if (n >= 1e12) return `$${(n / 1e12).toFixed(2)}T`
  if (n >= 1e9) return `$${(n / 1e9).toFixed(2)}B`
  if (n >= 1e6) return `$${(n / 1e6).toFixed(2)}M`
  return `$${n.toLocaleString()}`
}

interface MetricProps {
  label: string
  value: string
}

function Metric({ label, value }: MetricProps) {
  return (
    <div className="bg-slate-800/50 rounded-lg px-4 py-3">
      <div className="text-xs text-slate-500 mb-0.5">{label}</div>
      <div className="text-sm font-medium text-slate-200">{value}</div>
    </div>
  )
}

export default function FundamentalsGrid({ data, asOfDate }: { data: FundamentalsAnalysis; asOfDate?: string | null }) {
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-6">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold text-slate-300 uppercase tracking-wide">
          Fundamentals
        </h3>
        {asOfDate && (
          <span className="text-xs text-slate-500">
            As of {asOfDate}
          </span>
        )}
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
        <Metric label="P/E Ratio" value={fmt(data.pe_ratio)} />
        <Metric label="Forward P/E" value={fmt(data.forward_pe)} />
        <Metric label="P/B Ratio" value={fmt(data.pb_ratio)} />
        <Metric label="P/S Ratio" value={fmt(data.ps_ratio)} />
        <Metric label="PEG Ratio" value={fmt(data.peg_ratio)} />
        <Metric label="ROE" value={fmtPct(data.roe)} />
        <Metric label="Profit Margin" value={fmtPct(data.profit_margin)} />
        <Metric label="Operating Margin" value={fmtPct(data.operating_margin)} />
        <Metric label="D/E Ratio" value={fmt(data.debt_to_equity)} />
        <Metric label="Current Ratio" value={fmt(data.current_ratio)} />
        <Metric label="Beta" value={fmt(data.beta)} />
        <Metric label="Market Cap" value={fmtMktCap(data.market_cap)} />
        <Metric label="EPS" value={`$${fmt(data.eps)}`} />
        <Metric label="Dividend Yield" value={fmtPct(data.dividend_yield)} />
        <Metric label="Revenue Growth" value={fmtPct(data.revenue_growth)} />
        <Metric label="Earnings Growth" value={fmtPct(data.earnings_growth)} />
      </div>
      {data.valuation_assessment && (
        <div className="mt-4 text-sm text-slate-400">
          <span className="text-slate-500">Valuation: </span>
          <span className="capitalize font-medium text-slate-300">
            {data.valuation_assessment.replace('_', ' ')}
          </span>
        </div>
      )}
      <div className="mt-2 text-xs text-slate-600">
        Data: Yahoo Finance / Alpha Vantage / FRED
      </div>
    </div>
  )
}
