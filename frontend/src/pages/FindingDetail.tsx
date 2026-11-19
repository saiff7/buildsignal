import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { Bot, Lock } from "lucide-react";
import { api } from "../services/api";
import type { Evidence, Finding, Provenance, Readiness, ReviewAction } from "../types/api";
import { Card, Disclaimer, EffectBadge, ErrorState, KeyValue, Loading, PageHeader, Pill, ReadinessBadge, SeverityBadge, StatusBadge, useToast } from "../components/ui";
import { EvidenceTable } from "../components/evidence/Provenance";
import { ReviewPanel } from "../components/findings/ReviewPanel";
import { fmtDateTime, humanize } from "../utils/format";

interface Detail {
  finding: Finding;
  evidence: Evidence[];
  input_record_ids: string[];
  rule: { code: string; title: string; description: string; category: string; locked: boolean } | null;
  rule_version: { version: number; configuration: { enabled: boolean; severity: string; effect: string; params: Record<string, unknown> }; created_at: string; created_by: string } | null;
  activity: { id: number; activity_code: string; description: string; readiness_status: Readiness | null; provenance: Provenance | null } | null;
  review_history: ReviewAction[];
  allowed_transitions: string[];
  workflow_note: string;
}

interface Explanation {
  mode: "AI" | "TEMPLATE";
  reason?: string;
  model?: string;
  label: string;
  guardrail_problems: string[];
  explanation: { plain_language_explanation: string; why_rule_fired: string; missing_information: string[]; supporting_source_record_ids: number[]; suggested_follow_up: string[] };
}

