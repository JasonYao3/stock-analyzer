import { useEffect, useState, useCallback } from "react";
import { getSettings, updateSettings, testLLM } from "../api";
import type { AppSettings } from "../types";

interface ModelOption {
  provider: string;
  model: string;
  label: string;
  cost: string; // e.g. "Free", "$0.10/1M tokens", etc.
  free: boolean;
}

const MODEL_CATALOG: ModelOption[] = [
  // ── Free / Local (ordered by performance: best → smallest) ──
  {
    provider: "ollama",
    model: "ollama/llama3.1:70b",
    label: "Llama 3.1 70B",
    cost: "Free (local)",
    free: true,
  },
  {
    provider: "ollama",
    model: "ollama/deepseek-r1:8b",
    label: "DeepSeek R1 8B",
    cost: "Free (local)",
    free: true,
  },
  {
    provider: "ollama",
    model: "ollama/qwen2.5:7b",
    label: "Qwen 2.5 7B",
    cost: "Free (local)",
    free: true,
  },
  {
    provider: "ollama",
    model: "ollama/phi3:14b",
    label: "Phi-3 14B",
    cost: "Free (local)",
    free: true,
  },
  {
    provider: "ollama",
    model: "ollama/llama3.1:8b",
    label: "Llama 3.1 8B",
    cost: "Free (local)",
    free: true,
  },
  {
    provider: "ollama",
    model: "ollama/gemma2:9b",
    label: "Gemma 2 9B",
    cost: "Free (local)",
    free: true,
  },
  {
    provider: "ollama",
    model: "ollama/mistral:7b",
    label: "Mistral 7B",
    cost: "Free (local)",
    free: true,
  },
  // ── Paid Models (ordered by performance: best → cheapest) ──
  {
    provider: "openrouter",
    model: "openrouter/anthropic/claude-opus-4",
    label: "Claude Opus 4",
    cost: "$15.00 / 1M input",
    free: false,
  },
  {
    provider: "openrouter",
    model: "openrouter/openai/o3",
    label: "o3",
    cost: "$10.00 / 1M input",
    free: false,
  },
  {
    provider: "openrouter",
    model: "openrouter/anthropic/claude-sonnet-4",
    label: "Claude Sonnet 4",
    cost: "$3.00 / 1M input",
    free: false,
  },
  {
    provider: "openrouter",
    model: "openrouter/openai/gpt-4o",
    label: "GPT-4o",
    cost: "$2.50 / 1M input",
    free: false,
  },
  {
    provider: "openrouter",
    model: "openrouter/openai/gpt-4.1",
    label: "GPT-4.1",
    cost: "$2.00 / 1M input",
    free: false,
  },
  {
    provider: "openrouter",
    model: "openrouter/google/gemini-2.5-pro-preview",
    label: "Gemini 2.5 Pro",
    cost: "$1.25 / 1M input",
    free: false,
  },
  {
    provider: "openrouter",
    model: "openrouter/openai/o4-mini",
    label: "o4-mini",
    cost: "$1.10 / 1M input",
    free: false,
  },
  {
    provider: "openrouter",
    model: "openrouter/google/gemini-2.5-flash",
    label: "Gemini 2.5 Flash",
    cost: "$0.30 / 1M input",
    free: false,
  },
  {
    provider: "openrouter",
    model: "openrouter/deepseek/deepseek-r1",
    label: "DeepSeek R1",
    cost: "$0.55 / 1M input",
    free: false,
  },
  {
    provider: "openrouter",
    model: "openrouter/deepseek/deepseek-chat-v3",
    label: "DeepSeek V3",
    cost: "$0.27 / 1M input",
    free: false,
  },
  {
    provider: "openrouter",
    model: "openrouter/meta-llama/llama-4-maverick",
    label: "Llama 4 Maverick",
    cost: "$0.20 / 1M input",
    free: false,
  },
  {
    provider: "openrouter",
    model: "openrouter/openai/gpt-4o-mini",
    label: "GPT-4o Mini",
    cost: "$0.15 / 1M input",
    free: false,
  },
  {
    provider: "openrouter",
    model: "openrouter/google/gemini-2.0-flash-001",
    label: "Gemini 2.0 Flash",
    cost: "$0.10 / 1M input",
    free: false,
  },
];

