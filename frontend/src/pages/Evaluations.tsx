import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Play, XCircle } from "lucide-react";
import { useApp } from "../app/AppContext";
import { api, ApiError } from "../services/api";
import { Card, EmptyState, Loading, PageHeader, Pill, Stat, useToast } from "../components/ui";
import { fmtDateTime, fmtPct } from "../utils/format";

interface Metrics {
  cases?: number; passed?: number; failed?: number; finding_level?: { precision: number | null; recall: number | null; f1: number | null; tp: number; fp: number; fn: number };
  per_rule?: Record<string, { tp: number; fp: number; fn: number; precision: number | null; recall: number | null }>;
  classification_accuracy?: number | null; classifications_evaluated?: number; false_clear_count?: number; false_positive_count?: number; false_negative_count?: number;
  evidence_coverage?: number | null; source_backed_evidence_coverage?: number | null; findings_generated?: number; referential_integrity_detection_recall?: number | null;
  critical_cases?: number; critical_passed?: number; reproducible_cases?: number; status?: string; reason?: string; [k: string]: unknown;
}
interface Run { id: number; evaluation_name: string; status: string; rule_version: string; dataset_version: string; total_cases: number; passed_cases: number; failed_cases: number; false_clear_count: number; metrics: Metrics; triggered_by: string; completed_at: string }
interface RunDetail extends Run { results: { id: string; name: string; category: string; critical: boolean; passed: boolean; error: string | null; missing?: [string, string][]; unexpected?: [string, string][]; classification_results?: { activity: string; expected: string; actual: string; correct: boolean; false_clear: boolean }[] }[] }

