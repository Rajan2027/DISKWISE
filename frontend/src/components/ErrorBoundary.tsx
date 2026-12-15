import { Component, type ErrorInfo, type ReactNode } from "react";

/** Prevents one failing component from blanking the whole application. */
export default class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error("UI error:", error, info.componentStack); }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" className="m-6 rounded border border-bad/40 bg-bad/10 p-4 text-sm text-bad">
        <p className="font-semibold">Something went wrong while displaying this page.</p>
        <p className="mt-1 break-words text-xs">{this.state.error.message}</p>
        <button className="mt-3 rounded border border-line px-3 py-1.5 text-slate-200 hover:bg-raised"
          onClick={() => { this.setState({ error: null }); }}>Try again</button>
        <a className="ml-3 text-accent underline" href="/">Back to dashboard</a>
      </div>
    );
  }
}
