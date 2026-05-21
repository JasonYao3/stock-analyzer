import { Link } from "react-router-dom";

interface MacroIndicator {
  name: string;
  display_name: string;
  value: number;
  date?: string;
}

export function MacroIndicatorsBar({
  indicators,
}: {
  indicators: MacroIndicator[];
}) {
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
      <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-3">
        Macro Indicators
      </h3>
      {indicators.length === 0 ? (
        <div className="text-xs text-slate-500">
          No macro data — FRED key missing or invalid. Update{" "}
          <code className="text-slate-400 bg-slate-800 px-1.5 py-0.5 rounded">
            FRED_API_KEY
          </code>{" "}
          in{" "}
          <Link
            to="/settings"
            className="text-cyan-400 hover:text-cyan-300 underline"
          >
            Settings
          </Link>
          .
        </div>
      ) : (
        <div className="grid grid-cols-3 sm:grid-cols-4 lg:grid-cols-6 gap-2">
          {indicators.map((m) => {
            const name = m.name.toLowerCase();
            const isRate = /^(treasury|fed_funds|unemployment|gdp_growth)/.test(
              name,
            );
            const isIndex = /^(cpi|core_cpi|ppi)/.test(name);
            const isDollarB = /^gdp$/.test(name);
            let display: string;
            if (isRate) display = `${m.value.toFixed(2)}%`;
            else if (isDollarB)
              display =
                m.value >= 1000
                  ? `$${(m.value / 1000).toFixed(2)}T`
                  : `$${m.value.toFixed(1)}B`;
            else if (isIndex) display = m.value.toFixed(1);
            else display = m.value.toFixed(2);
            return (
              <div
                key={m.name}
                className="bg-slate-800/50 border border-slate-700/50 rounded-lg px-3 py-2 text-center"
                title={isIndex ? "Index value (1982–84=100)" : undefined}
              >
                <div className="text-[10px] text-slate-500 uppercase truncate">
                  {m.display_name}
                </div>
                <div className="text-sm font-bold mt-0.5 text-slate-200 tabular-nums">
                  {display}
                </div>
                {m.date && (
                  <div className="text-[9px] text-slate-600 mt-0.5 tabular-nums">
                    {new Date(m.date).toLocaleDateString("en-US", {
                      month: "short",
                      year: "2-digit",
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
