import { useEffect, useRef, useState } from "react";

interface Props {
  onSubmit: (ticker: string) => Promise<void>;
}

export function QuickAnalyze({ onSubmit }: Props) {
  const [ticker, setTicker] = useState("");
  const [running, setRunning] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        inputRef.current?.focus();
        inputRef.current?.select();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const handle = async (e: React.FormEvent) => {
    e.preventDefault();
    const t = ticker.trim().toUpperCase();
    if (!t) return;
    setRunning(true);
    try {
      await onSubmit(t);
      setTicker("");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 flex items-center justify-between gap-4">
      <div className="min-w-0">
        <div className="text-sm font-semibold text-slate-200">
          Quick Analyze
        </div>
        <div className="text-xs text-slate-500">
          Run full analysis on any ticker without adding it to your portfolio
        </div>
      </div>
      <form onSubmit={handle} className="flex items-center gap-2 shrink-0">
        <input
          ref={inputRef}
          type="text"
          placeholder="e.g. NVDA, AAPL, SHOP.TO  (⌘K)"
          value={ticker}
          onChange={(e) => setTicker(e.target.value)}
          className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500 w-64"
        />
        <button
          type="submit"
          disabled={running || !ticker.trim()}
          className="bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
        >
          {running ? "Starting..." : "Analyze"}
        </button>
      </form>
    </div>
  );
}
