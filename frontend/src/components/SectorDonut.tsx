import { SECTOR_COLORS } from "../lib/theme";

interface SectorDonutProps {
  data: { sector: string; pct: number }[];
  size?: number;
}

export function SectorDonut({ data, size = 96 }: SectorDonutProps) {
  const cx = size / 2;
  const cy = size / 2;
  const r = size * 0.375;
  const stroke = size * 0.146;

  let cumPct = 0;
  const segments = data.map((d, i) => {
    const startAngle = (cumPct / 100) * 2 * Math.PI - Math.PI / 2;
    cumPct += d.pct;
    const endAngle = (cumPct / 100) * 2 * Math.PI - Math.PI / 2;
    const largeArc = d.pct > 50 ? 1 : 0;
    const x1 = cx + r * Math.cos(startAngle);
    const y1 = cy + r * Math.sin(startAngle);
    const x2 = cx + r * Math.cos(endAngle);
    const y2 = cy + r * Math.sin(endAngle);
    return (
      <path
        key={d.sector}
        d={`M ${x1} ${y1} A ${r} ${r} 0 ${largeArc} 1 ${x2} ${y2}`}
        fill="none"
        stroke={SECTOR_COLORS[i % SECTOR_COLORS.length]}
        strokeWidth={stroke}
        strokeLinecap="butt"
      />
    );
  });

  return (
    <svg width={size} height={size} className="shrink-0">
      {segments}
    </svg>
  );
}