export default function FindingDetail() {
  const { id } = useParams();
  const toast = useToast();
  const q = useQuery({ queryKey: ["finding", id], queryFn: () => api.get<Detail>(`/findings/${id}`) });
  const [exp, setExp] = useState<Explanation | null>(null);
  const explain = useMutation({ mutationFn: () => api.post<Explanation>("/ai/explain-finding", { finding_id: Number(id) }), onSuccess: setExp });
  if (q.error) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  if (!q.data) return <Loading />;
  const { finding: f, evidence, rule, rule_version: rv, activity } = q.data;

  return (
    <div className="space-y-4">
      {toast.node}
      <div className="text-xs text-ink-3"><Link to="/findings" className="hover:underline">Findings</Link> / #{f.id}</div>
      <PageHeader title={f.title}
        subtitle={<span className="flex flex-wrap items-center gap-2"><SeverityBadge value={f.severity} /> <EffectBadge value={f.classification_effect} /> <StatusBadge value={f.status} active={f.condition_active} /> <span className="mono text-xs">{f.rule_code} v{f.rule_version}</span></span>} />
      <Disclaimer compact />

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Card title="What was detected">
            <p className="text-sm text-ink">{f.description}</p>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <KeyValue items={[
                ["Activity", activity ? <Link className="link" to={`/activities/${activity.id}`}>{activity.activity_code} — {activity.description}</Link> : "Project-level finding"],
                ["Activity readiness", activity ? <ReadinessBadge value={activity.readiness_status} /> : "—"],
                ["Category", humanize(f.category)],
                ["Responsible company", f.responsible_company ?? "—"],
                ["Action owner", f.assigned_owner_name ?? "Unassigned"],
              ]} />
              <KeyValue items={[
                ["Detected", fmtDateTime(f.detection_timestamp)],
                ["Last detected", fmtDateTime(f.last_detected_at)],
                ["Condition", f.condition_active ? <span className="text-review">Present in latest source data</span> : <span className="text-ready">No longer detected</span>],
                ["Resolution recorded", fmtDateTime(f.resolution_timestamp)],
                ["Confidence", `${f.confidence.toFixed(2)} (deterministic rule; reflects relationship match reliability)`],
              ]} />
            </div>
          </Card>

          <Card title={`Source evidence (${evidence.length})`} bodyClass="p-0"
            actions={<span className="text-xs text-ink-3">Values are quoted exactly from the imported source files</span>}>
            <EvidenceTable evidence={evidence} />
            {q.data.input_record_ids.length > 0 && <div className="border-t border-line px-4 py-2 text-[11px] text-ink-3">Rule inputs: <span className="mono">{q.data.input_record_ids.join(", ")}</span></div>}
          </Card>

          <Card title="Plain-language explanation" actions={
            <button className="btn-secondary" onClick={() => explain.mutate()} disabled={explain.isPending}><Bot size={14} /> {explain.isPending ? "Generating…" : exp ? "Regenerate" : "Explain this finding"}</button>}>
            {!exp ? (
              <p className="text-sm text-ink-2">Optional. Uses the local Ollama model when available; otherwise a deterministic template is shown. The explanation never changes the finding, its severity or the classification.</p>
            ) : (
              <div className="space-y-3 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <Pill tone={exp.mode === "AI" ? "accent" : "neutral"}>{exp.mode === "AI" ? `AI summary · ${exp.model}` : "Template explanation"}</Pill>
                  <span className="text-xs text-ink-3">{exp.label}{exp.reason ? ` (${exp.reason})` : ""}</span>
                </div>
                <p>{exp.explanation.plain_language_explanation}</p>
                <p className="text-ink-2"><b className="text-ink">Why the rule fired:</b> {exp.explanation.why_rule_fired}</p>
                {exp.explanation.missing_information.length > 0 && <div><b>Missing information</b><ul className="ml-5 list-disc text-ink-2">{exp.explanation.missing_information.map((m) => <li key={m}>{m}</li>)}</ul></div>}
                {exp.explanation.suggested_follow_up.length > 0 && <div><b>Suggested administrative follow-up</b><ul className="ml-5 list-disc text-ink-2">{exp.explanation.suggested_follow_up.map((m) => <li key={m}>{m}</li>)}</ul></div>}
                <p className="text-xs text-ink-3">Cites source records: {exp.explanation.supporting_source_record_ids.join(", ") || "none"} — verify against the source evidence table above, which is authoritative.</p>
                {exp.guardrail_problems.length > 0 && <p className="text-xs text-review">AI output was rejected by guardrails: {exp.guardrail_problems.join("; ")}</p>}
              </div>
            )}
          </Card>

          <Card title="Review history" bodyClass="p-0">
            {q.data.review_history.length === 0 ? <p className="px-4 py-3 text-sm text-ink-3">No review actions yet.</p> : (
              <ul className="divide-y divide-line">
                {q.data.review_history.map((r) => (
                  <li key={r.id} className="px-4 py-2.5 text-sm">
                    <div className="flex flex-wrap items-center gap-2"><b>{r.reviewer_name ?? r.actor}</b><Pill tone={r.reviewer_id ? "accent" : "neutral"}>{humanize(r.action_type)}</Pill>
                      {r.from_status !== r.to_status && <span className="text-xs text-ink-3">{humanize(r.from_status)} → {humanize(r.to_status)}</span>}
                      {r.assigned_owner_name && <span className="text-xs">→ {r.assigned_owner_name}</span>}
                      <span className="ml-auto text-xs text-ink-3">{fmtDateTime(r.created_at)}</span></div>
                    {r.comment && <p className="mt-1 text-ink-2">{r.comment}</p>}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        <div className="space-y-4">
          <Card title="Review"><ReviewPanel finding={f} allowed={q.data.allowed_transitions} onDone={toast.show} />
            <p className="mt-3 text-[11px] text-ink-3">{q.data.workflow_note}</p></Card>
          <Card title="Triggering rule" actions={rule?.locked ? <span title="Locked safety rule: cannot be disabled or downgraded"><Lock size={14} className="text-ink-3" /></span> : undefined}>
            {rule ? (
              <div className="space-y-2 text-sm">
                <div className="font-medium">{rule.title}</div>
                <p className="text-ink-2">{rule.description}</p>
                {rv && <KeyValue items={[["Version", `v${rv.version} (${rv.created_by}, ${fmtDateTime(rv.created_at)})`], ["Severity", rv.configuration.severity], ["Effect", rv.configuration.effect], ["Parameters", Object.keys(rv.configuration.params).length ? <code className="mono">{JSON.stringify(rv.configuration.params)}</code> : "None"]]} />}
                <Link className="link text-xs" to={`/rules?rule=${rule.code}`}>View rule configuration</Link>
              </div>
            ) : <p className="text-sm text-ink-3">Rule definition not found.</p>}
          </Card>
        </div>
      </div>
    </div>
  );
}
