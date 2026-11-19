import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ArrowRight, Ban, CheckCircle2, Circle, CircleAlert, History } from "lucide-react";
import { api } from "../services/api";
import type { ActivitySummary, Finding, LinkInfo, Provenance, Readiness, ReviewAction } from "../types/api";
import { Card, Disclaimer, EffectBadge, EmptyState, ErrorState, KeyValue, Loading, PageHeader, Pill, ReadinessBadge, SeverityBadge, StatusBadge } from "../components/ui";
import { LinkBadge, ProvenanceLine } from "../components/evidence/Provenance";
import { fmtDate, fmtDateTime, humanize } from "../utils/format";

interface Dep { activity_id: number; activity_code: string; description: string; status: string; readiness_status: Readiness | null; planned_start: string | null; planned_finish: string | null; dependency_type: string; relationship_source: string | null }
interface Rec { id: number; provenance: Provenance | null; link: LinkInfo; [k: string]: unknown }
interface Detail {
  activity: ActivitySummary;
  provenance: Provenance | null;
  requirement_profile: null | Record<string, boolean | number | string>;
  predecessors: Dep[];
  successors: Dep[];
  rfis: Rec[];
  submittals: Rec[];
  materials: (Rec & { deliveries: { id: number; delivery_code: string; status: string; expected_delivery_date: string | null; actual_delivery_date: string | null; quantity_received: number | null; delivery_reference: string | null; provenance: Provenance | null }[] })[];
  inspections: Rec[];
  unresolved_references: { to_type: string; to_value: string; field_name: string; reason: string }[];
  findings: Finding[];
  review_history: ReviewAction[];
  readiness: {
    classification: Readiness | null;
    precedence: string;
    latest_reasoning: null | { summary: string; findings: { finding_id: number; rule_code: string; rule_version: number; effect: string; severity: string; title: string }[] };
    history: { assessment_id: number; run_id: number; trigger: string; assessed_at: string; classification: Readiness; summary: string; rule_codes: string[] }[];
    changes: { run_id: number; trigger: string; from: Readiness; to: Readiness; added_rules: string[]; removed_rules: string[] }[];
  };
}

const s = (v: unknown) => (v === null || v === undefined || v === "" ? "—" : String(v));

