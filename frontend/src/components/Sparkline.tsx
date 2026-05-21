// Unified parameterized sparkline. Replaces the two duplicated
// Sparkline / MiniSparkline components.

interface SparklineProps {
  data: number[];
  positive: boolean;
  width?: number;
  height?: number;
  strokeWidth?: number;
}

export function Sparkline({
  data,
  positive,
  width = 80,
  height = 32,
  strokeWidth = 1.5,
}: SparklineProps) {
  if (data.length < 2) return null;
  const min = Math.min(...data);
  const max = Math.max(...data);
  const range = max - min || 1;
  const pad = 2;
  const points = data
    .map((v, i) => {
      const x = pad + (i / (data.length - 1)) * (width - 2 * pad);
      const y = height - pad - ((v - min) / range) * (height - 2 * pad);
      return `${x},${y}`;
    })
    .join(" ");
  return (
    <svg
      width={width}
      height={height}
      className={`shrink-0 ${positive ? "text-emerald-400" : "text-red-400"}`}
    >
      <polyline
        points={points}
        fill="none"
        stroke="currentColor"
        strokeWidth={strokeWidth}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
