import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api } from "../services/api";
import type { Project } from "../types/api";
import { Card, ErrorState, KeyValue, Loading, PageHeader, Pill, Stat } from "../components/ui";
import { fmtDate, fmtDateTime, humanize } from "../utils/format";

interface Detail {
  project: Project;
  work_areas: { id: number; area_code: string; name: string; floor: string | null; zone: string | null }[];
  trade_partners: { id: number; code: string; company_name: string; trade_type: string | null; status: string; activities: number }[];
  users: { id: number; display_name: string; email: string; role_label: string }[];
  requirement_profiles: { trade_type: string; requires_submittal: boolean; requires_material: boolean; requires_inspection: boolean; requires_owner: boolean; requires_trade_partner: boolean; requires_work_area: boolean; version: number; notes: string | null }[];
  id_mappings: { id: number; record_type: string; source_system: string; external_value: string; canonical_value: string; note: string | null }[];
}

const Y = ({ v }: { v: boolean }) => (v ? <Pill tone="accent">Required</Pill> : <span className="text-xs text-ink-3">—</span>);

export default function ProjectDetail() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["project", id], queryFn: () => api.get<Detail>(`/projects/${id}`) });
  if (q.error) return <ErrorState error={q.error} />;
  if (!q.data) return <Loading />;
  const { project: p } = q.data;
  return (
    <div className="space-y-4">
      <div className="text-xs text-ink-3"><Link to="/projects" className="hover:underline">Projects</Link> / {p.project_code}</div>
      <PageHeader title={p.name} subtitle={p.description ?? undefined} actions={<Link className="btn-primary" to="/lookahead">Lookahead</Link>} />
      <div className="grid gap-3 md:grid-cols-4">
        <Stat label="Activities" value={p.total_activities} /><Stat label="Open findings" value={p.open_findings} />
        <Stat label="Trade partners" value={q.data.trade_partners.length} /><Stat label="Work areas" value={q.data.work_areas.length} />
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Project">
          <KeyValue items={[["Code", p.project_code], ["Type", p.project_type], ["Location", p.location], ["Start", fmtDate(p.start_date)], ["Planned finish", fmtDate(p.planned_finish_date)], ["Status", p.status], ["Last import", fmtDateTime(p.last_import_at)]]} />
          <p className="mt-3 text-xs text-ink-3">Fictional project for demonstration. Not a real site, client or contractor project.</p>
        </Card>
        <Card title="Trade partners" className="xl:col-span-2" bodyClass="p-0">
          <table className="w-full"><thead><tr><th className="th">Code</th><th className="th">Company</th><th className="th">Trade</th><th className="th">Status</th><th className="th text-right">Activities</th></tr></thead>
            <tbody>{q.data.trade_partners.map((t) => <tr key={t.id}><td className="td mono text-xs">{t.code}</td><td className="td">{t.company_name}</td><td className="td text-xs">{humanize(t.trade_type)}</td>
              <td className="td"><Pill tone={t.status === "ACTIVE" ? "ready" : "blocked"}>{humanize(t.status)}</Pill></td><td className="td text-right">{t.activities}</td></tr>)}</tbody></table>
        </Card>
      </div>
      <Card title="Requirement profiles (which records each trade must have)" bodyClass="p-0" actions={<Link className="link text-xs" to="/rules">Edit in Rules & Configuration</Link>}>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px]"><thead><tr><th className="th">Trade</th><th className="th">Submittal</th><th className="th">Material</th><th className="th">Inspection</th><th className="th">Owner</th><th className="th">Trade partner</th><th className="th">Work area</th><th className="th">Version</th><th className="th">Notes</th></tr></thead>
            <tbody>{q.data.requirement_profiles.map((r) => <tr key={r.trade_type}><td className="td font-medium">{humanize(r.trade_type)}</td><td className="td"><Y v={r.requires_submittal} /></td><td className="td"><Y v={r.requires_material} /></td><td className="td"><Y v={r.requires_inspection} /></td><td className="td"><Y v={r.requires_owner} /></td><td className="td"><Y v={r.requires_trade_partner} /></td><td className="td"><Y v={r.requires_work_area} /></td><td className="td text-xs">v{r.version}</td><td className="td text-xs text-ink-2">{r.notes}</td></tr>)}</tbody></table>
        </div>
      </Card>
      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Work areas" bodyClass="p-0">
          <table className="w-full"><tbody>{q.data.work_areas.map((w) => <tr key={w.id}><td className="td mono text-xs">{w.area_code}</td><td className="td text-sm">{w.name}<div className="text-[11px] text-ink-3">{w.floor} · {w.zone}</div></td></tr>)}</tbody></table>
        </Card>
        <Card title="Project team (fictional, simulated)" bodyClass="p-0">
          <table className="w-full"><tbody>{q.data.users.map((u) => <tr key={u.id}><td className="td text-sm">{u.display_name}<div className="text-[11px] text-ink-3">{u.email}</div></td><td className="td text-xs">{u.role_label}</td></tr>)}</tbody></table>
        </Card>
        <Card title="Documented ID mappings" bodyClass="p-0">
          {q.data.id_mappings.length === 0 ? <p className="p-4 text-sm text-ink-3">None</p> : (
            <ul className="divide-y divide-line">{q.data.id_mappings.map((m) => <li key={m.id} className="px-4 py-2 text-sm"><span className="mono">{m.source_system}</span>: <span className="mono">"{m.external_value}"</span> → <span className="mono">{m.canonical_value}</span><div className="text-xs text-ink-2">{m.note}</div></li>)}</ul>
          )}
        </Card>
      </div>
    </div>
  );
}
