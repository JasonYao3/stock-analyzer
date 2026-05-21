import { Component, type ReactNode } from "react";

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}

interface State {
  error: Error | null;
}

export default class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: { componentStack?: string | null }) {
    // eslint-disable-next-line no-console
    console.error("ErrorBoundary caught:", error, info);
  }

  reset = () => this.setState({ error: null });

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;

    if (this.props.fallback) return this.props.fallback;

    return (
      <div className="p-8 max-w-2xl mx-auto">
        <div className="bg-red-500/5 border border-red-500/30 rounded-xl p-6 space-y-4">
          <h2 className="text-lg font-semibold text-red-400 flex items-center gap-2">
            <span>⚠</span> Something went wrong
          </h2>
          <p className="text-sm text-slate-300">
            The page crashed while rendering. The rest of the app is still
            usable.
          </p>
          <pre className="text-xs text-slate-400 bg-slate-900 rounded p-3 overflow-x-auto max-h-48">
            {error.message}
            {error.stack && (
              <>
                {"\n\n"}
                {error.stack.split("\n").slice(0, 6).join("\n")}
              </>
            )}
          </pre>
          <div className="flex gap-2">
            <button
              onClick={this.reset}
              className="bg-cyan-600/20 text-cyan-400 border border-cyan-500/30 hover:bg-cyan-600/30 px-3 py-1.5 rounded text-xs font-medium transition-colors"
            >
              Try again
            </button>
            <button
              onClick={() => window.location.reload()}
              className="bg-slate-800 text-slate-300 border border-slate-700 hover:bg-slate-700 px-3 py-1.5 rounded text-xs font-medium transition-colors"
            >
              Reload page
            </button>
          </div>
        </div>
      </div>
    );
  }
}