export default function ActivityDetail() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["activity", id], queryFn: () => api.get<Detail>(`/activities/${id}`) });
  if (q.error) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  if (!q.data) return <Loading />;
  const d = q.data;
  const a = d.activity;
  const active = d.findings.filter((f) => f.condition_active);
  const byRecord = (key: string) => active.filter((f) => f.title.includes(key) || f.description.includes(key));
  const reasoning = d.readiness.latest_reasoning;
  const prof = d.requirement_profile;

  return (
    <div className="space-y-4">
      <div className="text-xs text-ink-3"><Link to="/lookahead" className="hover:underline">Lookahead</Link> / {a.activity_code}</div>
      <PageHeader title={`${a.activity_code} — ${a.description}`}
        subtitle={<span className="flex flex-wrap items-center gap-2">{humanize(a.trade_type)} · {a.work_area_code ?? "no work area"} · {fmtDate(a.planned_start)} → {fmtDate(a.planned_finish)} · {humanize(a.status)} · Priority {humanize(a.priority)}</span>}
        actions={<ReadinessBadge value={a.readiness_status} size="lg" />} />
      <Disclaimer compact />

      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Why this classification" className="xl:col-span-2">
          {!d.readiness.classification ? (
            <p className="text-sm text-ink-2">This activity is complete and is not assessed for readiness.</p>
          ) : (
            <div className="space-y-3">
              <p className="text-sm text-ink"><b>{reasoning?.summary}</b></p>
              <p className="text-xs text-ink-2">{d.readiness.precedence}</p>
              {reasoning && reasoning.findings.length > 0 ? (
                <ul className="divide-y divide-line rounded-md border border-line">
                  {[...reasoning.findings].sort((x, y) => rank(y.effect) - rank(x.effect)).map((f) => (
                    <li key={f.finding_id} className="flex flex-wrap items-center gap-2 px-3 py-2 text-sm">
                      <EffectBadge value={f.effect as never} />
                      <Link className="link" to={`/findings/${f.finding_id}`}>{f.title}</Link>
                      <span className="ml-auto mono text-ink-3">{f.rule_code} v{f.rule_version}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="flex items-center gap-2 text-sm text-ready"><CheckCircle2 size={16} /> Every configured requirement is documented and no blocking, review or warning findings remain.</p>
              )}
              <RequirementChips d={d} />
            </div>
          )}
        </Card>
        <Card title="Activity record">
          <KeyValue items={[
            ["Responsible company", a.responsible_company ?? <span className="text-review">Not assigned</span>],
            ["Assigned owner", a.owner_name ?? <span className="text-review">Not assigned</span>],
            ["Work area", a.work_area_code ? `${a.work_area_code} · ${a.work_area_name}` : <span className="text-review">None</span>],
            ["Floor / zone", a.floor ? `${a.floor} · ${a.zone ?? ""}` : "—"],
            ["Schedule ID", a.external_schedule_id ?? "—"],
            ["Requirement profile", prof ? `${prof.trade_type} v${prof.version}` : <span className="text-review">None configured</span>],
            ["Last assessed", fmtDateTime(d.activity.readiness_status ? d.readiness.history[0]?.assessed_at : null)],
          ]} />
          <div className="mt-3"><ProvenanceLine p={d.provenance} /></div>
        </Card>
      </div>

      <Card title="Relationship map">
        <p className="mb-3 text-xs text-ink-2">How supporting records connect to this activity. Required categories come from the requirement profile; absent categories are only flagged when configured as required.</p>
        <div className="flex flex-col gap-2 lg:flex-row lg:items-stretch">
          <FlowCol title="Activity" items={[{ key: a.activity_code, label: a.activity_code, sub: humanize(a.trade_type), state: a.readiness_status === "READY" ? "ok" : "issue" }]} />
          <Arrow />
          <FlowCol title="RFIs" required={false} items={d.rfis.map((r) => ({ key: s(r.rfi_number), label: s(r.rfi_number), sub: `${humanize(String(r.status))}${r.blocks_work ? " · blocks work" : ""}`, state: byRecord(s(r.rfi_number)).length ? "issue" : "ok" }))} />
          <Arrow />
          <FlowCol title="Submittals" required={!!prof?.requires_submittal} items={d.submittals.map((r) => ({ key: s(r.submittal_number), label: `${s(r.submittal_number)} r${s(r.revision)}`, sub: humanize(String(r.status)), state: byRecord(s(r.submittal_number)).length ? "issue" : "ok" }))} />
          <Arrow />
          <FlowCol title="Materials · deliveries" required={!!prof?.requires_material} items={d.materials.flatMap((m) => [
            { key: s(m.material_code), label: s(m.material_code), sub: s(m.description), state: byRecord(s(m.material_code)).length ? "issue" : "ok" },
            ...m.deliveries.map((dl) => ({ key: dl.delivery_code, label: `↳ ${dl.delivery_code}`, sub: `${humanize(dl.status)} · ${fmtDate(dl.expected_delivery_date)}`, state: (byRecord(dl.delivery_code).length ? "issue" : "ok") as "issue" | "ok" })),
          ])} />
          <Arrow />
          <FlowCol title="Inspections" required={!!prof?.requires_inspection} items={d.inspections.map((r) => ({ key: s(r.inspection_code), label: s(r.inspection_code), sub: `${humanize(String(r.status))}${r.result ? ` · ${r.result}` : ""}`, state: byRecord(s(r.inspection_code)).length ? "issue" : "ok" }))} />
          <Arrow />
          <FlowCol title="Findings" items={active.map((f) => ({ key: String(f.id), label: f.rule_code, sub: f.classification_effect, state: f.classification_effect === "INFORMATIONAL" ? "ok" : "issue", href: `/findings/${f.id}` }))} empty="No active findings" />
        </div>
        {d.unresolved_references.length > 0 && (
          <div className="mt-3 rounded-md border border-review/30 bg-review-bg px-3 py-2 text-xs text-ink">
            <b>Unresolved references declared by this activity:</b>{" "}
            {d.unresolved_references.map((u) => `${humanize(u.to_type)} "${u.to_value}" (${u.field_name}, ${u.reason.toLowerCase().replace("_", " ")})`).join("; ")}
          </div>
        )}
      </Card>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Prerequisite activities" bodyClass="p-0"><DepTable rows={d.predecessors} empty="No predecessors recorded" /></Card>
        <Card title="Successor activities" bodyClass="p-0"><DepTable rows={d.successors} empty="No successors recorded" /></Card>
      </div>

      <RecordCard title="Linked RFIs" rows={d.rfis} cols={[["rfi_number", "RFI"], ["subject", "Subject"], ["status", "Status"], ["blocks_work", "Blocks work"], ["due_date", "Due"], ["responsible_party", "Responsible party"]]} />
      <RecordCard title="Linked submittals" rows={d.submittals} cols={[["submittal_number", "Submittal"], ["title", "Title"], ["revision", "Rev"], ["status", "Status"], ["required_date", "Required"], ["reviewer", "Reviewer"]]} />
      <Card title="Linked materials and delivery records" bodyClass="p-0">
        {d.materials.length === 0 ? <EmptyState title="No material records linked">{prof?.requires_material ? "This trade's profile requires material records." : "Not required by this activity's requirement profile."}</EmptyState> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px]">
              <thead><tr><th className="th">Material</th><th className="th">Qty</th><th className="th">Required on site</th><th className="th">PO / submittal</th><th className="th">Deliveries</th><th className="th">Link</th></tr></thead>
              <tbody>
                {d.materials.map((m) => (
                  <tr key={m.id}>
                    <td className="td"><span className="mono font-medium">{s(m.material_code)}</span><div className="text-xs text-ink-2">{s(m.description)}</div><ProvenanceLine p={m.provenance} /></td>
                    <td className="td text-xs">{s(m.quantity)} {s(m.unit)}</td>
                    <td className="td text-xs">{fmtDate(m.required_date as string)}</td>
                    <td className="td text-xs">{s(m.external_reference)}<div className="text-ink-3">{s(m.submittal_number)} r{s(m.submittal_revision)}</div></td>
                    <td className="td text-xs">
                      {m.deliveries.length === 0 ? <span className="text-review">No delivery record</span> : m.deliveries.map((dl) => (
                        <div key={dl.id} className="mb-1.5">
                          <span className="mono font-medium">{dl.delivery_code}</span> · {humanize(dl.status)} · expected {fmtDate(dl.expected_delivery_date)}
                          {dl.actual_delivery_date && <> · received {fmtDate(dl.actual_delivery_date)}</>} · qty {s(dl.quantity_received)}
                          <ProvenanceLine p={dl.provenance} />
                        </div>
                      ))}
                    </td>
                    <td className="td"><LinkBadge link={m.link} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <RecordCard title="Linked inspections" rows={d.inspections} cols={[["inspection_code", "Inspection"], ["inspection_type", "Type"], ["status", "Status"], ["result", "Result"], ["scheduled_date", "Scheduled"], ["work_area_code", "Area"]]} />

      <Card title={`Findings (${active.length} active)`} bodyClass="p-0">
        {d.findings.length === 0 ? <EmptyState title="No findings recorded for this activity" /> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[800px]">
              <thead><tr><th className="th">Finding</th><th className="th">Rule</th><th className="th">Severity</th><th className="th">Effect</th><th className="th">Status</th><th className="th">Owner</th></tr></thead>
              <tbody>
                {d.findings.map((f) => (
                  <tr key={f.id} className={f.condition_active ? "" : "opacity-60"}>
                    <td className="td"><Link className="link" to={`/findings/${f.id}`}>{f.title}</Link></td>
                    <td className="td mono text-xs">{f.rule_code} v{f.rule_version}</td>
                    <td className="td"><SeverityBadge value={f.severity} /></td>
                    <td className="td"><EffectBadge value={f.classification_effect} /></td>
                    <td className="td"><StatusBadge value={f.status} active={f.condition_active} /></td>
                    <td className="td text-xs">{f.assigned_owner_name ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Assessment history" actions={<History size={14} className="text-ink-3" />} bodyClass="p-0">
          {d.readiness.changes.length > 0 && (
            <div className="border-b border-line bg-surface-2 px-4 py-2 text-xs text-ink-2">
              {d.readiness.changes.map((c) => (
                <div key={c.run_id}>Run {c.run_id} ({c.trigger}): {humanize(c.from)} → <b>{humanize(c.to)}</b>
                  {c.added_rules.length > 0 && <> · added {c.added_rules.join(", ")}</>}{c.removed_rules.length > 0 && <> · cleared {c.removed_rules.join(", ")}</>}</div>
              ))}
            </div>
          )}
          <table className="w-full">
            <thead><tr><th className="th">Run</th><th className="th">Trigger</th><th className="th">Assessed</th><th className="th">Classification</th></tr></thead>
            <tbody>
              {d.readiness.history.map((h) => (
                <tr key={h.assessment_id}><td className="td">#{h.run_id}</td><td className="td mono text-xs">{h.trigger}</td><td className="td text-xs">{fmtDateTime(h.assessed_at)}</td><td className="td"><ReadinessBadge value={h.classification} /></td></tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card title="Human review history" bodyClass="p-0">
          {d.review_history.length === 0 ? <EmptyState title="No review actions yet" /> : (
            <ul className="divide-y divide-line">
              {d.review_history.map((r) => (
                <li key={r.id} className="px-4 py-2.5 text-sm">
                  <div className="flex flex-wrap items-center gap-2"><b>{r.reviewer_name ?? r.actor}</b><Pill tone="accent">{humanize(r.action_type)}</Pill>
                    {r.from_status !== r.to_status && <span className="text-xs text-ink-3">{humanize(r.from_status)} → {humanize(r.to_status)}</span>}
                    <span className="ml-auto text-xs text-ink-3">{fmtDateTime(r.created_at)}</span></div>
                  <div className="text-xs text-ink-2">{r.finding_title}</div>
                  {r.comment && <div className="mt-1 text-xs text-ink">{r.comment}</div>}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}

const rank = (e: string) => ({ BLOCKING: 3, REVIEW: 2, WARNING: 1 } as Record<string, number>)[e] ?? 0;

function RequirementChips({ d }: { d: Detail }) {
  const p = d.requirement_profile;
  if (!p) return <div className="text-xs text-review">No requirement profile is configured for this trade, so required records cannot be determined.</div>;
  const items: [string, boolean, number][] = [
    ["Submittal", !!p.requires_submittal, d.submittals.length],
    ["Material", !!p.requires_material, d.materials.length],
    ["Inspection", !!p.requires_inspection, d.inspections.length],
  ];
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs">
      <span className="text-ink-3">Profile {String(p.trade_type)} v{String(p.version)}:</span>
      {items.map(([label, req, n]) => (
        <Pill key={label} tone={!req ? "neutral" : n > 0 ? "ready" : "blocked"} title={req ? "Required by profile" : "Not required by profile"}>
          {label}: {req ? (n > 0 ? `${n} linked` : "required, none linked") : "not required"}
        </Pill>
      ))}
    </div>
  );
}

function Arrow() {
  return <div className="hidden items-center text-line-strong lg:flex"><ArrowRight size={16} /></div>;
}

function FlowCol({ title, items, required, empty }: { title: string; items: { key: string; label: string; sub: string; state: "ok" | "issue"; href?: string }[]; required?: boolean; empty?: string }) {
  return (
    <div className="min-w-0 flex-1 rounded-md border border-line bg-surface-2 p-2">
      <div className="mb-1.5 flex items-center justify-between text-[11px] font-semibold tracking-wide text-ink-3 uppercase">
        {title}{required !== undefined && <span className="font-normal normal-case">{required ? "required" : "optional"}</span>}
      </div>
      {items.length === 0 ? (
        <div className={`flex items-center gap-1 text-xs ${required ? "text-blocked" : "text-ink-3"}`}>
          {required ? <Ban size={12} /> : <Circle size={12} />} {empty ?? (required ? "Required — none linked" : "None linked")}
        </div>
      ) : (
        <ul className="space-y-1">
          {items.map((i) => {
            const body: ReactNode = (
              <>
                <div className="flex items-center gap-1 text-xs font-medium text-ink">
                  {i.state === "issue" ? <CircleAlert size={12} className="shrink-0 text-review" /> : <CheckCircle2 size={12} className="shrink-0 text-ready" />}
                  <span className="truncate mono">{i.label}</span>
                </div>
                <div className="truncate pl-4 text-[11px] text-ink-3">{i.sub}</div>
              </>
            );
            return <li key={i.key} className={`rounded border bg-surface px-1.5 py-1 ${i.state === "issue" ? "border-review/40" : "border-line"}`}>{i.href ? <Link to={i.href}>{body}</Link> : body}</li>;
          })}
        </ul>
      )}
    </div>
  );
}

function DepTable({ rows, empty }: { rows: Dep[]; empty: string }) {
  if (!rows.length) return <EmptyState title={empty} />;
  return (
    <table className="w-full">
      <thead><tr><th className="th">Activity</th><th className="th">Type</th><th className="th">Planned</th><th className="th">Status</th><th className="th">Readiness</th></tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.activity_id}>
            <td className="td"><Link to={`/activities/${r.activity_id}`} className="link mono">{r.activity_code}</Link><div className="text-xs text-ink-2">{r.description}</div></td>
            <td className="td text-xs">{r.dependency_type}</td>
            <td className="td text-xs whitespace-nowrap">{fmtDate(r.planned_start)} → {fmtDate(r.planned_finish)}</td>
            <td className="td text-xs">{humanize(r.status)}</td>
            <td className="td"><ReadinessBadge value={r.readiness_status} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function RecordCard({ title, rows, cols }: { title: string; rows: Rec[]; cols: [string, string][] }) {
  return (
    <Card title={title} bodyClass="p-0">
      {rows.length === 0 ? <EmptyState title={`No ${title.toLowerCase().replace("linked ", "")} linked`} /> : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[800px]">
            <thead><tr>{cols.map(([, l]) => <th key={l} className="th">{l}</th>)}<th className="th">How linked</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  {cols.map(([k], i) => (
                    <td key={k} className={`td text-xs ${i === 0 ? "mono font-medium" : ""}`}>
                      {typeof r[k] === "boolean" ? (r[k] ? "Yes" : "No") : k.endsWith("_date") ? fmtDate(r[k] as string) : k === "status" || k === "result" ? humanize(r[k] as string) : s(r[k])}
                      {i === 0 && <ProvenanceLine p={r.provenance} />}
                    </td>
                  ))}
                  <td className="td"><LinkBadge link={r.link} /><div className="mt-1 text-[11px] text-ink-3">{r.link.relationship_source}</div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