export default function Evaluations() {
  const { can } = useApp();
  const qc = useQueryClient();
  const toast = useToast();
  const hist = useQuery({ queryKey: ["evals"], queryFn: () => api.get<Run[]>("/evaluations/history") });
  const run = useMutation({
    mutationFn: () => api.post<Run[]>("/evaluations/run", { suite: "all" }),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ["evals"] }); toast.show(`Evaluation complete: ${r.map((x) => `${x.evaluation_name} ${x.passed_cases}/${x.total_cases}`).join(", ")}`); },
    onError: (e) => toast.show(e instanceof ApiError ? e.message : "Evaluation failed.", "blocked"),
  });
  const latest = (name: string) => hist.data?.find((r) => r.evaluation_name === name);
  const rules = latest("rule_engine_scenarios");
  const seed = latest("seed_ground_truth");
  const ai = latest("ai_field_note_extraction");
  const [selected, setSelected] = useState<number | null>(null);
  const detailId = selected ?? rules?.id ?? null;
  const detail = useQuery({ queryKey: ["eval", detailId], queryFn: () => api.get<RunDetail>(`/evaluations/${detailId}`), enabled: detailId !== null });

  return (
    <div className="space-y-4">
      {toast.node}
      <PageHeader title="Evaluations" subtitle="Reproducible comparison of rule-engine output against hand-written ground truth. AI evaluation is reported separately and never mixed with deterministic results."
        actions={can("evaluations.run") ? <button className="btn-primary" disabled={run.isPending} onClick={() => run.mutate()}><Play size={14} /> {run.isPending ? "Running…" : "Run rule evaluations"}</button>
          : <span className="text-xs text-ink-3">Running evaluations requires an analyst or Project Manager role.</span>} />
      {hist.isLoading ? <Loading /> : !rules ? (
        <Card><EmptyState title="No evaluation has been run yet">Run <code>make evaluate</code> or use the button above.</EmptyState></Card>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
            <Stat label="Scenarios" value={`${rules.passed_cases}/${rules.total_cases}`} hint="passed" tone={rules.failed_cases ? "blocked" : "ready"} />
            <Stat label="Critical scenarios" value={`${rules.metrics.critical_passed}/${rules.metrics.critical_cases}`} hint="target 100%" />
            <Stat label="False clears" value={rules.false_clear_count} hint="target 0" tone={rules.false_clear_count ? "blocked" : "ready"} />
            <Stat label="Finding precision" value={fmtPct(rules.metrics.finding_level?.precision ?? null)} />
            <Stat label="Finding recall" value={fmtPct(rules.metrics.finding_level?.recall ?? null)} />
            <Stat label="Finding F1" value={fmtPct(rules.metrics.finding_level?.f1 ?? null)} />
            <Stat label="Classification accuracy" value={fmtPct(rules.metrics.classification_accuracy ?? null)} hint={`${rules.metrics.classifications_evaluated} activities`} />
            <Stat label="Evidence coverage" value={fmtPct(rules.metrics.evidence_coverage ?? null)} hint={`${rules.metrics.findings_generated} findings`} />
          </div>
          <div className="grid gap-4 xl:grid-cols-3">
            <Card title="Rule-engine suite">
              <KV m={[["Dataset", rules.dataset_version], ["Rule set", rules.rule_version], ["Completed", fmtDateTime(rules.completed_at)], ["Run by", rules.triggered_by],
                ["False positives / negatives", `${rules.metrics.false_positive_count} / ${rules.metrics.false_negative_count}`],
                ["Source-backed evidence", fmtPct(rules.metrics.source_backed_evidence_coverage ?? null)],
                ["Referential-integrity recall", fmtPct(rules.metrics.referential_integrity_detection_recall ?? null)],
                ["Reproducible", `${rules.metrics.reproducible_cases}/${rules.metrics.cases}`]]} />
            </Card>
            <Card title="Seed dataset vs ground_truth.json">
              {seed ? <KV m={[["Result", seed.passed_cases === seed.total_cases ? "Exact match" : "Mismatch"], ["Dataset", seed.dataset_version],
                ["Classification accuracy", fmtPct(seed.metrics.classification_accuracy ?? null)], ["Finding F1", fmtPct(seed.metrics.finding_level?.f1 ?? null)],
                ["False clears", String(seed.false_clear_count)], ["Completed", fmtDateTime(seed.completed_at)]]} /> : <p className="text-sm text-ink-3">Not run.</p>}
            </Card>
            <Card title="AI field-note extraction (separate)">
              {!ai ? <><Pill>NOT RUN</Pill><p className="mt-2 text-sm text-ink-2">No AI evaluation has been recorded. Run <code>make evaluate-ai</code> with a local Ollama model. Core results above do not depend on AI.</p></>
                : ai.status !== "COMPLETED" ? <><Pill>{ai.status.replace("_", " ")}</Pill><p className="mt-2 text-sm text-ink-2">{String(ai.metrics.reason ?? "")}</p></>
                  : <KV m={[["Model", String(ai.metrics.model)], ["Cases", `${ai.passed_cases}/${ai.total_cases} fully correct`], ["Activity codes", fmtPct(ai.metrics.activity_code_accuracy as number)],
                    ["Issue category", fmtPct(ai.metrics.issue_category_accuracy as number)], ["Dates", fmtPct(ai.metrics.date_accuracy as number)],
                    ["Exact quote validity", fmtPct(ai.metrics.exact_quote_validity as number)], ["Unsupported claim rate", fmtPct(ai.metrics.unsupported_claim_rate as number)],
                    ["Human acceptance", ai.metrics.human_acceptance_rate == null ? "No reviews yet" : fmtPct(ai.metrics.human_acceptance_rate as number)],
                    ["Caveat", String(ai.metrics.caveat)]]} />}
            </Card>
          </div>
          {detail.data && (
            <Card title={`Case results — ${detail.data.evaluation_name} (run #${detail.data.id})`} bodyClass="p-0">
              <div className="max-h-[560px] overflow-auto">
                <table className="w-full min-w-[900px]">
                  <thead className="sticky top-0"><tr><th className="th">Case</th><th className="th">Category</th><th className="th">Result</th><th className="th">Classification (expected → actual)</th><th className="th">Differences</th></tr></thead>
                  <tbody>
                    {detail.data.results.map((r) => (
                      <tr key={r.id}>
                        <td className="td"><span className="mono text-xs">{r.id}</span> {r.critical && <Pill tone="blocked">critical</Pill>}<div className="text-xs text-ink-2">{r.name}</div></td>
                        <td className="td text-xs">{r.category}</td>
                        <td className="td">{r.passed ? <span className="inline-flex items-center gap-1 text-xs font-medium text-ready"><CheckCircle2 size={14} /> Pass</span> : <span className="inline-flex items-center gap-1 text-xs font-medium text-blocked"><XCircle size={14} /> Fail</span>}</td>
                        <td className="td text-xs">{(r.classification_results ?? []).slice(0, 3).map((c) => <div key={c.activity} className={c.correct ? "" : "text-blocked"}>{c.activity}: {c.expected ?? "not assessed"} → {c.actual ?? "not assessed"}</div>)}
                          {(r.classification_results ?? []).length > 3 && <div className="text-ink-3">+{(r.classification_results ?? []).length - 3} more activities</div>}</td>
                        <td className="td text-xs">{r.error ?? ([...(r.missing ?? []).map((m) => `missing ${m.join(":")}`), ...(r.unexpected ?? []).map((m) => `unexpected ${m.join(":")}`)].join("; ") || "—")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
          <Card title="Evaluation history" bodyClass="p-0">
            <table className="w-full">
              <thead><tr><th className="th">Run</th><th className="th">Suite</th><th className="th">Status</th><th className="th">Passed</th><th className="th">False clears</th><th className="th">Dataset</th><th className="th">Completed</th></tr></thead>
              <tbody>{hist.data!.map((r) => (
                <tr key={r.id} onClick={() => r.status === "COMPLETED" && setSelected(r.id)} className={`cursor-pointer ${detailId === r.id ? "bg-accent-soft" : "hover:bg-surface-2"}`}>
                  <td className="td text-xs">#{r.id}</td><td className="td mono text-xs">{r.evaluation_name}</td><td className="td"><Pill tone={r.status === "COMPLETED" ? "ready" : "neutral"}>{r.status.replace("_", " ")}</Pill></td>
                  <td className="td text-xs">{r.passed_cases}/{r.total_cases}</td><td className="td text-xs">{r.false_clear_count}</td><td className="td mono text-xs">{r.dataset_version}</td><td className="td text-xs">{fmtDateTime(r.completed_at)}</td></tr>))}
              </tbody>
            </table>
          </Card>
        </>
      )}
    </div>
  );
}

function KV({ m }: { m: [string, string][] }) {
  return <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">{m.map(([k, v]) => <div key={k} className="contents"><dt className="text-ink-3">{k}</dt><dd className="break-words">{v}</dd></div>)}</dl>;
}
