import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useApp } from "../app/AppContext";
import { api } from "../services/api";
import { Card, EmptyState, ErrorState, Loading, PageHeader, Pill, SeverityBadge, Tabs } from "../components/ui";
import { QualityTrend, dimensionLabel, type TrendPoint } from "../components/charts/charts";
import { fmtPctValue, humanize } from "../utils/format";
import type { Severity } from "../types/api";

interface Dim { dimension: string; definition: string; evaluated: number; passing: number; failing: number; pct: number | null;
  by_record_type: Record<string, { evaluated: number; passing: number; failing: number; pct: number | null }>; examples: { record_type: string; record: string; reason: string }[] }
interface Integration {
  exceptions: { rule_code: string; title: string; severity: Severity; category: string; finding_ids: number[]; activities: string[]; sources: string[] }[];
  exception_counts: Record<string, number>;
  relationship_reliability: { record_type: string; match_method: string; count: number; confidence: number }[];
  source_systems: Record<string, number>;
  matching_policy: string;
}
interface Orphans { unresolved_references: { id: number; from_type: string; from_key: string; to_type: string; to_value: string; field_name: string; reason: string; candidates: number[]; source: { source_filename: string; locator: string; source_system: string } | null }[] }
interface Dups { duplicate_external_ids: { subject: string; title: string; finding_id: number }[]; revision_groups: { record_type: string; external_id: string; revision: number; kind: string; versions: { source_record_id: number; source_system: string; filename: string; locator: string; apply_status: string; payload_sha256: string }[] }[] }

const RECORD_TYPES = ["activities", "rfis", "submittals", "materials", "deliveries", "inspections", "trade_partners"];

function pctTone(p: number | null): string {
  if (p === null) return "text-ink-3";
  return p >= 95 ? "text-ready" : p >= 85 ? "text-risk" : "text-blocked";
}

