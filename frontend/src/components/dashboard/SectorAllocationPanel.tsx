import type { PortfolioHolding } from "../../types";
import { SectorDonut } from "../SectorDonut";
import { SECTOR_COLORS } from "../../lib/theme";

interface Props {
  holdings: PortfolioHolding[];
}

export function SectorAllocationPanel({ holdings }: Props) {
  const sectorData = (() => {
    const map = new Map<string, number>();
    let total = 0;
    for (const h of holdings) {
      if (h.market_value && h.market_value > 0) {
        const sector = h.sector || "Unknown";
        map.set(sector, (map.get(sector) ?? 0) + h.market_value);
        total += h.market_value;
      }
    }
    return [...map.entries()]
      .map(([sector, value]) => ({
        sector,
        value,
        pct: total > 0 ? (value / total) * 100 : 0,
      }))
      .sort((a, b) => b.value - a.value);
  })();

  if (sectorData.length === 0) return null;

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
      <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-3">
        Sector Allocation
      </h3>
      <div className="flex items-center gap-4">
        <SectorDonut data={sectorData} />
        <div className="flex-1 grid grid-cols-2 gap-x-4 gap-y-1">
          {sectorData.map((s, i) => (
            <div key={s.sector} className="flex items-center gap-2 text-xs">
              <span
                className="inline-block w-2 h-2 rounded-full shrink-0"
                style={{
                  backgroundColor: SECTOR_COLORS[i % SECTOR_COLORS.length],
                }}
              />
              <span className="text-slate-300 truncate flex-1">{s.sector}</span>
              <span className="text-slate-400 tabular-nums">
                {s.pct.toFixed(1)}%
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
