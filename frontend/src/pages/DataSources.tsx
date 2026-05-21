import { useEffect, useState } from "react";
import { getSettings } from "../api";
import type { AppSettings } from "../types";

// Agent inventory — keep in sync with backend/app/agents/ and orchestrator.py
const AGENTS = [
  {
    name: "Market",
    phase: 1,
    purpose: "Technical analysis (RSI, MACD, MAs, S/R, volume)",
    sources: ["yfinance"],
    llmCalls: 1,
  },
  {
    name: "News",
    phase: 1,
    purpose: "Headline sentiment, catalysts, themes",
    sources: ["Google News RSS"],
    llmCalls: 1,
  },
  {
    name: "Social",
    phase: 1,
    purpose: "Retail sentiment from investing subreddits",
    sources: ["Reddit (PRAW)"],
    llmCalls: 1,
  },
  {
    name: "Fundamentals",
    phase: 1,
    purpose: "Financial statements, valuation ratios, earnings calendar",
    sources: ["yfinance", "Alpha Vantage"],
    llmCalls: 1,
  },
  {
    name: "Presidential",
    phase: 1,
    purpose:
      "Policy/executive sentiment — only runs for policy-sensitive sectors",
    sources: ["Whitehouse RSS", "yfinance sector"],
    llmCalls: 1,
    conditional: true,
  },
  {
    name: "Debate",
    phase: 2,
    purpose:
      "Single agent produces bull + bear theses with rebuttals & derived targets",
    sources: ["phase-1 outputs"],
    llmCalls: 1,
  },
  {
    name: "Research",
    phase: 3,
    purpose:
      "Long/short probabilities, confidence, data cross-references across signals",
    sources: ["phase-1 + debate"],
    llmCalls: 1,
  },
  {
    name: "RedTeam",
    phase: 3,
    purpose:
      "Adversarial kill-shot — the single strongest counter-argument to the emerging thesis",
    sources: ["research + debate"],
    llmCalls: 1,
  },
  {
    name: "TradePlan",
    phase: 4,
    purpose:
      "Horizon-aware accumulation/re-evaluation levels + aggressive/balanced/conservative strategy",
    sources: ["all upstream"],
    llmCalls: 1,
  },
  {
    name: "ThesisJudge",
    phase: 5,
    purpose:
      "Scores thesis on specificity, falsifiability, evidence, consistency (0–10) and flags the weakest link",
    sources: ["summary draft"],
    llmCalls: 1,
  },
  {
    name: "Summary",
    phase: 5,
    purpose:
      "Final scores, recommendation, investment thesis, action plan. Runs deterministic sanity validator after.",
    sources: ["all upstream"],
    llmCalls: 1,
  },
];

const DATA_SOURCES = [
  {
    name: "Yahoo Finance",
    desc: "Prices, OHLCV, technicals, company info, earnings dates",
    free: true,
    auth: "none",
    usedBy: ["Market", "Fundamentals", "Dashboard"],
  },
  {
    name: "Alpha Vantage",
    desc: "Fundamentals fallback — income, balance sheet, cash flow",
    free: true,
    auth: "API key",
    usedBy: ["Fundamentals"],
  },
  {
    name: "FRED",
    desc: "Macro indicators — CPI/PPI/unemployment (monthly), GDP (quarterly), fed funds + treasuries (daily). Cached server-side for 7 days.",
    free: true,
    auth: "API key",
    usedBy: ["Dashboard macro tiles", "Fundamentals", "Cross-asset regime"],
  },
  {
    name: "Google News RSS",
    desc: "Latest headlines for ticker sentiment",
    free: true,
    auth: "none",
    usedBy: ["News"],
  },
  {
    name: "Reddit (PRAW)",
    desc: "r/investing, r/stocks, r/wallstreetbets sentiment",
    free: true,
    auth: "Client ID + Secret",
    usedBy: ["Social"],
  },
  {
    name: "Whitehouse RSS",
    desc: "Executive orders and policy statements",
    free: true,
    auth: "none",
    usedBy: ["Presidential"],
  },
];

