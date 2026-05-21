import { useState } from "react";

interface Props {
  onAdd: (data: {
    ticker: string;
    quantity: number;
    avg_cost: number;
    currency: string;
  }) => Promise<void>;
}

export function AddHoldingForm({ onAdd }: Props) {
  const [ticker, setTicker] = useState("");
  const [qty, setQty] = useState("");
  const [cost, setCost] = useState("");
  const [currency, setCurrency] = useState("USD");
  const [adding, setAdding] = useState(false);

  const handle = async (e: React.FormEvent) => {
    e.preventDefault();
    const t = ticker.trim().toUpperCase();
    if (!t || !qty || !cost) return;
    setAdding(true);
    try {
      await onAdd({
        ticker: t,
        quantity: parseFloat(qty),
        avg_cost: parseFloat(cost),
        currency,
      });
      setTicker("");
      setQty("");
      setCost("");
    } finally {
      setAdding(false);
    }
  };

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
      <form onSubmit={handle} className="flex flex-wrap items-end gap-3">
        <div>
          <label className="text-xs text-slate-400 block mb-1">Ticker</label>
          <input
            type="text"
            placeholder="AAPL"
            value={ticker}
            onChange={(e) => setTicker(e.target.value)}
            className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500 w-28"
            autoFocus
            required
          />
        </div>
        <div>
          <label className="text-xs text-slate-400 block mb-1">Quantity</label>
          <input
            type="number"
            step="any"
            min="0"
            value={qty}
            onChange={(e) => setQty(e.target.value)}
            className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none focus:border-cyan-500 w-24"
            required
          />
        </div>
        <div>
          <label className="text-xs text-slate-400 block mb-1">Avg Cost</label>
          <input
            type="number"
            step="any"
            min="0"
            value={cost}
            onChange={(e) => setCost(e.target.value)}
            className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none focus:border-cyan-500 w-28"
            required
          />
        </div>
        <div>
          <label className="text-xs text-slate-400 block mb-1">Currency</label>
          <select
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
            className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none focus:border-cyan-500"
          >
            <option value="USD">USD</option>
            <option value="CAD">CAD</option>
          </select>
        </div>
        <button
          type="submit"
          disabled={adding}
          className="bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
        >
          {adding ? "Adding..." : "Add to Portfolio"}
        </button>
      </form>
    </div>
  );
}
