import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { useApp } from "../app/AppContext";
import { api, qs } from "../services/api";
import type { ActivitySummary, Page, Readiness, ReviewAction } from "../types/api";
import { Card, Disclaimer, EmptyState, ErrorState, Loading, PageHeader, Pill, ReadinessBadge, Stat } from "../components/ui";
import { QualityTrend, RankedBars, ReadinessBars, type TrendPoint } from "../components/charts/charts";
import { fmtDate, fmtDateTime, fmtPctValue, humanize } from "../utils/format";

interface Metrics {
  reference_date: string;
  lookahead_window: { start: string; end: string };
  activities_in_lookahead: number;
  lookahead_distribution: Record<Readiness, number>;
  readiness_distribution: Record<Readiness, number>;
  findings_open: number;
  findings_unassigned: number;
  findings_critical_unresolved: number;
  findings_by_category: Record<string, number>;
  findings_by_responsible_party: Record<string, number>;
  data_completeness_by_record_type: Record<string, { evaluated: number; passing: number; pct: number | null }>;
  data_quality_summary: Record<string, { pct: number | null; evaluated: number; failing: number }>;
  evidence_coverage: number | null;
  latest_import: { id: number; filename: string; record_type: string; status: string; imported_at: string; records_accepted: number; records_rejected: number } | null;
}

interface ImportRow { id: number; original_filename: string; record_type: string; source_system: string; import_status: string; imported_at: string; records_accepted: number; records_rejected: number; outcome_counts: Record<string, number> }

