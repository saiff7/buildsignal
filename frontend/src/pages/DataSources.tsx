import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { AlertTriangle, Bot, CheckCircle2, Download, FileUp, ShieldAlert } from "lucide-react";
import { useApp } from "../app/AppContext";
import { api, ApiError, qs } from "../services/api";
import type { Page } from "../types/api";
import { Card, EmptyState, ErrorState, Field, Loading, PageHeader, Pagination, Pill, Tabs, useToast } from "../components/ui";
import { fmtDateTime, humanize, shortHash } from "../utils/format";

interface Spec { record_type: string; label: string; description: string; key_fields: string[]; default_source_system: string;
  fields: { canonical_field: string; header: string; aliases: string[]; type: string; required: boolean; enum: string | null; description: string; example: string }[] }
interface Specs { max_upload_mb: number; accepted_types: string[]; categories: Spec[] }
interface PreviewError { row_number: number; locator: string; field: string | null; code: string; message: string; value_preview: string | null }
interface Preview {
  preview_token: string; record_type: string; filename: string; file_type: string; sha256: string; file_size: number; source_system: string;
  already_imported: boolean; existing_import_id: number | null; file_errors: string[]; counts: Record<string, number>; records_read: number; can_commit: boolean;
  header_mapping: { mapped: { source_header: string; canonical_field: string; method: string }[]; unmapped_headers: string[]; missing_required_fields: string[] };
  rows: { row_number: number; locator: string; key: string | null; outcome: string; revision: number; errors: PreviewError[] }[];
  errors: PreviewError[];
}
interface ImportRow { id: number; original_filename: string; record_type: string; source_system: string; import_status: string; imported_at: string; imported_by: string;
  records_read: number; records_accepted: number; records_rejected: number; sha256: string; outcome_counts: Record<string, number>; batch_number: number | null }

const OUTCOME_TONE: Record<string, "neutral" | "accent" | "ready" | "risk" | "blocked"> = { NEW: "ready", UPDATE: "accent", UNCHANGED: "neutral", CONFLICT: "risk", STALE: "neutral", REJECTED: "blocked" };
const OUTCOME_TIP: Record<string, string> = {
  NEW: "No prior record with this identifier: will be created.", UPDATE: "Higher source revision: will update the record; the previous version is kept.",
  UNCHANGED: "Identical content for this revision already stored.", CONFLICT: "Same revision with different values: stored for provenance but NOT applied; raises a finding.",
  STALE: "Lower revision than the applied record: stored but NOT applied.", REJECTED: "Failed validation: not imported.",
};

export default function DataSources() {
  const [tab, setTab] = useState<"import" | "history" | "mapping" | "notes">("import");
  return (
    <div className="space-y-4">
      <PageHeader title="Data sources" subtitle="Bring exported records from different systems into one canonical model. Files are validated, previewed, and only then committed — never silently overwritten." />
      <div role="note" className="flex items-start gap-2 rounded-md border border-risk/30 bg-risk-bg px-4 py-2.5 text-[13px] text-ink">
        <ShieldAlert size={16} className="mt-0.5 shrink-0 text-risk" /> Demo environment with synthetic data. Do not upload real project information without organizational approval.
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "import", label: "Import a file" }, { id: "history", label: "Import history" }, { id: "mapping", label: "Templates & field mapping" }, { id: "notes", label: "Field notes (AI-assisted)" }]} />
      {tab === "import" && <ImportWizard />}
      {tab === "history" && <History />}
      {tab === "mapping" && <Mapping />}
      {tab === "notes" && <FieldNotes />}
    </div>
  );
}