export default function Info() {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  useEffect(() => {
    getSettings()
      .then(setSettings)
      .catch(() => {});
  }, []);

  const minCalls = AGENTS.filter((a) => !a.conditional).reduce(
    (s, a) => s + a.llmCalls,
    0,
  );
  const maxCalls = AGENTS.reduce((s, a) => s + a.llmCalls, 0);

  const credStatus = (name: string): "on" | "off" | "na" => {
    if (!settings) return "na";
    if (name === "Reddit (PRAW)")
      return settings.reddit_configured ? "on" : "off";
    if (name === "Alpha Vantage")
      return settings.alpha_vantage_key_set ? "on" : "off";
    if (name === "FRED") return settings.fred_api_key_set ? "on" : "off";
    return "na";
  };

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-100">App Info</h1>
        <p className="text-sm text-slate-400 mt-1">
          What this app does, what data it uses, and what each analysis run
          costs in LLM calls.
        </p>
        <blockquote className="mt-4 border-l-2 border-cyan-500/60 pl-4 py-1 text-sm text-slate-300 italic leading-relaxed">
          "I don't need more opinions; I need better data. This system bridges
          the gap between 'maybe' and 'now' by providing the kind of technical
          precision you'll never find in a generic stock report."
        </blockquote>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Stat label="Active agents" value={AGENTS.length.toString()} />
        <Stat
          label="LLM calls / analysis"
          value={`${minCalls}–${maxCalls}`}
          hint={`${minCalls} base + 1 if presidential triggers`}
        />
        <Stat label="Pipeline phases" value="5" />
        <Stat
          label="Current model"
          value={settings?.llm_model?.split("/").pop() ?? "—"}
          hint={settings?.llm_provider ?? ""}
        />
      </div>

      <section className="space-y-3">
        <div className="flex items-end justify-between">
          <h2 className="text-base font-semibold text-cyan-400">
            Agents ({AGENTS.length})
          </h2>
          <span className="text-xs text-slate-500">
            Each agent = 1 LLM call. Smaller is cheaper.
          </span>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-slate-800/50 text-xs uppercase text-slate-400">
                <th className="text-left px-3 py-2 font-medium">Phase</th>
                <th className="text-left px-3 py-2 font-medium">Agent</th>
                <th className="text-left px-3 py-2 font-medium">Purpose</th>
                <th className="text-left px-3 py-2 font-medium">Inputs</th>
                <th className="text-center px-3 py-2 font-medium">Calls</th>
              </tr>
            </thead>
            <tbody>
              {AGENTS.map((a) => (
                <tr
                  key={a.name}
                  className="border-t border-slate-800 hover:bg-slate-800/30"
                >
                  <td className="px-3 py-2 text-slate-400 tabular-nums">
                    {a.phase}
                  </td>
                  <td className="px-3 py-2">
                    <span className="font-semibold text-slate-200">
                      {a.name}
                    </span>
                    {a.conditional && (
                      <span className="ml-2 text-[10px] px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20">
                        CONDITIONAL
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-slate-400 text-xs leading-relaxed">
                    {a.purpose}
                  </td>
                  <td className="px-3 py-2 text-slate-500 text-xs">
                    {a.sources.join(", ")}
                  </td>
                  <td className="px-3 py-2 text-center text-slate-300 tabular-nums">
                    {a.llmCalls}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-slate-500 leading-relaxed">
          The previous architecture had separate Bull, Bear, Trader, and
          Strategy agents (4 extra LLM calls per run). These were merged into
          single Debate and TradePlan agents to roughly halve token cost while
          keeping the same outputs. RedTeam and ThesisJudge were added after to
          stress-test the recommendation and grade the investment thesis on a
          0–10 rubric.
        </p>
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-cyan-400">
          Data Sources ({DATA_SOURCES.length})
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {DATA_SOURCES.map((s) => {
            const status = credStatus(s.name);
            return (
              <div
                key={s.name}
                className="bg-slate-900 border border-slate-800 rounded-lg p-4"
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="text-sm font-semibold text-slate-200">
                    {s.name}
                  </span>
                  <div className="flex gap-1.5">
                    {s.free && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                        FREE
                      </span>
                    )}
                    {status === "on" && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                        ● LIVE
                      </span>
                    )}
                    {status === "off" && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20">
                        ● NOT CONFIGURED
                      </span>
                    )}
                  </div>
                </div>
                <p className="text-xs text-slate-400 leading-relaxed mb-2">
                  {s.desc}
                </p>
                <div className="flex items-center justify-between text-[11px] text-slate-500">
                  <span>Auth: {s.auth}</span>
                  <span>Used by: {s.usedBy.join(", ")}</span>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-cyan-400">LLM Backend</h2>
        <div className="bg-slate-900 border border-slate-800 rounded-lg p-4 text-sm text-slate-400 leading-relaxed">
          Reasoning is routed through{" "}
          <span className="text-slate-200">LiteLLM</span>, which supports
          OpenRouter, Anthropic, OpenAI, Google, and local Ollama models. Switch
          models in Settings — the active selection applies to all{" "}
          {AGENTS.length} agents.
        </div>
      </section>
    </div>
  );
}

function Stat({
  label,
  value,
  hint,
}: {
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
      <div className="text-[11px] uppercase tracking-wide text-slate-500">
        {label}
      </div>
      <div className="text-2xl font-bold text-slate-100 mt-1 tabular-nums">
        {value}
      </div>
      {hint && <div className="text-[11px] text-slate-500 mt-1">{hint}</div>}
    </div>
  );
}
