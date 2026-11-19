import { useEffect, useState, type ReactNode } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CircleSlash,
  HelpCircle,
  Info,
  Loader2,
  OctagonX,
  ShieldAlert,
  X,
} from "lucide-react";
import { ApiError } from "../../services/api";
import type { Effect, FindingStatus, Readiness, Severity } from "../../types/api";
import { humanize } from "../../utils/format";

export const DISCLAIMER =
  "Administrative coordination signal only. BuildSignal does not authorize construction work, establish safety, verify field conditions or replace professional judgment.";

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-[22px] font-semibold tracking-tight text-ink">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-sm text-ink-2">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Card({ title, actions, children, className = "", bodyClass = "p-4" }: {
  title?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClass?: string;
}) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <div className="card-header">
          {title && <h2 className="card-title">{title}</h2>}
          {actions}
        </div>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

export function Stat({ label, value, hint, tone = "default", tooltip }: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: "default" | "blocked" | "review" | "risk" | "ready";
  tooltip?: string;
}) {
  const bar = { default: "bg-line-strong", blocked: "bg-blocked", review: "bg-review", risk: "bg-risk", ready: "bg-ready" }[tone];
  return (
    <div className="card relative overflow-hidden px-4 py-3" title={tooltip}>
      <span className={`absolute inset-y-0 left-0 w-1 ${bar}`} aria-hidden />
      <div className="text-[11px] font-semibold tracking-wide text-ink-3 uppercase">{label}</div>
      <div className="mt-1 text-[26px] leading-none font-semibold text-ink tabular-nums">{value}</div>
      {hint && <div className="mt-1.5 text-xs text-ink-2">{hint}</div>}
    </div>
  );
}

const READINESS: Record<Readiness, { cls: string; icon: typeof OctagonX; label: string; tip: string }> = {
  BLOCKED: { cls: "bg-blocked-bg text-blocked border-blocked/30", icon: OctagonX, label: "Blocked",
    tip: "An explicitly configured hard prerequisite is unresolved." },
  NEEDS_REVIEW: { cls: "bg-review-bg text-review border-review/30", icon: HelpCircle, label: "Needs review",
    tip: "Important information is missing, ambiguous, conflicting or unverifiable." },
  AT_RISK: { cls: "bg-risk-bg text-risk border-risk/30", icon: AlertTriangle, label: "At risk",
    tip: "Records are identifiable, but warnings require attention." },
  READY: { cls: "bg-ready-bg text-ready border-ready/30", icon: CheckCircle2, label: "Checks satisfied",
    tip: "All configured administrative prerequisites are documented and no blocking, review or warning findings remain. This is not an authorization to start work." },
};

export function ReadinessBadge({ value, size = "sm" }: { value: Readiness | null | undefined; size?: "sm" | "lg" }) {
  if (!value)
    return (
      <span className="inline-flex items-center gap-1 rounded border border-line bg-surface-2 px-1.5 py-0.5 text-xs text-ink-3" title="Completed activities are not assessed.">
        <CircleSlash size={12} /> Not assessed
      </span>
    );
  const r = READINESS[value];
  const Icon = r.icon;
  return (
    <span title={r.tip}
      className={`inline-flex items-center gap-1 rounded border font-semibold whitespace-nowrap ${r.cls} ${size === "lg" ? "px-2.5 py-1 text-sm" : "px-1.5 py-0.5 text-xs"}`}>
      <Icon size={size === "lg" ? 16 : 12} aria-hidden /> {r.label}
      <span className="sr-only"> ({value})</span>
    </span>
  );
}

export const readinessLabel = (v: Readiness) => READINESS[v].label;

const SEV: Record<Severity, string> = {
  CRITICAL: "bg-blocked text-white border-blocked",
  HIGH: "bg-blocked-bg text-blocked border-blocked/30",
  MEDIUM: "bg-risk-bg text-risk border-risk/30",
  LOW: "bg-info-bg text-info border-line",
};
export function SeverityBadge({ value }: { value: Severity }) {
  return <span className={`inline-flex rounded border px-1.5 py-0.5 text-[11px] font-semibold tracking-wide ${SEV[value]}`}>{value}</span>;
}

const EFFECT_TIP: Record<Effect, string> = {
  BLOCKING: "Contributes BLOCKED to the activity classification.",
  REVIEW: "Contributes NEEDS_REVIEW to the activity classification.",
  WARNING: "Contributes AT_RISK to the activity classification.",
  INFORMATIONAL: "Recorded for monitoring; does not change the classification.",
};
export function EffectBadge({ value }: { value: Effect }) {
  const cls = { BLOCKING: "text-blocked", REVIEW: "text-review", WARNING: "text-risk", INFORMATIONAL: "text-info" }[value];
  return <span title={EFFECT_TIP[value]} className={`text-[11px] font-semibold tracking-wide ${cls}`}>{value}</span>;
}

const STATUS: Record<FindingStatus, string> = {
  OPEN: "bg-surface text-ink border-line-strong",
  ACKNOWLEDGED: "bg-accent-soft text-accent border-accent/30",
  IN_PROGRESS: "bg-accent-soft text-accent border-accent/30",
  RESOLVED: "bg-ready-bg text-ready border-ready/30",
  DISMISSED: "bg-info-bg text-info border-line",
  REOPENED: "bg-review-bg text-review border-review/30",
};
export function StatusBadge({ value, active }: { value: FindingStatus; active?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1">
      <span className={`inline-flex rounded border px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap ${STATUS[value]}`}>{humanize(value)}</span>
      {active === false && <span className="text-[11px] text-ink-3" title="The triggering condition is no longer present in source data.">· condition cleared</span>}
      {active && (value === "RESOLVED" || value === "DISMISSED") && (
        <span className="text-[11px] text-review" title="The condition is still detected in the latest source data.">· still detected</span>
      )}
    </span>
  );
}