function ImportWizard() {
  const { projectId, projects, can, user } = useApp();
  const qc = useQueryClient();
  const toast = useToast();
  const specs = useQuery({ queryKey: ["specs"], queryFn: () => api.get<Specs>("/imports/specs") });
  const [recordType, setRecordType] = useState("rfis");
  const [sourceSystem, setSourceSystem] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [result, setResult] = useState<{ import: ImportRow; idempotent: boolean; message: string; counts: Record<string, number> } | null>(null);
  const previewM = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("record_type", recordType);
      if (sourceSystem) fd.append("source_system", sourceSystem);
      fd.append("file", file!);
      return api.upload<Preview>(`/projects/${projectId}/imports/preview`, fd);
    },
    onSuccess: (p) => { setPreview(p); setResult(null); },
    onError: (e) => toast.show(e instanceof ApiError ? e.message : "Preview failed.", "blocked"),
  });
  const commitM = useMutation({
    mutationFn: () => api.post<{ import: ImportRow; idempotent: boolean; message: string; counts: Record<string, number> }>(`/projects/${projectId}/imports/commit`, { preview_token: preview!.preview_token }),
    onSuccess: (r) => { setResult(r); setPreview(null); qc.invalidateQueries(); toast.show(r.message); },
    onError: (e) => toast.show(e instanceof ApiError ? e.message : "Commit failed.", "blocked"),
  });
  const spec = specs.data?.categories.find((c) => c.record_type === recordType);
  const project = projects.find((p) => p.id === projectId);
  const allowed = can("imports.commit");

  return (
    <div className="grid gap-4 xl:grid-cols-3">
      {toast.node}
      <Card title="1 · Select file">
        {!allowed && <p className="mb-3 rounded border border-line bg-surface-2 px-2.5 py-2 text-xs text-ink-2">{user ? `${user.role_label} cannot import data.` : "Select a simulated user"} — imports require a Project Engineer, Assistant Superintendent, Project Manager or Business Systems Analyst.</p>}
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (file) previewM.mutate(); }}>
          <Field label="Project"><div className="text-sm font-medium">{project?.project_code} · {project?.name}</div></Field>
          <Field label="Data category" htmlFor="imp-type">
            <select id="imp-type" className="input" value={recordType} onChange={(e) => { setRecordType(e.target.value); setPreview(null); }}>
              {specs.data?.categories.map((c) => <option key={c.record_type} value={c.record_type}>{c.label}</option>)}
            </select>
          </Field>
          <Field label="Source system (optional)" htmlFor="imp-sys" hint={`Defaults to ${spec?.default_source_system ?? "the category default"}. Letters, digits, underscores.`}>
            <input id="imp-sys" className="input" placeholder={spec?.default_source_system} value={sourceSystem} onChange={(e) => setSourceSystem(e.target.value.toUpperCase())} />
          </Field>
          <Field label="File (CSV, JSON or XLSX)" htmlFor="imp-file" hint={`Maximum ${specs.data?.max_upload_mb ?? 10} MB. Files are never executed; formulas are not evaluated.`}>
            <input id="imp-file" type="file" accept=".csv,.json,.xlsx" className="block w-full text-sm file:mr-3 file:rounded-md file:border file:border-line-strong file:bg-surface file:px-3 file:py-1.5 file:text-sm"
              onChange={(e) => { setFile(e.target.files?.[0] ?? null); setPreview(null); }} />
          </Field>
          <div className="flex gap-2">
            <button type="submit" className="btn-primary" disabled={!file || !allowed || previewM.isPending}><FileUp size={14} /> {previewM.isPending ? "Validating…" : "Validate & preview"}</button>
            <button type="button" className="btn-secondary" onClick={() => api.download(`/imports/templates/${recordType}`, `buildsignal_${recordType}_template.csv`)}><Download size={14} /> Template</button>
          </div>
        </form>
      </Card>

      <Card title="2 · Preview" className="xl:col-span-2" bodyClass="p-0">
        {result ? (
          <div className="p-4 text-sm">
            <div className="flex items-center gap-2 font-medium text-ready"><CheckCircle2 size={16} /> {result.message}</div>
            <div className="mt-2 flex flex-wrap gap-1.5">{Object.entries(result.counts).map(([k, v]) => <Pill key={k} tone={OUTCOME_TONE[k]}>{k} {v}</Pill>)}</div>
            <Link className="link mt-3 inline-block" to={`/data-sources/imports/${result.import.id}`}>View import #{result.import.id} and its provenance</Link>
          </div>
        ) : !preview ? <EmptyState title="Nothing previewed yet" icon={<FileUp size={22} />}>Choose a category and file. Nothing is written until you confirm the import.</EmptyState> : (
          <div>
            <div className="space-y-2 border-b border-line p-4 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <b>{preview.filename}</b><Pill>{preview.file_type.toUpperCase()}</Pill><Pill>{preview.source_system}</Pill>
                <span className="text-xs text-ink-3">{(preview.file_size / 1024).toFixed(1)} KB · SHA-256 <span className="mono">{shortHash(preview.sha256, 16)}</span></span>
              </div>
              {preview.already_imported && <div className="flex items-center gap-2 rounded border border-accent/30 bg-accent-soft px-2.5 py-1.5 text-xs text-accent">This exact file (same SHA-256) was already imported as #{preview.existing_import_id}. Committing again changes nothing.</div>}
              {preview.file_errors.map((e) => <div key={e} className="flex items-center gap-2 rounded border border-blocked/30 bg-blocked-bg px-2.5 py-1.5 text-xs text-blocked"><AlertTriangle size={14} /> {e}</div>)}
              <div className="flex flex-wrap gap-1.5">{Object.entries(preview.counts).map(([k, v]) => <span key={k} title={OUTCOME_TIP[k]}><Pill tone={OUTCOME_TONE[k]}>{k} {v}</Pill></span>)}</div>
            </div>
            <div className="grid gap-4 border-b border-line p-4 md:grid-cols-2">
              <div>
                <div className="mb-1 text-xs font-semibold text-ink-2 uppercase">Column mapping</div>
                <table className="w-full text-xs"><tbody>
                  {preview.header_mapping.mapped.map((m) => <tr key={m.source_header}><td className="py-0.5 pr-2">{m.source_header}</td><td className="py-0.5 pr-2 text-ink-3">→</td><td className="py-0.5 mono">{m.canonical_field}</td><td className="py-0.5">{m.method === "ALIAS" && <Pill tone="accent">alias</Pill>}</td></tr>)}
                </tbody></table>
                {preview.header_mapping.unmapped_headers.length > 0 && <p className="mt-1 text-[11px] text-ink-3">Ignored (no mapping): {preview.header_mapping.unmapped_headers.join(", ")}</p>}
              </div>
              <div>
                <div className="mb-1 text-xs font-semibold text-ink-2 uppercase">Rejected rows ({preview.errors.length} issues)</div>
                {preview.errors.length === 0 ? <p className="text-xs text-ready">No validation errors.</p> : (
                  <ul className="max-h-48 space-y-1 overflow-y-auto text-xs">
                    {preview.errors.map((e, i) => <li key={i}><span className="mono text-ink-3">{e.locator}</span> {e.message}{e.value_preview && <span className="text-ink-3"> (value: <code>{e.value_preview}</code>)</span>}</li>)}
                  </ul>
                )}
              </div>
            </div>
            <div className="max-h-72 overflow-auto">
              <table className="w-full"><thead><tr><th className="th">Row</th><th className="th">Identifier</th><th className="th">Revision</th><th className="th">Outcome</th></tr></thead>
                <tbody>{preview.rows.map((r) => (
                  <tr key={r.locator}><td className="td mono text-xs">{r.locator}</td><td className="td mono text-xs">{r.key ?? "—"}</td><td className="td text-xs">{r.revision}</td>
                    <td className="td"><span title={OUTCOME_TIP[r.outcome]}><Pill tone={OUTCOME_TONE[r.outcome]}>{r.outcome}</Pill></span></td></tr>))}
                </tbody></table>
            </div>
            <div className="flex items-center justify-between gap-3 border-t border-line p-3">
              <span className="text-xs text-ink-2">Committing stores every accepted row with provenance, re-resolves relationships and recalculates readiness.</span>
              <div className="flex gap-2">
                <button className="btn-ghost" onClick={() => setPreview(null)}>Cancel</button>
                <button className="btn-primary" disabled={!preview.can_commit || commitM.isPending} onClick={() => commitM.mutate()}>{commitM.isPending ? "Importing…" : "Confirm import"}</button>
              </div>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}

function History() {
  const { projectId } = useApp();
  const [page, setPage] = useState(1);
  const q = useQuery({ queryKey: ["imports", projectId, page], queryFn: () => api.get<Page<ImportRow>>(`/projects/${projectId}/imports${qs({ page, page_size: 20 })}`), enabled: projectId !== null });
  if (q.error) return <ErrorState error={q.error} />;
  if (!q.data) return <Loading />;
  return (
    <Card bodyClass="p-0">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[1000px]">
          <thead><tr><th className="th">#</th><th className="th">File</th><th className="th">Category</th><th className="th">Status</th><th className="th">Read</th><th className="th">Accepted</th><th className="th">Rejected</th><th className="th">Outcomes</th><th className="th">SHA-256</th><th className="th">Imported</th></tr></thead>
          <tbody>
            {q.data.items.map((i) => (
              <tr key={i.id} className="hover:bg-surface-2">
                <td className="td text-xs">{i.id}</td>
                <td className="td"><Link className="link" to={`/data-sources/imports/${i.id}`}>{i.original_filename}</Link><div className="text-[11px] text-ink-3">{i.source_system} · by {i.imported_by}</div></td>
                <td className="td text-xs">{humanize(i.record_type)}</td>
                <td className="td"><Pill tone={i.import_status === "COMMITTED" ? "ready" : "blocked"}>{humanize(i.import_status)}</Pill></td>
                <td className="td">{i.records_read}</td><td className="td">{i.records_accepted}</td><td className="td">{i.records_rejected}</td>
                <td className="td"><div className="flex flex-wrap gap-1">{Object.entries(i.outcome_counts).filter(([, v]) => v).map(([k, v]) => <Pill key={k} tone={OUTCOME_TONE[k]}>{k} {v}</Pill>)}</div></td>
                <td className="td mono text-[11px]" title={i.sha256}>{shortHash(i.sha256)}</td>
                <td className="td text-xs whitespace-nowrap">{fmtDateTime(i.imported_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pagination page={q.data.page} pageSize={q.data.page_size} total={q.data.total} onPage={setPage} />
    </Card>
  );
}

function Mapping() {
  const specs = useQuery({ queryKey: ["specs"], queryFn: () => api.get<Specs>("/imports/specs") });
  if (!specs.data) return <Loading />;
  return (
    <div className="space-y-4">
      <Card bodyClass="p-4 text-sm text-ink-2">
        Every source column maps to exactly one canonical field. Documented aliases are listed below; there is no fuzzy header matching. Relationships are matched by exact identifier, then a documented project mapping, then an exact external reference — and never connected when more than one candidate matches.
      </Card>
      {specs.data.categories.map((c) => (
        <Card key={c.record_type} title={c.label} bodyClass="p-0"
          actions={<button className="btn-secondary py-1 text-xs" onClick={() => api.download(`/imports/templates/${c.record_type}`, `buildsignal_${c.record_type}_template.csv`)}><Download size={12} /> CSV template</button>}>
          <div className="border-b border-line px-4 py-2 text-xs text-ink-2">{c.description} Key: <span className="mono">{c.key_fields.join(" + ")}</span> · default source system <span className="mono">{c.default_source_system}</span></div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[800px]">
              <thead><tr><th className="th">Source header</th><th className="th">Accepted aliases</th><th className="th">Canonical field</th><th className="th">Type</th><th className="th">Required</th><th className="th">Example</th></tr></thead>
              <tbody>{c.fields.map((f) => (
                <tr key={f.canonical_field}><td className="td font-medium">{f.header}</td><td className="td text-xs text-ink-2">{f.aliases.join(", ") || "—"}</td><td className="td mono">{f.canonical_field}</td>
                  <td className="td text-xs">{f.type}{f.enum ? ` (${f.enum})` : ""}</td><td className="td">{f.required ? <Pill tone="accent">Required</Pill> : ""}</td><td className="td mono text-xs">{f.example}</td></tr>))}
              </tbody>
            </table>
          </div>
        </Card>
      ))}
    </div>
  );
}

interface Extraction { id: number; note_text: string; model: string; status: string; created_at: string; reviewer: string | null; review_comment: string | null;
  extraction: null | { referenced_activity_codes: string[]; referenced_trade: string | null; issue_category: string; mentioned_materials: string[]; mentioned_dates: { text: string; iso_date: string | null }[]; mentioned_owners: string[]; supporting_quotes: string[]; uncertain_fields: string[]; confidence: number };
  validation: { valid_quotes?: string[]; invalid_quotes?: string[]; manual_review_reasons?: string[]; possible_prompt_injection?: boolean; unsupported_claim_count?: number } }

function FieldNotes() {
  const { projectId, can } = useApp();
  const qc = useQueryClient();
  const toast = useToast();
  const [note, setNote] = useState("");
  const status = useQuery({ queryKey: ["ai-status"], queryFn: () => api.get<{ available: boolean; model?: string; detail?: string }>("/ai/status") });
  const list = useQuery({ queryKey: ["extractions", projectId], queryFn: () => api.get<Extraction[]>(`/projects/${projectId}/ai/extractions`), enabled: projectId !== null });
  const run = useMutation({
    mutationFn: () => api.post("/ai/extract-note", { project_id: projectId, note }),
    onSuccess: () => { setNote(""); qc.invalidateQueries({ queryKey: ["extractions"] }); toast.show("Extraction stored as UNVERIFIED pending human review."); },
    onError: (e) => toast.show(e instanceof ApiError ? e.message : "Extraction failed.", "blocked"),
  });
  const review = useMutation({
    mutationFn: ({ id, decision }: { id: number; decision: string }) => api.post(`/ai/extractions/${id}/review`, { decision }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["extractions"] }),
    onError: (e) => toast.show(e instanceof ApiError ? e.message : "Review failed.", "blocked"),
  });
  return (
    <div className="grid gap-4 xl:grid-cols-3">
      {toast.node}
      <Card title="Extract from a field note">
        <div className="mb-3 flex items-center gap-2 text-xs">
          <span className={`h-2 w-2 rounded-full ${status.data?.available ? "bg-ready" : "bg-line-strong"}`} />
          {status.data?.available ? `Local model ready (${status.data.model})` : status.data?.detail ?? "Checking local model…"}
        </div>
        <p className="mb-3 text-xs text-ink-2">The note is treated as untrusted data. Output is an <b>unverified candidate</b>: quotes must match the note exactly, activity codes must exist, and dates are checked. It never creates findings or changes classifications.</p>
        <Field label="Coordination note (fictional)" htmlFor="note">
          <textarea id="note" className="input min-h-[140px]" maxLength={6000} value={note} onChange={(e) => setNote(e.target.value)}
            placeholder="e.g. Supplier now says AHU-4A/4B ships 11/25/2026; Jamal Reyes to confirm impact on ACT-104." />
        </Field>
        <button className="btn-primary mt-3" disabled={!status.data?.available || note.trim().length < 3 || run.isPending || !can("ai.use")} onClick={() => run.mutate()}>
          <Bot size={14} /> {run.isPending ? "Running locally…" : "Extract candidate information"}
        </button>
        {!status.data?.available && <p className="mt-2 text-xs text-ink-3">AI is optional. Every other feature works without it.</p>}
      </Card>
      <Card title="Extractions awaiting or after human review" className="xl:col-span-2" bodyClass="p-0">
        {!list.data ? <Loading /> : list.data.length === 0 ? <EmptyState title="No extractions yet" /> : (
          <ul className="divide-y divide-line">
            {list.data.map((x) => (
              <li key={x.id} className="space-y-2 p-4 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <Pill tone={x.status === "ACCEPTED" ? "ready" : x.status === "REJECTED" ? "blocked" : x.status === "NEEDS_MANUAL_REVIEW" ? "risk" : "accent"}>{humanize(x.status)}</Pill>
                  <span className="text-xs text-ink-3">#{x.id} · {x.model} · {fmtDateTime(x.created_at)}</span>
                  {x.validation.possible_prompt_injection && <Pill tone="blocked">Instruction-like text treated as data</Pill>}
                </div>
                <blockquote className="border-l-2 border-line-strong pl-3 text-ink-2">{x.note_text}</blockquote>
                {x.extraction && (
                  <div className="grid gap-x-6 gap-y-1 text-xs md:grid-cols-2">
                    <div>Activities: <b>{x.extraction.referenced_activity_codes.join(", ") || "—"}</b></div>
                    <div>Category: <b>{humanize(x.extraction.issue_category)}</b> · trade {x.extraction.referenced_trade ?? "—"}</div>
                    <div>Materials: {x.extraction.mentioned_materials.join(", ") || "—"}</div>
                    <div>Dates: {x.extraction.mentioned_dates.map((d) => `${d.text}${d.iso_date ? ` → ${d.iso_date}` : ""}`).join(", ") || "—"}</div>
                    <div>Owners: {x.extraction.mentioned_owners.join(", ") || "—"}</div>
                    <div>Model confidence: {x.extraction.confidence.toFixed(2)}</div>
                    <div className="md:col-span-2">Verified quotes: {(x.validation.valid_quotes ?? []).map((q) => <q key={q} className="mr-2 italic">{q}</q>)}{!(x.validation.valid_quotes ?? []).length && "none"}</div>
                  </div>
                )}
                {(x.validation.manual_review_reasons ?? []).length > 0 && <div className="text-xs text-review">Manual review needed: {x.validation.manual_review_reasons!.join("; ")}</div>}
                {x.status === "UNVERIFIED" || x.status === "NEEDS_MANUAL_REVIEW" ? (
                  can("ai.review") ? (
                    <div className="flex gap-2">
                      <button className="btn-secondary py-1 text-xs" onClick={() => review.mutate({ id: x.id, decision: "ACCEPTED" })}>Accept as reference</button>
                      <button className="btn-danger py-1 text-xs" onClick={() => review.mutate({ id: x.id, decision: "REJECTED" })}>Reject</button>
                    </div>
                  ) : <p className="text-xs text-ink-3">Review requires a Project Engineer, superintendent or Project Manager.</p>
                ) : <p className="text-xs text-ink-3">Reviewed by {x.reviewer}</p>}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
