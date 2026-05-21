import { RECOMMENDATION_COLORS } from "../lib/theme";

export function RecBadge({ rec }: { rec: string | null | undefined }) {
  if (!rec) return null;
  const c = RECOMMENDATION_COLORS[rec] ?? {
    bg: "bg-slate-500/20",
    text: "text-slate-400",
    border: "border-slate-500/30",
  };
  return (
    <span
      className={`px-2 py-0.5 rounded text-xs font-semibold border uppercase ${c.bg} ${c.text} ${c.border}`}
    >
      {rec.replace("_", " ")}
    </span>
  );
}
