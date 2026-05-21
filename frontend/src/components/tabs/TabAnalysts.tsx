import { useState } from "react";
import type { FinalReport } from "../../types";

/** Highlight dollar amounts and percentages in text */
function highlightNumbers(text: string): React.ReactNode {
  // Match: $123.45, $1.2B, $500K, -12.3%, +5.7%, 99.5%
  const parts = text.split(/(\$[\d,.]+[BMKTbmkt]?|\b-?\d+\.?\d*%)/g);
  return parts.map((part, i) => {
    if (/^\$/.test(part)) {
      return (
        <span key={i} className="text-cyan-400 font-semibold">
          {part}
        </span>
      );
    }
    if (/%$/.test(part)) {
      const num = parseFloat(part);
      const color =
        num > 0
          ? "text-emerald-400"
          : num < 0
            ? "text-red-400"
            : "text-amber-400";
      return (
        <span key={i} className={`${color} font-semibold`}>
          {part}
        </span>
      );
    }
    return part;
  });
}

function SummaryCard({
  title,
  icon,
  summary,
  children,
}: {
  title: string;
  icon: string;
  summary: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="bg-slate-800/40 border border-slate-800 rounded-lg p-5">
      <h4 className="text-sm font-semibold text-slate-300 flex items-center gap-2 mb-3">
        <span>{icon}</span> {title}
      </h4>
      <p className="text-sm text-slate-400 leading-relaxed mb-3">
        {highlightNumbers(summary)}
      </p>
      {children}
    </div>
  );
}

function TagList({ items, color }: { items: string[]; color: string }) {
  if (!items.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5 mt-2">
      {items.map((item, i) => (
        <span key={i} className={`text-xs px-2 py-0.5 rounded ${color}`}>
          {item}
        </span>
      ))}
    </div>
  );
}

/** Render multi-paragraph text with key numbers highlighted */
function ProseBlock({ text }: { text: string }) {
  const paragraphs = text.split(/\n{2,}|\n(?=[A-Z0-9])/).filter(Boolean);
  return (
    <div className="space-y-3">
      {paragraphs.map((p, i) => (
        <p key={i} className="text-sm text-slate-300 leading-relaxed">
          {highlightNumbers(p.trim())}
        </p>
      ))}
    </div>
  );
}

