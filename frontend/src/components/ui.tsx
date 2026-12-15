import { type ReactNode, useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Ban, CheckCircle2, CircleAlert, Clock, Info, Loader2, XCircle, type LucideIcon } from "lucide-react";

/** Bordered panel. Use for a titled group of related content, not for every block. */
export const Card = ({ title, children, action, id }: { title?: string; children: ReactNode; action?: ReactNode; id?: string }) => (
  <section id={id} className="scroll-mt-20 rounded-lg border border-line bg-panel">
    {(title || action) && (
      <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
        <h2 className="text-sm font-semibold text-slate-100">{title}</h2>{action}
      </header>
    )}
    <div className="p-4">{children}</div>
  </section>
);

/** Status badge: icon + word + tint, so state is never conveyed by colour alone. */
const tone: Record<string, { cls: string; Icon: LucideIcon; spin?: boolean }> = {
  completed: { cls: "bg-ok/15 text-ok", Icon: CheckCircle2 },
  observed: { cls: "bg-ok/15 text-ok", Icon: CheckCircle2 },
  running: { cls: "bg-accent/15 text-accent", Icon: Loader2, spin: true },
  queued: { cls: "bg-mute/20 text-mute", Icon: Clock },
  cancelled: { cls: "bg-mute/20 text-mute", Icon: Ban },
  unknown: { cls: "bg-mute/20 text-mute", Icon: CircleAlert },
  cancelling: { cls: "bg-warm/15 text-warm", Icon: Ban },
  pending: { cls: "bg-mute/20 text-mute", Icon: Clock },
  synthetic: { cls: "bg-warm/15 text-warm", Icon: AlertTriangle },
  failed: { cls: "bg-bad/15 text-bad", Icon: XCircle },
  not_implemented: { cls: "bg-bad/15 text-bad", Icon: XCircle },
};
export const Badge = ({ value }: { value: string }) => {
  const t = tone[value] ?? tone.unknown;
  return (
    <span className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium ${t.cls}`}>
      <t.Icon className={`h-3 w-3 shrink-0 ${t.spin ? "motion-safe:animate-spin" : ""}`} aria-hidden="true" />{value.replace(/_/g, " ")}
    </span>
  );
};

export const Spinner = () => <Loader2 className="h-5 w-5 animate-spin text-accent" role="status" aria-label="Loading" />;

/** Empty state: say what is missing and, where possible, what to do about it. */
export const Empty = ({ title, hint, icon: Icon, action }: { title: string; hint?: string; icon?: LucideIcon; action?: ReactNode }) => (
  <div className="flex flex-col items-center gap-1 py-10 text-center">
    {Icon && <Icon className="mb-1 h-5 w-5 text-mute" aria-hidden="true" />}
    <p className="text-slate-300">{title}</p>
    {hint && <p className="max-w-prose text-sm text-mute">{hint}</p>}
    {action && <div className="mt-3">{action}</div>}
  </div>
);

/** Inline message with a status-coloured edge, an icon and text. */
const calloutIcon: Record<CalloutTone, LucideIcon> = { error: AlertTriangle, warn: AlertTriangle, info: Info, success: CheckCircle2 };
export type CalloutTone = "error" | "warn" | "info" | "success";
export const Callout = ({ tone: t, children, role }: { tone: CalloutTone; children: ReactNode; role?: "alert" | "status" | "note" }) => {
  const Icon = calloutIcon[t];
  return (
    <div role={role ?? (t === "error" ? "alert" : undefined)} className={`dw-callout dw-callout-${t}`}>
      <Icon className="dw-callout-icon" aria-hidden="true" /><div className="dw-callout-body">{children}</div>
    </div>
  );
};
export const ErrorNote = ({ message, onRetry }: { message: string; onRetry?: () => void }) => (
  <Callout tone="error" role="alert">
    {message}
    {onRetry && <div className="mt-2"><Button variant="secondary" onClick={onRetry}>Retry</Button></div>}
  </Callout>
);
export const Warn = ({ items }: { items: string[] }) => items.length === 0 ? null : (
  <Callout tone="warn"><ul className="space-y-1">{items.map((w, i) => <li key={i}>{w}</li>)}</ul></Callout>
);

/** Button look, shared by <Button> and <LinkButton>. primary = the main action of a form or section; danger = destructive. */
export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export const buttonClass = (variant: ButtonVariant = "primary", extra = "") =>
  `inline-flex min-h-9 items-center justify-center gap-2 rounded px-3 py-1.5 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
    variant === "primary" ? "bg-accent text-ink hover:bg-accent/90"
      : variant === "danger" ? "border border-bad/50 bg-bad/10 text-bad hover:bg-bad/20"
      : "border border-line text-slate-200 hover:bg-raised"} ${extra}`;

export const Button = ({ variant = "primary", loading = false, className = "", disabled, children, ...p }:
  React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant; loading?: boolean }) => (
  <button {...p} disabled={disabled || loading} aria-busy={loading || undefined} className={buttonClass(variant, className)}>
    {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}{children}
  </button>
);

/** A link (route or in-page anchor) that looks like a button. Use for navigation, not for actions that change data. */
export const LinkButton = ({ to, href, variant = "secondary", children, ...p }:
  { to?: string; href?: string; variant?: ButtonVariant; children: ReactNode } & Omit<React.AnchorHTMLAttributes<HTMLAnchorElement>, "href" | "className">) =>
  to ? <Link to={to} className={buttonClass(variant)} {...p}>{children}</Link> : <a href={href} className={buttonClass(variant)} {...p}>{children}</a>;

/** Accessible tab list (arrow keys move between tabs). Render the active panel with <TabPanel>. */
export function Tabs({ tabs, value, onChange, label }: { tabs: { id: string; label: string }[]; value: string; onChange: (id: string) => void; label: string }) {
  const move = (e: React.KeyboardEvent, i: number) => {
    const next = e.key === "ArrowRight" ? (i + 1) % tabs.length : e.key === "ArrowLeft" ? (i - 1 + tabs.length) % tabs.length : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : -1;
    if (next < 0) return;
    e.preventDefault(); onChange(tabs[next].id);
    document.getElementById(`tab-${tabs[next].id}`)?.focus();
  };
  return (
    <div role="tablist" aria-label={label} className="flex flex-wrap gap-1 border-b border-line">
      {tabs.map((t, i) => (
        <button key={t.id} id={`tab-${t.id}`} role="tab" type="button" aria-selected={value === t.id} aria-controls={`panel-${t.id}`} tabIndex={value === t.id ? 0 : -1}
          onClick={() => onChange(t.id)} onKeyDown={(e) => move(e, i)}
          className={`min-h-9 border-b-2 px-3 py-1.5 text-sm font-medium transition-colors ${value === t.id ? "border-accent text-slate-100" : "border-transparent text-mute hover:text-slate-200"}`}>{t.label}</button>))}
    </div>
  );
}
export const TabPanel = ({ id, children }: { id: string; children: ReactNode }) => (
  <div role="tabpanel" id={`panel-${id}`} aria-labelledby={`tab-${id}`} tabIndex={0} className="pt-4">{children}</div>
);

/** Determinate progress, 0–1. Always pair with a text label. */
export const ProgressBar = ({ value, label }: { value: number; label: string }) => {
  const pct = Math.round(Math.min(1, Math.max(0, value)) * 100);
  return <div className="h-1.5 rounded bg-raised" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}><div className="h-1.5 rounded bg-accent" style={{ width: `${pct}%` }} /></div>;
};

/** Page title row: heading, one-line description, and the view's actions. */
export const PageHeader = ({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) => (
  <div className="flex flex-wrap items-start justify-between gap-3">
    <div><h1 className="text-xl font-semibold">{title}</h1>{description && <p className="mt-1 text-sm text-mute">{description}</p>}</div>
    {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
  </div>
);

/** A measured value: label above, figure in monospace. Use inside a <dl> grid. */
export const Stat = ({ label, value, hint, compact }: { label: string; value: ReactNode; hint?: ReactNode; compact?: boolean }) => (
  <div className={compact ? "dw-stat dw-stat-compact" : "dw-stat"}><dt>{label}</dt><dd>{value}</dd>{hint && <p>{hint}</p>}</div>
);

/** Scrollable, labelled region for a table so wide data never breaks the page layout. */
export const TableWrap = ({ label, children }: { label: string; children: ReactNode }) => (
  <div className="dw-table-wrap" role="region" aria-label={label} tabIndex={0}>{children}</div>
);

/** Fetch helper with loading/error state and manual reload. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [state, set] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true });
  const [tick, setTick] = useState(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(fn, deps);
  useEffect(() => {
    let live = true;
    set((s) => ({ ...s, loading: true, error: undefined }));
    run().then((data) => live && set({ data, loading: false }), (e: Error) => live && set({ error: e.message, loading: false }));
    return () => { live = false; };
  }, [run, tick]);
  return { ...state, reload: () => setTick((t) => t + 1) };
}
export const fmtDate = (s: string | null) => (s ? new Date(s).toLocaleString() : "—");
export const fmtBytes = (n: number) => (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${(n / 1024).toFixed(0)} KB`);
