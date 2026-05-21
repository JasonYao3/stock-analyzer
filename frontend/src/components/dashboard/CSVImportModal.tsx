interface Props {
  onClose: () => void;
  onChooseFile: () => void;
}

export function CSVImportModal({ onClose, onChooseFile }: Props) {
  return (
    <div
      className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-slate-900 border border-slate-800 rounded-xl p-6 max-w-lg w-full"
      >
        <div className="flex items-start justify-between mb-4">
          <h3 className="text-lg font-semibold text-slate-100">
            Import portfolio from CSV
          </h3>
          <button
            onClick={onClose}
            className="text-slate-500 hover:text-slate-300 text-xl leading-none"
          >
            ×
          </button>
        </div>
        <p className="text-sm text-slate-400 mb-4 leading-relaxed">
          Upload a CSV file containing your holdings. The first row must be a
          header row with the column names below.
        </p>
        <div className="bg-slate-800/50 border border-slate-700 rounded-lg p-3 mb-4">
          <div className="text-xs font-semibold text-slate-300 uppercase tracking-wide mb-2">
            Required columns
          </div>
          <ul className="text-xs text-slate-300 space-y-1 mb-3">
            <li>
              <code className="text-cyan-400">ticker</code> — symbol (e.g.{" "}
              <code>AAPL</code>, <code>SHOP.TO</code>)
            </li>
            <li>
              <code className="text-cyan-400">quantity</code> — shares held
            </li>
            <li>
              <code className="text-cyan-400">avg_cost</code> — average cost per
              share
            </li>
          </ul>
          <div className="text-xs font-semibold text-slate-300 uppercase tracking-wide mb-2">
            Optional columns
          </div>
          <ul className="text-xs text-slate-400 space-y-1">
            <li>
              <code className="text-slate-300">name</code> — company name
            </li>
            <li>
              <code className="text-slate-300">asset_type</code> — stock, etf,
              crypto
            </li>
            <li>
              <code className="text-slate-300">currency</code> — USD, CAD, etc.
            </li>
          </ul>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={onChooseFile}
            className="bg-cyan-600 hover:bg-cyan-500 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
          >
            Choose CSV file
          </button>
          <a
            href={
              "data:text/csv;charset=utf-8," +
              encodeURIComponent(
                "ticker,quantity,avg_cost,name,asset_type,currency\nAAPL,10,150.25,Apple Inc.,stock,USD\nSHOP.TO,25,80.50,Shopify Inc.,stock,CAD\n",
              )
            }
            download="portfolio-sample.csv"
            className="text-sm text-cyan-400 hover:text-cyan-300 underline"
          >
            Download sample CSV
          </a>
        </div>
      </div>
    </div>
  );
}