function fmt$(n: number | null) {
  if (n == null) return "—";
  if (Math.abs(n) >= 1e9) return `$${(n / 1e9).toFixed(2)}B`;
  if (Math.abs(n) >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
  return `$${n.toLocaleString()}`;
}

export default function TabAnalysts({ report }: { report: FinalReport }) {
  const {
    market_analysis,
    news_analysis,
    social_analysis,
    fundamentals_analysis,
    presidential_sentiment,
  } = report;

  const subtabs: {
    key: string;
    label: string;
    icon: string;
    present: boolean;
  }[] = [
    { key: "market", label: "Market", icon: "📈", present: !!market_analysis },
    { key: "news", label: "News", icon: "📰", present: !!news_analysis },
    { key: "social", label: "Social", icon: "💬", present: !!social_analysis },
    {
      key: "fundamentals",
      label: "Fundamentals",
      icon: "📊",
      present: !!fundamentals_analysis,
    },
    {
      key: "presidential",
      label: "Presidential",
      icon: "🏛️",
      present: !!(presidential_sentiment && presidential_sentiment.summary),
    },
  ];
  const available = subtabs.filter((s) => s.present);
  const [active, setActive] = useState<string>(available[0]?.key ?? "market");

  if (available.length === 0) {
    return (
      <p className="text-slate-500 text-sm">
        No analyst data available yet. Run analysis to populate these reports.
      </p>
    );
  }

  return (
    <div className="space-y-4">
      {/* Sub-tab nav */}
      <div className="flex gap-1 border-b border-slate-800 overflow-x-auto">
        {available.map((s) => (
          <button
            key={s.key}
            onClick={() => setActive(s.key)}
            className={`px-3 py-2 text-xs font-medium border-b-2 transition-colors whitespace-nowrap ${
              active === s.key
                ? "border-cyan-500 text-cyan-400"
                : "border-transparent text-slate-400 hover:text-slate-200"
            }`}
          >
            <span className="mr-1.5">{s.icon}</span>
            {s.label}
          </button>
        ))}
      </div>

      {/* Market/Technical Analysis — Full Report */}
      {active === "market" && market_analysis && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-300 uppercase tracking-wide flex items-center gap-2">
              <span>📈</span> Market / Technical Analysis
            </h3>
            <div className="flex items-center gap-3 text-xs">
              <span
                className={`font-medium capitalize px-2 py-0.5 rounded ${
                  market_analysis.trend === "bullish"
                    ? "bg-emerald-500/20 text-emerald-400"
                    : market_analysis.trend === "bearish"
                      ? "bg-red-500/20 text-red-400"
                      : "bg-yellow-500/20 text-yellow-400"
                }`}
              >
                {market_analysis.trend} ({market_analysis.trend_strength})
              </span>
            </div>
          </div>

          {/* Key metrics bar */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2 text-xs">
            <div className="bg-slate-800/50 rounded px-3 py-2">
              <span className="text-slate-500">Price: </span>
              <span className="text-slate-200 font-medium">
                ${market_analysis.current_price.toFixed(2)}
              </span>
            </div>
            <div className="bg-slate-800/50 rounded px-3 py-2">
              <span className="text-slate-500">RSI: </span>
              <span className="text-slate-300">
                {market_analysis.rsi_14?.toFixed(1) ?? "—"}
              </span>
            </div>
            <div className="bg-slate-800/50 rounded px-3 py-2">
              <span className="text-slate-500">MACD: </span>
              <span
                className={
                  market_analysis.macd_histogram &&
                  market_analysis.macd_histogram > 0
                    ? "text-emerald-400"
                    : "text-red-400"
                }
              >
                {market_analysis.macd_histogram?.toFixed(2) ?? "—"}
              </span>
            </div>
            <div className="bg-slate-800/50 rounded px-3 py-2">
              <span className="text-slate-500">SMA 50: </span>
              <span className="text-slate-300">
                ${market_analysis.sma_50?.toFixed(2) ?? "—"}
              </span>
            </div>
            <div className="bg-slate-800/50 rounded px-3 py-2">
              <span className="text-slate-500">52W H: </span>
              <span className="text-slate-300">
                ${market_analysis.fifty_two_week_high.toFixed(2)}
              </span>
            </div>
            <div className="bg-slate-800/50 rounded px-3 py-2">
              <span className="text-slate-500">52W L: </span>
              <span className="text-slate-300">
                ${market_analysis.fifty_two_week_low.toFixed(2)}
              </span>
            </div>
          </div>

          {/* Full detailed analysis prose */}
          {market_analysis.detailed_analysis ? (
            <div className="bg-slate-800/30 border border-slate-800 rounded-lg p-5">
              <ProseBlock text={market_analysis.detailed_analysis} />
            </div>
          ) : (
            <div className="bg-slate-800/30 border border-slate-800 rounded-lg p-5">
              <p className="text-sm text-slate-400 leading-relaxed">
                {market_analysis.summary}
              </p>
            </div>
          )}

          {/* Technical signals */}
          {market_analysis.signals.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {market_analysis.signals.map((sig, i) => (
                <div
                  key={i}
                  className="text-xs flex items-center gap-1.5 bg-slate-800/50 rounded px-3 py-1.5"
                >
                  <span
                    className={`w-2 h-2 rounded-full ${
                      sig.signal === "bullish"
                        ? "bg-emerald-400"
                        : sig.signal === "bearish"
                          ? "bg-red-400"
                          : "bg-yellow-400"
                    }`}
                  />
                  <span className="text-slate-400">{sig.indicator}:</span>
                  <span className="text-slate-300">{sig.description}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Other analyst cards */}
      <div className="space-y-4">
        {/* News Analysis */}
        {active === "news" && news_analysis && (
          <SummaryCard
            title="News Analysis"
            icon="📰"
            summary={news_analysis.summary}
          >
            <div className="flex items-center gap-3 mb-2">
              <span className="text-xs text-slate-500">Sentiment:</span>
              <span
                className={`text-xs font-medium capitalize px-2 py-0.5 rounded ${
                  news_analysis.sentiment_label === "positive"
                    ? "bg-emerald-500/20 text-emerald-400"
                    : news_analysis.sentiment_label === "negative"
                      ? "bg-red-500/20 text-red-400"
                      : "bg-yellow-500/20 text-yellow-400"
                }`}
              >
                {news_analysis.sentiment_label} (
                {news_analysis.overall_sentiment.toFixed(2)})
              </span>
            </div>
            <TagList
              items={news_analysis.key_themes}
              color="bg-blue-500/15 text-blue-400"
            />
            {news_analysis.articles.length > 0 && (
              <div className="mt-3 space-y-1.5">
                <div className="text-xs text-slate-500 font-medium">
                  Recent Articles
                </div>
                {news_analysis.articles.slice(0, 4).map((a, i) => (
                  <a
                    key={i}
                    href={a.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs text-cyan-400 hover:text-cyan-300 block truncate"
                  >
                    {a.title}{" "}
                    <span className="text-slate-600">— {a.source}</span>
                  </a>
                ))}
              </div>
            )}
          </SummaryCard>
        )}

        {/* Social Analysis */}
        {active === "social" && social_analysis && (
          <SummaryCard
            title="Social Sentiment"
            icon="💬"
            summary={social_analysis.summary}
          >
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="bg-slate-900/50 rounded px-3 py-2">
                <span className="text-slate-500">Mentions: </span>
                <span className="text-slate-300">
                  {social_analysis.total_mentions}
                </span>
              </div>
              <div className="bg-slate-900/50 rounded px-3 py-2">
                <span className="text-slate-500">Sentiment: </span>
                <span
                  className={`capitalize font-medium ${
                    social_analysis.sentiment_label === "positive"
                      ? "text-emerald-400"
                      : social_analysis.sentiment_label === "negative"
                        ? "text-red-400"
                        : "text-yellow-400"
                  }`}
                >
                  {social_analysis.sentiment_label}
                </span>
              </div>
            </div>
            <TagList
              items={social_analysis.trending_topics}
              color="bg-purple-500/15 text-purple-400"
            />
          </SummaryCard>
        )}

        {/* Fundamentals & Financials */}
        {active === "fundamentals" && fundamentals_analysis && (
          <SummaryCard
            title="Fundamentals"
            icon="📊"
            summary={fundamentals_analysis.summary}
          >
            {/* Key Financials */}
            {fundamentals_analysis.revenue != null && (
              <div className="mt-2">
                <div className="text-xs text-slate-500 font-medium mb-2">
                  Key Financials{" "}
                  {fundamentals_analysis.quarter_date
                    ? `(${fundamentals_analysis.quarter_date})`
                    : ""}
                </div>
                <div className="grid grid-cols-3 gap-2 text-xs">
                  {[
                    {
                      label: "Revenue",
                      value: fmt$(fundamentals_analysis.revenue),
                    },
                    {
                      label: "Net Income",
                      value: fmt$(fundamentals_analysis.net_income),
                    },
                    {
                      label: "FCF",
                      value: fmt$(fundamentals_analysis.free_cash_flow),
                    },
                    {
                      label: "Cash",
                      value: fmt$(fundamentals_analysis.cash_and_equivalents),
                    },
                    {
                      label: "Debt",
                      value: fmt$(fundamentals_analysis.total_debt),
                    },
                    {
                      label: "EBITDA",
                      value: fmt$(fundamentals_analysis.ebitda),
                    },
                  ]
                    .filter((m) => m.value !== "—")
                    .map((m, i) => (
                      <div
                        key={i}
                        className="bg-slate-900/50 rounded px-2 py-1.5 text-center"
                      >
                        <div className="text-[10px] text-slate-500 uppercase">
                          {m.label}
                        </div>
                        <div className="text-sm font-semibold text-slate-200 mt-0.5">
                          {m.value}
                        </div>
                      </div>
                    ))}
                </div>
              </div>
            )}
            {fundamentals_analysis.valuation_assessment && (
              <div className="mt-2">
                <span
                  className={`text-xs font-medium capitalize px-2 py-0.5 rounded ${
                    fundamentals_analysis.valuation_assessment.includes("under")
                      ? "bg-emerald-500/20 text-emerald-400"
                      : fundamentals_analysis.valuation_assessment.includes(
                            "over",
                          )
                        ? "bg-red-500/20 text-red-400"
                        : "bg-yellow-500/20 text-yellow-400"
                  }`}
                >
                  {fundamentals_analysis.valuation_assessment.replace(
                    /_/g,
                    " ",
                  )}
                </span>
              </div>
            )}
          </SummaryCard>
        )}
      </div>

      {/* Presidential Sentiment — full width */}
      {active === "presidential" &&
        presidential_sentiment &&
        presidential_sentiment.summary && (
          <div className="bg-slate-800/40 border border-amber-800/40 rounded-lg p-5">
            <div className="flex items-center justify-between mb-3">
              <h4 className="text-sm font-semibold text-slate-300 flex items-center gap-2">
                <span>🏛️</span> Presidential Sentiment
              </h4>
              <div className="flex items-center gap-3">
                <span
                  className={`text-xs font-medium capitalize px-2 py-0.5 rounded ${
                    presidential_sentiment.sentiment_label.includes("bullish")
                      ? "bg-emerald-500/20 text-emerald-400"
                      : presidential_sentiment.sentiment_label.includes(
                            "bearish",
                          )
                        ? "bg-red-500/20 text-red-400"
                        : "bg-yellow-500/20 text-yellow-400"
                  }`}
                >
                  {presidential_sentiment.sentiment_label}
                </span>
                <span
                  className={`text-xs px-2 py-0.5 rounded ${
                    presidential_sentiment.market_impact === "very_high" ||
                    presidential_sentiment.market_impact === "high"
                      ? "bg-red-500/15 text-red-400"
                      : presidential_sentiment.market_impact === "moderate"
                        ? "bg-amber-500/15 text-amber-400"
                        : "bg-slate-700 text-slate-400"
                  }`}
                >
                  Impact: {presidential_sentiment.market_impact}
                </span>
              </div>
            </div>

            <p className="text-sm text-slate-400 leading-relaxed mb-3">
              {presidential_sentiment.summary}
            </p>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {/* Key Topics */}
              {presidential_sentiment.key_topics.length > 0 && (
                <div>
                  <div className="text-xs text-slate-500 font-medium mb-1.5">
                    Key Topics
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {presidential_sentiment.key_topics.map((t, i) => (
                      <span
                        key={i}
                        className="text-xs px-2 py-0.5 rounded bg-amber-500/15 text-amber-400"
                      >
                        {t}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* Tariff Mentions */}
              {presidential_sentiment.tariff_mentions.length > 0 && (
                <div>
                  <div className="text-xs text-slate-500 font-medium mb-1.5">
                    Tariff / Trade Actions
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {presidential_sentiment.tariff_mentions.map((t, i) => (
                      <span
                        key={i}
                        className="text-xs px-2 py-0.5 rounded bg-red-500/15 text-red-400"
                      >
                        {t}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* Sector Impacts */}
              {presidential_sentiment.sector_impacts.length > 0 && (
                <div>
                  <div className="text-xs text-slate-500 font-medium mb-1.5">
                    Sector Impacts
                  </div>
                  <div className="space-y-1">
                    {presidential_sentiment.sector_impacts.map((s, i) => (
                      <p key={i} className="text-xs text-slate-400">
                        {s}
                      </p>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Recent Presidential Headlines */}
            {presidential_sentiment.posts.length > 0 && (
              <div className="mt-3 border-t border-slate-800 pt-3">
                <div className="text-xs text-slate-500 font-medium mb-1.5">
                  Recent Headlines ({presidential_sentiment.total_posts})
                </div>
                <div className="space-y-1">
                  {presidential_sentiment.posts.slice(0, 5).map((p, i) => (
                    <a
                      key={i}
                      href={p.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-xs text-cyan-400 hover:text-cyan-300 block truncate"
                    >
                      {p.title}{" "}
                      <span className="text-slate-600">— {p.source}</span>
                    </a>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
    </div>
  );
}