export function Pill({ children, tone = "neutral", title }: { children: ReactNode; tone?: "neutral" | "accent" | "ready" | "risk" | "blocked"; title?: string }) {
  const cls = { neutral: "bg-surface-2 text-ink-2 border-line", accent: "bg-accent-soft text-accent border-accent/20", ready: "bg-ready-bg text-ready border-ready/20", risk: "bg-risk-bg text-risk border-risk/20", blocked: "bg-blocked-bg text-blocked border-blocked/20" }[tone];
  return <span title={title} className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap ${cls}`}>{children}</span>;
}

export function Disclaimer({ compact = false }: { compact?: boolean }) {
  return (
    <div role="note" className={`flex items-start gap-2 rounded-md border border-line-strong bg-surface-2 text-ink-2 ${compact ? "px-3 py-2 text-xs" : "px-4 py-2.5 text-[13px]"}`}>
      <ShieldAlert size={compact ? 14 : 16} className="mt-0.5 shrink-0 text-ink-3" aria-hidden />
      <span>{DISCLAIMER}</span>
    </div>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 px-4 py-8 text-sm text-ink-3" role="status">
      <Loader2 size={16} className="animate-spin" /> {label}
    </div>
  );
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  const msg = error instanceof ApiError ? error.message : error instanceof Error ? error.message : "Something went wrong.";
  const offline = error instanceof TypeError;
  return (
    <div role="alert" className="flex items-start gap-3 rounded-md border border-blocked/30 bg-blocked-bg px-4 py-3 text-sm text-blocked">
      <AlertCircle size={18} className="mt-0.5 shrink-0" />
      <div className="flex-1">
        <div className="font-medium">{offline ? "The BuildSignal API is not reachable." : "Could not load data."}</div>
        <div className="mt-0.5 text-ink-2">{offline ? "Start the backend with `make backend` and retry." : msg}</div>
      </div>
      {retry && <button className="btn-secondary" onClick={retry}>Retry</button>}
    </div>
  );
}

export function EmptyState({ title, children, icon }: { title: string; children?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-10 text-center">
      <div className="mb-2 text-ink-3">{icon ?? <Info size={22} />}</div>
      <div className="text-sm font-medium text-ink">{title}</div>
      {children && <div className="mt-1 max-w-md text-sm text-ink-2">{children}</div>}
    </div>
  );
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="flex items-center justify-between px-3 py-2 text-xs text-ink-2">
      <span>{total === 0 ? "No results" : `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, total)} of ${total}`}</span>
      <div className="flex items-center gap-1">
        <button className="btn-ghost px-2 py-1" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page"><ChevronLeft size={14} /></button>
        <span className="px-1">Page {page} of {pages}</span>
        <button className="btn-ghost px-2 py-1" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page"><ChevronRight size={14} /></button>
      </div>
    </div>
  );
}

export function Field({ label, children, htmlFor, hint }: { label: string; children: ReactNode; htmlFor?: string; hint?: string }) {
  return (
    <div>
      <label className="label" htmlFor={htmlFor}>{label}</label>
      {children}
      {hint && <p className="mt-1 text-[11px] text-ink-3">{hint}</p>}
    </div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string; count?: number }[]; value: T; onChange: (t: T) => void }) {
  return (
    <div role="tablist" className="mb-4 flex gap-1 overflow-x-auto border-b border-line">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium whitespace-nowrap ${value === t.id ? "border-navy text-ink" : "border-transparent text-ink-3 hover:text-ink"}`}>
          {t.label}
          {t.count !== undefined && <span className="ml-1.5 rounded bg-surface-2 px-1.5 text-[11px] text-ink-2">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Toast({ message, tone = "ready", onClose }: { message: string; tone?: "ready" | "blocked"; onClose: () => void }) {
  useEffect(() => {
    const t = setTimeout(onClose, 5000);
    return () => clearTimeout(t);
  }, [onClose, message]);
  return (
    <div role="status" className={`fixed right-5 bottom-5 z-50 flex max-w-md items-start gap-2 rounded-md border px-4 py-3 text-sm shadow-lg ${tone === "ready" ? "border-ready/30 bg-ready-bg text-ready" : "border-blocked/30 bg-blocked-bg text-blocked"}`}>
      {tone === "ready" ? <CheckCircle2 size={16} className="mt-0.5" /> : <AlertCircle size={16} className="mt-0.5" />}
      <span className="flex-1 text-ink">{message}</span>
      <button onClick={onClose} aria-label="Dismiss" className="text-ink-3 hover:text-ink"><X size={14} /></button>
    </div>
  );
}

export function useToast() {
  const [toast, setToast] = useState<{ message: string; tone: "ready" | "blocked" } | null>(null);
  return {
    show: (message: string, tone: "ready" | "blocked" = "ready") => setToast({ message, tone }),
    node: toast ? <Toast message={toast.message} tone={toast.tone} onClose={() => setToast(null)} /> : null,
  };
}

export function KeyValue({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(120px,auto)_1fr] gap-x-4 gap-y-1.5 text-sm">
      {items.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-ink-3">{k}</dt>
          <dd className="min-w-0 break-words text-ink">{v ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

export function SortHeader({ label, field, sort, order, onSort }: { label: string; field: string; sort: string; order: "asc" | "desc"; onSort: (f: string) => void }) {
  const active = sort === field;
  return (
    <th className="th">
      <button className="inline-flex items-center gap-1 uppercase hover:text-ink" onClick={() => onSort(field)} aria-sort={active ? (order === "asc" ? "ascending" : "descending") : "none"}>
        {label} {active ? (order === "asc" ? "▲" : "▼") : ""}
      </button>
    </th>
  );
}