export default function Overview() {
  const { projectId, projects } = useApp();
  const navigate = useNavigate();
  const enabled = projectId !== null;
  const m = useQuery({ queryKey: ["metrics", projectId], queryFn: () => api.get<Metrics>(`/projects/${projectId}/metrics`), enabled });
  const trend = useQuery({ queryKey: ["trend", projectId], queryFn: () => api.get<TrendPoint[]>(`/projects/${projectId}/findings-trend`), enabled });
  const look = useQuery({ queryKey: ["lookahead", projectId, {}], queryFn: () => api.get<{ items: ActivitySummary[] }>(`/projects/${projectId}/lookahead`), enabled });
  const imports = useQuery({ queryKey: ["imports", projectId, 1], queryFn: () => api.get<Page<ImportRow>>(`/projects/${projectId}/imports${qs({ page_size: 5 })}`), enabled });
  const reviews = useQuery({ queryKey: ["reviews", projectId, "human"], queryFn: () => api.get<Page<ReviewAction>>(`/projects/${projectId}/review-actions${qs({ human_only: true, page_size: 6 })}`), enabled });

  if (!enabled) return <Loading label="Loading projects…" />;
  if (m.error) return <ErrorState error={m.error} retry={() => m.refetch()} />;
  if (!m.data) return <Loading />;
  const d = m.data;
  const dist = d.lookahead_distribution;
  const completeness = Object.values(d.data_completeness_by_record_type);
  const evaluated = completeness.reduce((s, r) => s + r.evaluated, 0);
  const passing = completeness.reduce((s, r) => s + r.passing, 0);
  const critical = (look.data?.items ?? [])
    .filter((a) => (a.priority === "CRITICAL" || a.priority === "HIGH") && a.readiness_status !== "READY")
    .slice(0, 8);
  const project = projects.find((p) => p.id === projectId);

  return (
    <div className="space-y-5">
      <PageHeader title="Overview"
        subtitle={<>Readiness of planned work in <b>{project?.name}</b> for the {fmtDate(d.lookahead_window.start)} – {fmtDate(d.lookahead_window.end)} lookahead, computed from imported records.</>}
        actions={<Link to="/lookahead" className="btn-primary">Open lookahead</Link>} />
      <Disclaimer />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
        <Stat label="Active projects" value={projects.filter((p) => p.status === "ACTIVE").length} />
        <Stat label="Activities in lookahead" value={d.activities_in_lookahead} hint="3-week planning window" />
        <Stat label="Blocked" value={dist.BLOCKED} tone="blocked" tooltip="An explicitly configured hard prerequisite is unresolved." hint="Hard prerequisite open" />
        <Stat label="Needs review" value={dist.NEEDS_REVIEW} tone="review" hint="Missing or conflicting data" />
        <Stat label="At risk" value={dist.AT_RISK} tone="risk" hint="Warnings need attention" />
        <Stat label="Checks satisfied" value={dist.READY} tone="ready" hint="All configured checks pass" />
        <Stat label="Open findings" value={d.findings_open} hint="Active conditions in follow-up" />
        <Stat label="Unassigned findings" value={d.findings_unassigned} hint="No action owner yet" />
        <Stat label="Unresolved critical" value={d.findings_critical_unresolved} tone={d.findings_critical_unresolved ? "blocked" : "default"} />
        <Stat label="Source completeness" value={evaluated ? fmtPctValue((100 * passing) / evaluated) : "—"} hint={`${passing} of ${evaluated} records complete`} />
        <Stat label="Evidence coverage" value={d.evidence_coverage !== null ? `${Math.round(d.evidence_coverage * 100)}%` : "—"} hint="Findings with source evidence" />
        <Stat label="Latest import" value={<span className="text-base">{d.latest_import ? humanize(d.latest_import.status) : "None"}</span>}
          hint={d.latest_import ? <span className="block truncate" title={d.latest_import.filename}>{d.latest_import.filename}<br />{fmtDateTime(d.latest_import.imported_at)}</span> : "No imports yet"} />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Lookahead readiness" actions={<span className="text-xs text-ink-3">Click a bar to filter</span>}>
          <ReadinessBars data={dist} onSelect={(r) => navigate(`/lookahead?readiness=${r}`)} />
        </Card>
        <Card title="Active findings by category">
          {Object.keys(d.findings_by_category).length ? (
            <RankedBars data={Object.entries(d.findings_by_category).sort((a, b) => b[1] - a[1]).map(([name, value]) => ({ name: humanize(name), value }))} />
          ) : <EmptyState title="No active findings" />}
        </Card>
        <Card title="Active findings by responsible company">
          <RankedBars data={Object.entries(d.findings_by_responsible_party).slice(0, 8).map(([name, value]) => ({ name: name.replace(" (fictional)", ""), value }))} />
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-5">
        <Card title="Upcoming high-priority activities not yet clear" className="xl:col-span-3" bodyClass="p-0">
          {look.isLoading ? <Loading /> : critical.length === 0 ? <EmptyState title="No critical or high-priority activities need attention." /> : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead><tr><th className="th">Activity</th><th className="th">Start</th><th className="th">Company</th><th className="th">Findings</th><th className="th">Readiness</th></tr></thead>
                <tbody>
                  {critical.map((a) => (
                    <tr key={a.id} className="hover:bg-surface-2">
                      <td className="td"><Link to={`/activities/${a.id}`} className="link mono">{a.activity_code}</Link><div className="text-xs text-ink-2">{a.description}</div></td>
                      <td className="td whitespace-nowrap">{fmtDate(a.planned_start)}</td>
                      <td className="td text-xs">{a.responsible_company?.replace(" (fictional)", "") ?? <span className="text-review">None</span>}</td>
                      <td className="td">{a.open_findings}</td>
                      <td className="td"><ReadinessBadge value={a.readiness_status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
        <Card title="Data-quality trend by assessment run" className="xl:col-span-2">
          {trend.data?.length ? <QualityTrend points={trend.data} /> : <Loading />}
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Recent imports" actions={<Link to="/data-sources" className="link text-xs">All imports</Link>} bodyClass="p-0 overflow-x-auto">
          <table className="w-full min-w-[560px]">
            <thead><tr><th className="th">File</th><th className="th">Category</th><th className="th">Accepted</th><th className="th">Rejected</th><th className="th">Imported</th></tr></thead>
            <tbody>
              {(imports.data?.items ?? []).map((i) => (
                <tr key={i.id}>
                  <td className="td"><Link className="link" to={`/data-sources/imports/${i.id}`}>{i.original_filename}</Link><div className="text-[11px] text-ink-3">{i.source_system}</div></td>
                  <td className="td text-xs">{humanize(i.record_type)}</td>
                  <td className="td">{i.records_accepted}</td>
                  <td className="td">{i.records_rejected ? <Pill tone="blocked">{i.records_rejected}</Pill> : 0}</td>
                  <td className="td text-xs whitespace-nowrap">{fmtDateTime(i.imported_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card title="Recent human review actions" actions={<Link to="/actions" className="link text-xs">Actions</Link>} bodyClass="p-0">
          {reviews.data?.items.length ? (
            <ul className="divide-y divide-line">
              {reviews.data.items.map((r) => (
                <li key={r.id} className="px-4 py-2.5 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{r.reviewer_name}</span>
                    <Pill tone="accent">{humanize(r.action_type)}</Pill>
                    {r.activity_code && <span className="mono text-ink-2">{r.activity_code}</span>}
                    <span className="ml-auto text-xs text-ink-3">{fmtDateTime(r.created_at)}</span>
                  </div>
                  <Link to={`/findings/${r.finding_id}`} className="mt-0.5 block truncate text-xs text-ink-2 hover:underline">{r.finding_title}</Link>
                </li>
              ))}
            </ul>
          ) : <EmptyState title="No review actions recorded yet" />}
        </Card>
      </div>
    </div>
  );
}
