import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { Download, Search } from "lucide-react";
import { useApp } from "../app/AppContext";
import { api, qs } from "../services/api";
import type { Finding, Page } from "../types/api";
import { Card, Disclaimer, EffectBadge, EmptyState, ErrorState, Field, Loading, PageHeader, Pagination, SeverityBadge, StatusBadge } from "../components/ui";
import { fmtDateTime, humanize } from "../utils/format";

export const CATEGORIES = ["RFI", "SUBMITTAL", "MATERIAL", "INSPECTION", "OWNERSHIP", "DEPENDENCY", "DATA_INTEGRITY", "SCHEDULE", "CONFIGURATION"];

export function FindingsTable({ items, showActivity = true }: { items: Finding[]; showActivity?: boolean }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[980px]">
        <thead>
          <tr>
            <th className="th">Finding</th>{showActivity && <th className="th">Activity</th>}<th className="th">Category</th><th className="th">Severity</th>
            <th className="th" title="How this finding contributes to the activity classification">Effect</th><th className="th">Status</th><th className="th">Action owner</th><th className="th">Detected</th>
          </tr>
        </thead>
        <tbody>
          {items.map((f) => (
            <tr key={f.id} className="hover:bg-surface-2">
              <td className="td"><Link className="link" to={`/findings/${f.id}`}>{f.title}</Link><div className="mono text-[11px] text-ink-3">#{f.id} · {f.rule_code} v{f.rule_version} · {f.evidence_count} evidence</div></td>
              {showActivity && <td className="td">{f.activity_id ? <Link className="link mono text-xs" to={`/activities/${f.activity_id}`}>{f.activity_code}</Link> : <span className="text-xs text-ink-3">Project-level</span>}
                {f.responsible_company && <div className="text-[11px] text-ink-3">{f.responsible_company.replace(" (fictional)", "")}</div>}</td>}
              <td className="td text-xs">{humanize(f.category)}</td>
              <td className="td"><SeverityBadge value={f.severity} /></td>
              <td className="td"><EffectBadge value={f.classification_effect} /></td>
              <td className="td"><StatusBadge value={f.status} active={f.condition_active} /></td>
              <td className="td text-xs">{f.assigned_owner_name ?? <span className="text-ink-3">Unassigned</span>}</td>
              <td className="td text-xs whitespace-nowrap">{fmtDateTime(f.detection_timestamp)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Findings() {
  const { projectId } = useApp();
  const [params, setParams] = useSearchParams();
  const get = (k: string, d = "") => params.get(k) ?? d;
  const set = (k: string, v: string) => {
    const n = new URLSearchParams(params);
    if (v) n.set(k, v); else n.delete(k);
    if (k !== "page") n.delete("page");
    setParams(n, { replace: true });
  };
  const filters = {
    status: get("status", "ACTIONABLE"), severity: get("severity"), category: get("category"), effect: get("effect"),
    search: get("search"), active: get("active", "true"), unassigned: get("unassigned"),
    sort: get("sort", "severity"), order: get("order", "asc"), page: Number(get("page", "1")), page_size: 25,
  };
  const q = useQuery({
    queryKey: ["findings", projectId, filters],
    queryFn: () => api.get<Page<Finding>>(`/projects/${projectId}/findings${qs({ ...filters, status: filters.status === "ALL" ? "" : filters.status, active: filters.active === "all" ? "" : filters.active })}`),
    enabled: projectId !== null,
  });
  const onSort = (f: string) => {
    const n = new URLSearchParams(params);
    n.set("order", filters.sort === f ? (filters.order === "asc" ? "desc" : "asc") : "asc");
    n.set("sort", f);
    setParams(n, { replace: true });
  };

  return (
    <div className="space-y-4">
      <PageHeader title="Findings" subtitle="Evidence-backed exceptions produced by deterministic rules. Each finding links to the exact source values that triggered it."
        actions={<button className="btn-secondary" onClick={() => api.download(`/projects/${projectId}/findings/export.csv`, "buildsignal_findings.csv")}><Download size={14} /> Export CSV</button>} />
      <Disclaimer compact />
      <Card bodyClass="p-3">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
          <Field label="Search" htmlFor="fs"><div className="relative"><Search size={14} className="absolute top-2.5 left-2 text-ink-3" />
            <input id="fs" className="input pl-7" placeholder="Title, rule or activity" value={filters.search} onChange={(e) => set("search", e.target.value)} /></div></Field>
          <Field label="Workflow status" htmlFor="fst">
            <select id="fst" className="input" value={filters.status} onChange={(e) => set("status", e.target.value)}>
              <option value="ACTIONABLE">Needs follow-up</option><option value="ALL">All statuses</option>
              {["OPEN", "ACKNOWLEDGED", "IN_PROGRESS", "REOPENED", "RESOLVED", "DISMISSED"].map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
            </select></Field>
          <Field label="Severity" htmlFor="fsev">
            <select id="fsev" className="input" value={filters.severity} onChange={(e) => set("severity", e.target.value)}>
              <option value="">All</option>{["CRITICAL", "HIGH", "MEDIUM", "LOW"].map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
            </select></Field>
          <Field label="Category" htmlFor="fcat">
            <select id="fcat" className="input" value={filters.category} onChange={(e) => set("category", e.target.value)}>
              <option value="">All</option>{CATEGORIES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
            </select></Field>
          <Field label="Effect" htmlFor="feff">
            <select id="feff" className="input" value={filters.effect} onChange={(e) => set("effect", e.target.value)}>
              <option value="">All</option>{["BLOCKING", "REVIEW", "WARNING", "INFORMATIONAL"].map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
            </select></Field>
          <Field label="Condition" htmlFor="fact">
            <select id="fact" className="input" value={filters.active} onChange={(e) => set("active", e.target.value)}>
              <option value="true">Currently detected</option><option value="false">Cleared</option><option value="all">All</option>
            </select></Field>
          <Field label="Assignment" htmlFor="fass">
            <select id="fass" className="input" value={filters.unassigned} onChange={(e) => set("unassigned", e.target.value)}>
              <option value="">Any</option><option value="true">Unassigned only</option>
            </select></Field>
        </div>
      </Card>
      <Card bodyClass="p-0">
        {q.error ? <div className="p-4"><ErrorState error={q.error} retry={() => q.refetch()} /></div> : !q.data ? <Loading /> : q.data.items.length === 0 ? (
          <EmptyState title="No findings match these filters" />
        ) : (
          <>
            <div className="flex items-center justify-end gap-2 border-b border-line px-3 py-1.5 text-xs text-ink-2">
              <label htmlFor="fsort">Sort by</label>
              <select id="fsort" className="input w-auto py-0.5 text-xs" value={filters.sort} onChange={(e) => onSort(e.target.value)}>
                <option value="severity">Severity</option><option value="detection_timestamp">Detected</option>
                <option value="rule_code">Rule</option><option value="status">Status</option>
              </select>
              <button className="btn-ghost px-2 py-0.5 text-xs" onClick={() => onSort(filters.sort)} aria-label="Toggle sort order">
                {filters.order === "asc" ? "Ascending ▲" : "Descending ▼"}
              </button>
            </div>
            <FindingsTable items={q.data.items} />
            <Pagination page={q.data.page} pageSize={q.data.page_size} total={q.data.total} onPage={(p) => set("page", String(p))} />
          </>
        )}
      </Card>
    </div>
  );
}
