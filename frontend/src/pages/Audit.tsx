import { Fragment, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, ShieldCheck, XCircle } from "lucide-react";
import { useApp } from "../app/AppContext";
import { api, qs } from "../services/api";
import { Card, ErrorState, KeyValue, Loading, PageHeader, Pagination, Pill, Tabs } from "../components/ui";
import { ClassificationTrend } from "../components/charts/charts";
import { fmtDateTime, humanize, shortHash } from "../utils/format";

interface AuditEvent { sequence_number: number; actor: string; action: string; entity_type: string; entity_id: string | null; payload: Record<string, unknown>; previous_hash: string; event_hash: string; created_at: string }
interface Verify { valid: boolean; events_checked: number; head_hash: string; genesis_hash: string; problems: { sequence_number: number; problem: string; detail: string }[]; note: string; verified_at: string }
interface RunRow { id: number; trigger: string; actor: string; reference_date: string; rule_set_hash: string; completed_at: string | null; activities_assessed: number; blocked: number; needs_review: number; at_risk: number; ready: number; findings_active: number; findings_created: number; findings_cleared: number; findings_reopened: number }

export default function Audit() {
  const { projectId, system } = useApp();
  const [tab, setTab] = useState<"audit" | "runs" | "system">("audit");
  const [page, setPage] = useState(1);
  const [action, setAction] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const events = useQuery({ queryKey: ["audit", page, action], queryFn: () => api.get<{ items: AuditEvent[]; total: number; page: number; page_size: number; actions: string[] }>(`/audit/events${qs({ page, page_size: 25, action })}`) });
  const verify = useMutation({ mutationFn: () => api.get<Verify>("/audit/verify") });
  const runs = useQuery({ queryKey: ["runs", projectId], queryFn: () => api.get<RunRow[]>(`/projects/${projectId}/assessment-runs`), enabled: projectId !== null && tab === "runs" });
  const ai = useQuery({ queryKey: ["ai-status"], queryFn: () => api.get<Record<string, unknown>>("/ai/status") });

  return (
    <div className="space-y-4">
      <PageHeader title="Audit & operations" subtitle="Append-only, hash-chained record of imports, assessments, rule changes and every review action." />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "audit", label: "Audit chain" }, { id: "runs", label: "Assessment runs" }, { id: "system", label: "System" }]} />
      {tab === "audit" && (
        <>
          <Card title="Chain verification" actions={<button className="btn-primary" onClick={() => verify.mutate()} disabled={verify.isPending}><ShieldCheck size={14} /> {verify.isPending ? "Verifying…" : "Verify audit chain"}</button>}>
            <p className="text-sm text-ink-2">Each event hash is <code className="mono">H_n = SHA256(H_(n-1) || canonical_event_n)</code>, starting from a documented genesis hash. Verification recomputes every hash and checks sequence continuity.</p>
            {verify.data && (
              <div className={`mt-3 rounded-md border px-4 py-3 text-sm ${verify.data.valid ? "border-ready/30 bg-ready-bg" : "border-blocked/30 bg-blocked-bg"}`}>
                <div className={`flex items-center gap-2 font-semibold ${verify.data.valid ? "text-ready" : "text-blocked"}`}>
                  {verify.data.valid ? <CheckCircle2 size={16} /> : <XCircle size={16} />} {verify.data.valid ? `Chain intact — ${verify.data.events_checked} events verified` : `${verify.data.problems.length} problem(s) detected`}
                </div>
                <div className="mt-1 text-xs text-ink-2">Head hash <span className="mono">{verify.data.head_hash}</span> · verified {fmtDateTime(verify.data.verified_at)}</div>
                {verify.data.problems.map((p, i) => <div key={i} className="mt-1 text-xs text-blocked">#{p.sequence_number} {p.problem}: {p.detail}</div>)}
                <p className="mt-2 text-xs text-ink-2">{verify.data.note}</p>
              </div>
            )}
          </Card>
          <Card bodyClass="p-0" title={`Events (${events.data?.total ?? "…"})`} actions={
            <select aria-label="Filter action" className="input w-auto py-1 text-xs" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }}>
              <option value="">All actions</option>{events.data?.actions.map((a) => <option key={a} value={a}>{a}</option>)}
            </select>}>
            {events.error ? <div className="p-4"><ErrorState error={events.error} /></div> : !events.data ? <Loading /> : (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[1000px]">
                    <thead><tr><th className="th">Seq</th><th className="th">When</th><th className="th">Actor</th><th className="th">Action</th><th className="th">Entity</th><th className="th">Previous hash</th><th className="th">Event hash</th></tr></thead>
                    <tbody>
                      {events.data.items.map((e) => (
                        <Fragment key={e.sequence_number}>
                          <tr className="cursor-pointer hover:bg-surface-2" onClick={() => setOpen(open === e.sequence_number ? null : e.sequence_number)}>
                            <td className="td text-xs">{e.sequence_number}</td><td className="td text-xs whitespace-nowrap">{fmtDateTime(e.created_at)}</td>
                            <td className="td text-xs">{e.actor}</td><td className="td"><Pill tone="accent">{e.action}</Pill></td>
                            <td className="td text-xs">{e.entity_type} {e.entity_id}</td><td className="td mono text-[11px]" title={e.previous_hash}>{shortHash(e.previous_hash)}</td>
                            <td className="td mono text-[11px]" title={e.event_hash}>{shortHash(e.event_hash)}</td>
                          </tr>
                          {open === e.sequence_number && <tr><td colSpan={7} className="border-b border-line bg-surface-2 px-4 py-2"><pre className="max-h-64 overflow-auto mono whitespace-pre-wrap text-ink-2">{JSON.stringify(e.payload, null, 2)}</pre></td></tr>}
                        </Fragment>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Pagination page={events.data.page} pageSize={events.data.page_size} total={events.data.total} onPage={setPage} />
              </>
            )}
          </Card>
        </>
      )}
      {tab === "runs" && (!runs.data ? <Loading /> : (
        <>
          <Card title="Classification history across assessment runs"><ClassificationTrend points={[...runs.data].reverse().map((r) => ({ ...r, run_id: r.id }))} /></Card>
          <Card bodyClass="p-0" title="Assessment runs">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1000px]">
                <thead><tr><th className="th">Run</th><th className="th">Trigger</th><th className="th">Actor</th><th className="th">Reference date</th><th className="th">Rule set</th><th className="th text-right">Blocked</th><th className="th text-right">Review</th><th className="th text-right">At risk</th><th className="th text-right">Ready</th><th className="th text-right">Findings (+new / −cleared / reopened)</th><th className="th">Completed</th></tr></thead>
                <tbody>{runs.data.map((r) => (
                  <tr key={r.id}><td className="td text-xs">#{r.id}</td><td className="td mono text-xs">{r.trigger}</td><td className="td text-xs">{r.actor}</td><td className="td text-xs">{r.reference_date}</td>
                    <td className="td mono text-[11px]">{shortHash(r.rule_set_hash)}</td><td className="td text-right">{r.blocked}</td><td className="td text-right">{r.needs_review}</td><td className="td text-right">{r.at_risk}</td><td className="td text-right">{r.ready}</td>
                    <td className="td text-right text-xs">{r.findings_active} (+{r.findings_created} / −{r.findings_cleared} / {r.findings_reopened})</td><td className="td text-xs">{fmtDateTime(r.completed_at)}</td></tr>))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      ))}
      {tab === "system" && system && (
        <div className="grid gap-4 xl:grid-cols-2">
          <Card title="Runtime">
            <KeyValue items={[["Application", `${system.app} ${system.version}`], ["Reference date", system.reference_date], ["Lookahead", `${system.lookahead_weeks} weeks`], ["Database", system.database], ["Upload limit", `${system.max_upload_mb} MB`], ["Audit events", String(system.audit_events)]]} />
            <p className="mt-3 text-xs text-ink-2">{system.identity_notice}</p>
            <p className="mt-1 text-xs text-ink-2">{system.synthetic_data_notice}</p>
            <a className="link mt-2 inline-block text-sm" href="/docs" target="_blank" rel="noreferrer">OpenAPI documentation</a>
          </Card>
          <Card title="Local AI (optional)">
            <KeyValue items={Object.entries(ai.data ?? {}).map(([k, v]) => [humanize(k), String(v)])} />
            <p className="mt-3 text-xs text-ink-2">Inference is restricted to a loopback Ollama host. No paid APIs, no remote inference, no telemetry. Every core feature works without a model.</p>
          </Card>
        </div>
      )}
    </div>
  );
}