export default function Settings() {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{
    ok: boolean;
    text: string;
  } | null>(null);

  const load = useCallback(async () => {
    try {
      const s = await getSettings();
      setSettings(s);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSelectModel = (model: string) => {
    const m = MODEL_CATALOG.find((c) => c.model === model);
    if (!m || !settings) return;
    setSettings({ ...settings, llm_provider: m.provider, llm_model: m.model });
  };

  const handleSave = async () => {
    if (!settings) return;
    setSaving(true);
    setMsg("");
    try {
      const res = await updateSettings({
        llm_provider: settings.llm_provider,
        llm_model: settings.llm_model,
        accuracy_samples: settings.accuracy_samples,
      });
      setMsg(res.message);
      setTimeout(() => setMsg(""), 3000);
    } catch (e) {
      setMsg(String(e));
      setTimeout(() => setMsg(""), 5000);
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    if (!settings) return;
    setTesting(true);
    setTestResult(null);
    try {
      const r = await testLLM(settings.llm_provider, settings.llm_model);
      if (r.ok) {
        setTestResult({
          ok: true,
          text: `✓ ${r.model} responded in ${r.elapsed_ms}ms${r.reply ? ` — “${r.reply}”` : ""}`,
        });
      } else {
        setTestResult({ ok: false, text: `✗ ${r.error ?? "Unknown error"}` });
      }
    } catch (e) {
      setTestResult({ ok: false, text: `✗ ${String(e)}` });
    } finally {
      setTesting(false);
      setTimeout(() => setTestResult(null), 8000);
    }
  };

  if (loading)
    return <div className="p-6 text-slate-500">Loading settings...</div>;
  if (!settings)
    return <div className="p-6 text-red-400">Failed to load settings</div>;

  const freeModels = MODEL_CATALOG.filter((m) => m.free);
  const paidModels = MODEL_CATALOG.filter((m) => !m.free);

  return (
    <div className="p-6 max-w-3xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-100">Settings</h2>
        <p className="text-sm text-slate-500">
          Configure LLM model and API keys
        </p>
      </div>

      {/* Model Selector Dropdown */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
        <div className="flex items-center justify-between mb-4">
          <div>
            <div className="text-xs text-slate-400 uppercase tracking-wide">
              Current Model
            </div>
            <div className="text-lg font-semibold text-slate-100 mt-1">
              {MODEL_CATALOG.find((m) => m.model === settings.llm_model)
                ?.label ?? settings.llm_model}
            </div>
            <div className="text-xs text-slate-500 mt-0.5">
              Provider: {settings.llm_provider}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={handleTest}
              disabled={testing}
              className="bg-slate-800 hover:bg-slate-700 border border-slate-700 disabled:opacity-50 text-slate-200 px-4 py-2 rounded-lg text-sm font-medium transition-colors"
            >
              {testing ? "Testing..." : "Test Connection"}
            </button>
            <button
              onClick={handleSave}
              disabled={saving}
              className="bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white px-5 py-2 rounded-lg text-sm font-medium transition-colors"
            >
              {saving ? "Saving..." : "Save Changes"}
            </button>
          </div>
        </div>
        {msg && <div className="text-sm text-emerald-400 mt-2">{msg}</div>}
        {testResult && (
          <div
            className={`text-sm mt-2 ${testResult.ok ? "text-emerald-400" : "text-red-400"}`}
          >
            {testResult.text}
          </div>
        )}

        <label className="text-xs text-slate-400 block mb-1 mt-4">
          Select Model
        </label>
        <select
          value={settings.llm_model}
          onChange={(e) => handleSelectModel(e.target.value)}
          className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2.5 text-sm text-slate-200 w-full focus:outline-none focus:border-cyan-500"
        >
          <optgroup label="Free (Ollama — Local)">
            {freeModels.map((m) => (
              <option key={m.model} value={m.model}>
                {m.label} — {m.cost}
              </option>
            ))}
          </optgroup>
          <optgroup label="Paid (API)">
            {paidModels.map((m) => (
              <option key={m.model} value={m.model}>
                {m.label} — {m.cost}
              </option>
            ))}
          </optgroup>
        </select>
        <p className="text-xs text-slate-500 mt-2">
          Free models require{" "}
          <a
            href="https://ollama.com"
            target="_blank"
            rel="noopener noreferrer"
            className="text-cyan-400 hover:underline"
          >
            Ollama
          </a>{" "}
          installed and running locally. Pull models with{" "}
          <code className="text-xs bg-slate-800 px-1.5 py-0.5 rounded text-cyan-300">
            ollama pull model_name
          </code>
          . Paid models require an API key configured via environment variables.
        </p>
      </div>

      {/* Custom Model */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
        <h3 className="text-sm font-semibold text-slate-300 uppercase tracking-wide mb-3">
          Custom Model
        </h3>
        <div className="flex gap-3">
          <div className="flex-1">
            <label className="text-xs text-slate-400 block mb-1">
              Provider
            </label>
            <select
              value={settings.llm_provider}
              onChange={(e) =>
                setSettings({ ...settings, llm_provider: e.target.value })
              }
              className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200 w-full focus:outline-none focus:border-cyan-500"
            >
              <option value="openrouter">OpenRouter</option>
              <option value="gemini">Google Gemini</option>
              <option value="openai">OpenAI</option>
              <option value="anthropic">Anthropic</option>
              <option value="ollama">Ollama (Local)</option>
            </select>
          </div>
          <div className="flex-[2]">
            <label className="text-xs text-slate-400 block mb-1">
              Model ID
            </label>
            <input
              type="text"
              value={settings.llm_model}
              onChange={(e) =>
                setSettings({ ...settings, llm_model: e.target.value })
              }
              className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200 w-full focus:outline-none focus:border-cyan-500"
              placeholder="e.g. ollama/llama3.1:8b"
            />
          </div>
        </div>
      </div>

      {/* High-Accuracy Mode */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
        <div className="flex items-start justify-between gap-4">
          <div className="flex-1">
            <h3 className="text-sm font-semibold text-slate-300 uppercase tracking-wide mb-1">
              High-Accuracy Mode
            </h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              Runs the Research and Summary LLM calls{" "}
              <span className="text-slate-300">N times in parallel</span> with
              temperature variance, then medians the scores and majority-votes
              the recommendation. Stabilizes probabilities and overall score
              against run-to-run LLM variance.{" "}
              <span className="text-amber-400">
                Costs ~3× the LLM spend per analysis
              </span>{" "}
              when enabled.
            </p>
          </div>
          <label className="flex items-center gap-2 cursor-pointer shrink-0">
            <input
              type="checkbox"
              checked={(settings.accuracy_samples ?? 1) > 1}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  accuracy_samples: e.target.checked ? 3 : 1,
                })
              }
              className="sr-only peer"
            />
            <div className="w-11 h-6 bg-slate-700 peer-checked:bg-cyan-600 rounded-full relative transition-colors after:content-[''] after:absolute after:top-0.5 after:left-0.5 after:bg-white after:rounded-full after:h-5 after:w-5 after:transition-transform peer-checked:after:translate-x-5" />
            <span className="text-sm text-slate-200">
              {(settings.accuracy_samples ?? 1) > 1 ? "On" : "Off"}
            </span>
          </label>
        </div>
        {(settings.accuracy_samples ?? 1) > 1 && (
          <div className="mt-4 flex items-center gap-3">
            <label className="text-xs text-slate-400">Samples per call</label>
            <select
              value={settings.accuracy_samples}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  accuracy_samples: parseInt(e.target.value, 10),
                })
              }
              className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-1.5 text-sm text-slate-200 focus:outline-none focus:border-cyan-500"
            >
              <option value={2}>2 — minimal stability</option>
              <option value={3}>3 — recommended</option>
              <option value={5}>5 — diminishing returns</option>
            </select>
            <span className="text-xs text-slate-500">
              Click <span className="text-slate-300">Save Changes</span> above
              to apply.
            </span>
          </div>
        )}
      </div>

      {/* API Keys */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
        <h3 className="text-sm font-semibold text-slate-300 uppercase tracking-wide mb-3">
          API Keys & Services
        </h3>
        <p className="text-xs text-slate-500 mb-3 leading-relaxed">
          API keys are loaded from environment variables. Set them in the
          backend{" "}
          <code className="text-xs bg-slate-800 px-1.5 py-0.5 rounded text-cyan-300">
            .env
          </code>{" "}
          file or shell:{" "}
          <code className="text-xs bg-slate-800 px-1.5 py-0.5 rounded text-cyan-300">
            ALPHA_VANTAGE_API_KEY
          </code>
          ,{" "}
          <code className="text-xs bg-slate-800 px-1.5 py-0.5 rounded text-cyan-300">
            FRED_API_KEY
          </code>
          ,{" "}
          <code className="text-xs bg-slate-800 px-1.5 py-0.5 rounded text-cyan-300">
            REDDIT_CLIENT_ID
          </code>
          /
          <code className="text-xs bg-slate-800 px-1.5 py-0.5 rounded text-cyan-300">
            REDDIT_CLIENT_SECRET
          </code>
          ,{" "}
          <code className="text-xs bg-slate-800 px-1.5 py-0.5 rounded text-cyan-300">
            OPENROUTER_API_KEY
          </code>
          . Restart the backend after changes.
        </p>
        <div className="grid grid-cols-2 gap-3 text-sm">
          <div className="flex items-center justify-between bg-slate-800 rounded-lg px-4 py-3">
            <span className="text-slate-400">Alpha Vantage API</span>
            <span
              className={
                settings.alpha_vantage_key_set
                  ? "text-emerald-400"
                  : "text-red-400"
              }
            >
              {settings.alpha_vantage_key_set ? "✓ Set" : "✗ Not Set"}
            </span>
          </div>
          <div className="flex items-center justify-between bg-slate-800 rounded-lg px-4 py-3">
            <span className="text-slate-400">FRED API</span>
            <span
              className={
                settings.fred_api_key_set ? "text-emerald-400" : "text-red-400"
              }
            >
              {settings.fred_api_key_set ? "✓ Set" : "✗ Not Set"}
            </span>
          </div>
          <div className="flex items-center justify-between bg-slate-800 rounded-lg px-4 py-3">
            <span className="text-slate-400">Reddit API</span>
            <span
              className={
                settings.reddit_configured ? "text-emerald-400" : "text-red-400"
              }
            >
              {settings.reddit_configured ? "✓ Configured" : "✗ Not Set"}
            </span>
          </div>
          <div className="flex items-center justify-between bg-slate-800 rounded-lg px-4 py-3">
            <span className="text-slate-400">Scheduler</span>
            <span
              className={
                settings.scheduler_enabled
                  ? "text-emerald-400"
                  : "text-slate-500"
              }
            >
              {settings.scheduler_enabled ? "✓ Enabled" : "Disabled"}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
