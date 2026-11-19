import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { Download } from "lucide-react";
import { api } from "../services/api";
import { Card, EmptyState, ErrorState, KeyValue, Loading, PageHeader, Pill } from "../components/ui";
import { fmtDateTime, humanize } from "../utils/format";

interface Detail {
  import: { id: number; original_filename: string; record_type: string; file_type: string; sha256: string; file_size: number; imported_at: string; import_status: string; imported_by: string; source_system: string; records_read: number; records_accepted: number; records_rejected: number; outcome_counts: Record<string, number>; batch_number: number | null };
  header_mapping: { mapped?: { source_header: string; canonical_field: string; method: string }[]; unmapped_headers?: string[] };
  batch: null | { batch_number: number; status: string; started_at: string; completed_at: string | null; error_summary: string | null };
  rejected_rows: { row_number: number; locator: string; field: string | null; code: string; message: string }[];
  records: { id: number; external_id: string; locator: string; revision: number; apply_status: string; payload_sha256: string; source_timestamp: string | null }[];
}

export default function ImportDetail() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["import", id], queryFn: () => api.get<Detail>(`/imports/${id}`) });
  if (q.error) return <ErrorState error={q.error} />;
  if (!q.data) return <Loading />;
  const { import: i, rejected_rows: rej, records } = q.data;
  return (
    <div className="space-y-4">
      <div className="text-xs text-ink-3"><Link to="/data-sources" className="hover:underline">Data sources</Link> / import #{i.id}</div>
      <PageHeader title={i.original_filename} subtitle={`${humanize(i.record_type)} from ${i.source_system}`} />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="File and batch">
          <KeyValue items={[
            ["Status", <Pill tone={i.import_status === "COMMITTED" ? "ready" : "blocked"}>{humanize(i.import_status)}</Pill>],
            ["SHA-256", <span className="mono break-all">{i.sha256}</span>], ["Type / size", `${i.file_type.toUpperCase()} · ${(i.file_size / 1024).toFixed(1)} KB`],
            ["Imported", `${fmtDateTime(i.imported_at)} by ${i.imported_by}`], ["Batch", i.batch_number ? `#${i.batch_number} (${q.data.batch?.status})` : "—"],
            ["Rows", `${i.records_read} read · ${i.records_accepted} accepted · ${i.records_rejected} rejected`],
            ["Outcomes", <div className="flex flex-wrap gap-1">{Object.entries(i.outcome_counts).map(([k, v]) => <Pill key={k}>{k} {v}</Pill>)}</div>],
          ]} />
        </Card>
        <Card title="Column mapping applied">
          <table className="w-full text-sm"><tbody>
            {(q.data.header_mapping.mapped ?? []).map((m) => <tr key={m.source_header}><td className="py-0.5">{m.source_header}</td><td className="text-ink-3">→</td><td className="mono">{m.canonical_field}</td><td>{m.method === "ALIAS" && <Pill tone="accent">alias</Pill>}</td></tr>)}
          </tbody></table>
        </Card>
      </div>
      <Card title={`Rejected rows (${rej.length})`} bodyClass="p-0" actions={rej.length > 0 && <button className="btn-secondary py-1 text-xs" onClick={() => api.download(`/imports/${i.id}/errors.csv`, `import_${i.id}_rejected_rows.csv`)}><Download size={12} /> CSV</button>}>
        {rej.length === 0 ? <EmptyState title="No rows were rejected" /> : (
          <table className="w-full"><thead><tr><th className="th">Locator</th><th className="th">Field</th><th className="th">Code</th><th className="th">Reason</th></tr></thead>
            <tbody>{rej.map((r, k) => <tr key={k}><td className="td mono text-xs">{r.locator}</td><td className="td text-xs">{r.field ?? "—"}</td><td className="td mono text-xs">{r.code}</td><td className="td text-sm">{r.message}</td></tr>)}</tbody></table>
        )}
      </Card>
      <Card title={`Stored source records (${records.length})`} bodyClass="p-0">
        <div className="max-h-[480px] overflow-auto">
          <table className="w-full"><thead><tr><th className="th">Source record</th><th className="th">External ID</th><th className="th">Locator</th><th className="th">Revision</th><th className="th">Apply status</th><th className="th">Source timestamp</th><th className="th">Payload hash</th></tr></thead>
            <tbody>{records.map((r) => (
              <tr key={r.id}><td className="td text-xs">#{r.id}</td><td className="td mono text-xs">{r.external_id}</td><td className="td mono text-xs">{r.locator}</td><td className="td text-xs">{r.revision}</td>
                <td className="td"><Pill tone={r.apply_status === "APPLIED" ? "ready" : r.apply_status === "CONFLICT" ? "risk" : "neutral"}>{humanize(r.apply_status)}</Pill></td>
                <td className="td text-xs">{fmtDateTime(r.source_timestamp)}</td><td className="td mono text-[11px]">{r.payload_sha256.slice(0, 16)}…</td></tr>))}
            </tbody></table>
        </div>
      </Card>
    </div>
  );
}