export default function DataQuality() {
  const { projectId } = useApp();
  const enabled = projectId !== null;
  const [tab, setTab] = useState<"dimensions" | "integration" | "references" | "duplicates">("dimensions");
  const dq = useQuery({ queryKey: ["dq", projectId], queryFn: () => api.get<{ scoring_method: string; dimensions: Dim[] }>(`/projects/${projectId}/data-quality`), enabled });
  const integ = useQuery({ queryKey: ["dq-int", projectId], queryFn: () => api.get<Integration>(`/projects/${projectId}/data-quality/integration`), enabled });
  const orphans = useQuery({ queryKey: ["dq-orph", projectId], queryFn: () => api.get<Orphans>(`/projects/${projectId}/data-quality/orphans`), enabled });
  const dups = useQuery({ queryKey: ["dq-dup", projectId], queryFn: () => api.get<Dups>(`/projects/${projectId}/data-quality/duplicates`), enabled });
  const trend = useQuery({ queryKey: ["trend", projectId], queryFn: () => api.get<TrendPoint[]>(`/projects/${projectId}/findings-trend`), enabled });

  if (dq.error) return <ErrorState error={dq.error} retry={() => dq.refetch()} />;
  if (!dq.data) return <Loading />;

  return (
    <div className="space-y-4">
      <PageHeader title="Data quality & integration" subtitle="How complete, valid, consistent, unique, connected, timely and traceable the imported records are — measured per dimension, never blended into one score." />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
        {dq.data.dimensions.map((d) => (
          <div key={d.dimension} className="card px-3 py-3" title={d.definition}>
            <div className="text-[11px] font-semibold tracking-wide text-ink-3 uppercase">{dimensionLabel(d.dimension)}</div>
            <div className={`mt-1 text-2xl font-semibold tabular-nums ${pctTone(d.pct)}`}>{fmtPctValue(d.pct)}</div>
            <div className="mt-1 text-xs text-ink-2">{d.passing} of {d.evaluated} pass · {d.failing} fail</div>
          </div>
        ))}
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[
        { id: "dimensions", label: "Dimensions by record type" },
        { id: "integration", label: "Integration exceptions", count: integ.data?.exceptions.length },
        { id: "references", label: "Unresolved references", count: orphans.data?.unresolved_references.length },
        { id: "duplicates", label: "Duplicates & revisions", count: (dups.data?.duplicate_external_ids.length ?? 0) + (dups.data?.revision_groups.length ?? 0) },
      ]} />

      {tab === "dimensions" && (
        <div className="space-y-4">
          <Card title="Scoring method"><p className="text-sm text-ink-2">{dq.data.scoring_method}</p></Card>
          <Card title="Pass rate by dimension and record type" bodyClass="p-0">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px]">
                <thead><tr><th className="th">Dimension</th>{RECORD_TYPES.map((r) => <th key={r} className="th text-right">{humanize(r)}</th>)}<th className="th text-right">All records</th></tr></thead>
                <tbody>
                  {dq.data.dimensions.map((d) => (
                    <tr key={d.dimension}>
                      <td className="td"><div className="font-medium">{dimensionLabel(d.dimension)}</div><div className="max-w-[300px] text-[11px] text-ink-3">{d.definition}</div></td>
                      {RECORD_TYPES.map((r) => {
                        const c = d.by_record_type[r];
                        return <td key={r} className="td text-right">{c ? <><span className={`font-medium ${pctTone(c.pct)}`}>{fmtPctValue(c.pct, 0)}</span><div className="text-[11px] text-ink-3">{c.passing}/{c.evaluated}</div></> : "—"}</td>;
                      })}
                      <td className="td text-right"><span className={`font-semibold ${pctTone(d.pct)}`}>{fmtPctValue(d.pct)}</span><div className="text-[11px] text-ink-3">{d.passing}/{d.evaluated}</div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          <div className="grid gap-4 xl:grid-cols-2">
            <Card title="Example exceptions by dimension" bodyClass="p-0">
              <div className="max-h-[420px] overflow-y-auto">
                {dq.data.dimensions.filter((d) => d.examples.length).map((d) => (
                  <div key={d.dimension} className="border-b border-line px-4 py-2.5">
                    <div className="mb-1 text-xs font-semibold text-ink">{dimensionLabel(d.dimension)}</div>
                    <ul className="space-y-0.5 text-xs text-ink-2">{d.examples.map((e, i) => <li key={i}><span className="mono text-ink">{e.record}</span> <span className="text-ink-3">({humanize(e.record_type)})</span> — {e.reason}</li>)}</ul>
                  </div>
                ))}
              </div>
            </Card>
            <Card title="Trend across assessment runs">{trend.data ? <QualityTrend points={trend.data} /> : <Loading />}</Card>
          </div>
        </div>
      )}

      {tab === "integration" && (integ.data ? (
        <div className="space-y-4">
          <div className="grid gap-4 xl:grid-cols-3">
            <Card title="Relationship reliability" className="xl:col-span-2" bodyClass="p-0">
              <p className="border-b border-line px-4 py-2 text-xs text-ink-2">{integ.data.matching_policy}</p>
              <table className="w-full"><thead><tr><th className="th">Link type</th><th className="th">Match method</th><th className="th text-right">Links</th><th className="th text-right">Confidence</th></tr></thead>
                <tbody>{integ.data.relationship_reliability.map((r) => (
                  <tr key={r.record_type + r.match_method}><td className="td">Activity ↔ {humanize(r.record_type)}</td><td className="td"><Pill tone={r.match_method === "EXTERNAL_REFERENCE" ? "risk" : "accent"}>{humanize(r.match_method)}</Pill></td><td className="td text-right">{r.count}</td><td className="td text-right">{r.confidence.toFixed(2)}</td></tr>))}
                </tbody></table>
            </Card>
            <Card title="Records by source system" bodyClass="p-0">
              <table className="w-full"><tbody>{Object.entries(integ.data.source_systems).sort((a, b) => b[1] - a[1]).map(([k, v]) => <tr key={k}><td className="td mono text-xs">{k}</td><td className="td text-right">{v}</td></tr>)}</tbody></table>
            </Card>
          </div>
          <Card title="Integration exception report" bodyClass="p-0">
            {integ.data.exceptions.length === 0 ? <EmptyState title="No integration exceptions" /> : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[900px]">
                  <thead><tr><th className="th">Exception</th><th className="th">Rule</th><th className="th">Severity</th><th className="th">Affected</th><th className="th">Source files</th></tr></thead>
                  <tbody>{integ.data.exceptions.map((e) => (
                    <tr key={e.rule_code + e.title}>
                      <td className="td"><Link className="link" to={`/findings/${e.finding_ids[0]}`}>{e.title}</Link></td>
                      <td className="td mono text-xs">{e.rule_code}</td><td className="td"><SeverityBadge value={e.severity} /></td>
                      <td className="td text-xs">{[...new Set(e.activities)].join(", ")}</td>
                      <td className="td text-[11px] text-ink-2">{e.sources.join("; ")}</td>
                    </tr>))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      ) : <Loading />)}

      {tab === "references" && (orphans.data ? (
        <Card title="References that could not be resolved to exactly one record" bodyClass="p-0">
          {orphans.data.unresolved_references.length === 0 ? <EmptyState title="Every declared reference resolved" /> : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px]">
                <thead><tr><th className="th">Declared by</th><th className="th">Field</th><th className="th">References</th><th className="th">Result</th><th className="th">Source</th></tr></thead>
                <tbody>{orphans.data.unresolved_references.map((u) => (
                  <tr key={u.id}><td className="td mono text-xs">{u.from_key} <span className="text-ink-3">({humanize(u.from_type)})</span></td><td className="td text-xs">{u.field_name}</td>
                    <td className="td text-xs">{humanize(u.to_type)} <span className="mono">"{u.to_value}"</span></td>
                    <td className="td"><Pill tone={u.reason === "AMBIGUOUS" ? "risk" : "blocked"}>{u.reason === "AMBIGUOUS" ? `Ambiguous (${u.candidates.length} candidates) — not linked` : "Not found"}</Pill></td>
                    <td className="td text-[11px] text-ink-2">{u.source ? `${u.source.source_filename} · ${u.source.locator} · ${u.source.source_system}` : "—"}</td></tr>))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      ) : <Loading />)}

      {tab === "duplicates" && (dups.data ? (
        <div className="space-y-4">
          <Card title="Duplicate external IDs" bodyClass="p-0">
            {dups.data.duplicate_external_ids.length === 0 ? <EmptyState title="No duplicate external IDs" /> : (
              <ul className="divide-y divide-line">{dups.data.duplicate_external_ids.map((d) => <li key={d.subject} className="px-4 py-2 text-sm"><Link className="link" to={`/findings/${d.finding_id}`}>{d.title}</Link></li>)}</ul>
            )}
          </Card>
          <Card title="Records received more than once for the same revision" bodyClass="p-0">
            {dups.data.revision_groups.length === 0 ? <EmptyState title="No duplicate or conflicting revisions" /> : (
              <div className="divide-y divide-line">{dups.data.revision_groups.map((g) => (
                <div key={g.record_type + g.external_id + g.revision} className="px-4 py-3">
                  <div className="mb-1 flex items-center gap-2 text-sm"><span className="mono font-medium">{g.external_id}</span> rev {g.revision} <Pill tone={g.kind === "CONFLICT" ? "risk" : "neutral"}>{g.kind === "CONFLICT" ? "Conflicting values" : "Identical copies"}</Pill></div>
                  <table className="w-full text-xs"><tbody>{g.versions.map((v) => (
                    <tr key={v.source_record_id}><td className="py-0.5 pr-3 mono">{v.source_system}</td><td className="py-0.5 pr-3">{v.filename} · {v.locator}</td><td className="py-0.5 pr-3">{humanize(v.apply_status)}</td><td className="py-0.5 mono text-ink-3">{v.payload_sha256}…</td></tr>))}
                  </tbody></table>
                </div>))}
              </div>
            )}
          </Card>
        </div>
      ) : <Loading />)}
    </div>
  );
}
