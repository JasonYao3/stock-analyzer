import { Routes, Route, NavLink, useLocation } from "react-router-dom";
import { Fragment, useState, Suspense, lazy } from "react";
import Home from "./pages/Home";
import ErrorBoundary from "./components/ErrorBoundary";
import {
  AnalysisProvider,
  useAnalysisTracker,
} from "./context/AnalysisContext";
import { ToastProvider } from "./context/ToastContext";

// Code-split heavy routes (recharts + lightweight-charts cost ~400 kB combined).
// Keeps the initial Dashboard load lean.
const StockDetail = lazy(() => import("./pages/StockDetail"));
const Rankings = lazy(() => import("./pages/Rankings"));
const Settings = lazy(() => import("./pages/Settings"));
const DataSources = lazy(() => import("./pages/DataSources"));
const PortfolioRisk = lazy(() => import("./pages/PortfolioRisk"));
const Observability = lazy(() => import("./pages/Observability"));

const navItems = [
  { to: "/", label: "Dashboard", icon: "📊" },
  { to: "/rankings", label: "Rankings", icon: "🏆" },
  { to: "/portfolio/risk", label: "Risk", icon: "🛡️" },
  { to: "/observability", label: "Ops", icon: "📡" },
  { to: "/info", label: "Info", icon: "ℹ️" },
  { to: "/settings", label: "Settings", icon: "⚙️" },
];

function Sidebar({
  collapsed,
  onToggle,
}: {
  collapsed: boolean;
  onToggle: () => void;
}) {
  const { running } = useAnalysisTracker();
  const runningList = Object.values(running);
  const location = useLocation();

  // Detect if we're on a stock detail page
  const stockMatch = location.pathname.match(/^\/stock\/([^/]+)/);
  const activeTicker = stockMatch ? decodeURIComponent(stockMatch[1]) : null;

  return (
    <aside
      className={`shrink-0 bg-slate-900 border-r border-slate-800 flex flex-col transition-all duration-200 ${
        collapsed ? "w-16" : "w-56"
      }`}
    >
      <div className="p-3 border-b border-slate-800 flex items-center gap-2">
        <button
          onClick={onToggle}
          className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-slate-200 transition-colors"
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            className="h-5 w-5"
            viewBox="0 0 20 20"
            fill="currentColor"
          >
            {collapsed ? (
              <path
                fillRule="evenodd"
                d="M3 5a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zM3 10a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zM3 15a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z"
                clipRule="evenodd"
              />
            ) : (
              <path
                fillRule="evenodd"
                d="M3 5a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zM3 10a1 1 0 011-1h6a1 1 0 110 2H4a1 1 0 01-1-1zM3 15a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z"
                clipRule="evenodd"
              />
            )}
          </svg>
        </button>
        {!collapsed && (
          <h1 className="text-lg font-bold text-cyan-400 tracking-wide">
            Stock Analyzer
          </h1>
        )}
      </div>
      <nav className="flex-1 p-3 space-y-1">
        {navItems.map((item, idx) => (
          <Fragment key={item.to}>
            <NavLink
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  collapsed ? "justify-center" : ""
                } ${
                  isActive
                    ? "bg-cyan-500/10 text-cyan-400"
                    : "text-slate-400 hover:bg-slate-800 hover:text-slate-200"
                }`
              }
              title={collapsed ? item.label : undefined}
            >
              <span>{item.icon}</span>
              {!collapsed && item.label}
            </NavLink>
            {/* Inject stock tab between Dashboard (idx 0) and Rankings (idx 1) */}
            {idx === 0 && activeTicker && (
              <NavLink
                to={`/stock/${activeTicker}`}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                    collapsed ? "justify-center" : ""
                  } ${
                    isActive
                      ? "bg-cyan-500/10 text-cyan-400"
                      : "text-slate-400 hover:bg-slate-800 hover:text-slate-200"
                  }`
                }
                title={collapsed ? activeTicker : undefined}
              >
                <span>📈</span>
                {!collapsed && activeTicker}
              </NavLink>
            )}
          </Fragment>
        ))}
      </nav>

      {/* Active analyses */}
      {runningList.length > 0 && (
        <div className="px-3 pb-3">
          <div className="bg-cyan-500/5 border border-cyan-500/20 rounded-lg p-3">
            <div className="flex items-center gap-2 mb-2">
              <span className="relative flex h-2.5 w-2.5">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-cyan-400 opacity-75" />
                <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-cyan-500" />
              </span>
              {!collapsed && (
                <span className="text-xs font-medium text-cyan-400">
                  Active Analyses
                </span>
              )}
            </div>
            {!collapsed &&
              runningList.map((r) => (
                <NavLink
                  key={r.ticker}
                  to={`/stock/${r.ticker}`}
                  className="flex items-center justify-between text-xs py-1 text-slate-400 hover:text-cyan-300 transition-colors"
                >
                  <span className="font-medium">{r.ticker}</span>
                  <span className="text-slate-600">
                    Phase {r.run?.current_phase ?? 0}/5
                  </span>
                </NavLink>
              ))}
          </div>
        </div>
      )}

      {!collapsed && (
        <div className="p-4 border-t border-slate-800 text-xs text-slate-600">
          v1.0 — Multi-Agent Pipeline
        </div>
      )}
    </aside>
  );
}

function RouteFallback() {
  return (
    <div className="p-6">
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-8 text-center text-slate-500 text-sm">
        Loading…
      </div>
    </div>
  );
}

export default function App() {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  return (
    <AnalysisProvider>
      <ToastProvider>
        <div className="flex h-screen overflow-hidden bg-slate-950">
          <Sidebar
            collapsed={sidebarCollapsed}
            onToggle={() => setSidebarCollapsed((c) => !c)}
          />
          <main className="flex-1 overflow-y-auto">
            <ErrorBoundary>
              <Routes>
                <Route path="/" element={<Home />} />
                <Route
                  path="/stock/:ticker"
                  element={
                    <Suspense fallback={<RouteFallback />}>
                      <StockDetail />
                    </Suspense>
                  }
                />
                <Route
                  path="/rankings"
                  element={
                    <Suspense fallback={<RouteFallback />}>
                      <Rankings />
                    </Suspense>
                  }
                />
                <Route
                  path="/portfolio/risk"
                  element={
                    <Suspense fallback={<RouteFallback />}>
                      <PortfolioRisk />
                    </Suspense>
                  }
                />
                <Route
                  path="/observability"
                  element={
                    <Suspense fallback={<RouteFallback />}>
                      <Observability />
                    </Suspense>
                  }
                />
                <Route
                  path="/data-sources"
                  element={
                    <Suspense fallback={<RouteFallback />}>
                      <DataSources />
                    </Suspense>
                  }
                />
                <Route
                  path="/info"
                  element={
                    <Suspense fallback={<RouteFallback />}>
                      <DataSources />
                    </Suspense>
                  }
                />
                <Route
                  path="/settings"
                  element={
                    <Suspense fallback={<RouteFallback />}>
                      <Settings />
                    </Suspense>
                  }
                />
              </Routes>
            </ErrorBoundary>
          </main>
        </div>
      </ToastProvider>
    </AnalysisProvider>
  );
}
