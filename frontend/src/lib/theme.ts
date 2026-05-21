// Single source of truth for recommendation pill colors.
export const RECOMMENDATION_COLORS: Record<
  string,
  { bg: string; text: string; border: string }
> = {
  strong_buy: {
    bg: "bg-emerald-500/20",
    text: "text-emerald-400",
    border: "border-emerald-500/40",
  },
  buy: {
    bg: "bg-green-500/20",
    text: "text-green-400",
    border: "border-green-500/40",
  },
  hold: {
    bg: "bg-yellow-500/20",
    text: "text-yellow-400",
    border: "border-yellow-500/40",
  },
  sell: {
    bg: "bg-orange-500/20",
    text: "text-orange-400",
    border: "border-orange-500/40",
  },
  strong_sell: {
    bg: "bg-red-500/20",
    text: "text-red-400",
    border: "border-red-500/40",
  },
};

export const SECTOR_COLORS = [
  "#06b6d4",
  "#8b5cf6",
  "#f59e0b",
  "#10b981",
  "#ef4444",
  "#ec4899",
  "#3b82f6",
  "#f97316",
  "#14b8a6",
  "#a855f7",
  "#84cc16",
  "#e11d48",
];

export const SEVERITY_STYLES = {
  critical: {
    bg: "bg-red-500/10",
    border: "border-red-500/40",
    text: "text-red-300",
    dot: "bg-red-500",
  },
  warn: {
    bg: "bg-amber-500/10",
    border: "border-amber-500/30",
    text: "text-amber-200",
    dot: "bg-amber-500",
  },
  info: {
    bg: "bg-slate-700/30",
    border: "border-slate-600/40",
    text: "text-slate-300",
    dot: "bg-slate-500",
  },
};
