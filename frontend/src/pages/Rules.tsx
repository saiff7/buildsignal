import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { Lock } from "lucide-react";
import { useApp } from "../app/AppContext";
import { api, ApiError } from "../services/api";
import { Card, EffectBadge, ErrorState, Field, Loading, PageHeader, Pill, SeverityBadge, Tabs, useToast } from "../components/ui";
import { fmtDateTime, humanize } from "../utils/format";
import type { Effect, Severity } from "../types/api";

interface Rule { code: string; category: string; title: string; description: string; locked: boolean; phase: string; scope: string; default_severity: Severity; default_effect: Effect;
  default_params: Record<string, unknown>; param_choices: Record<string, string[]>; version: number; enabled: boolean; severity: Severity; effect: Effect; params: Record<string, unknown>; active_findings: number }
interface RuleDetail extends Rule { versions: { version: number; configuration: { enabled: boolean; severity: string; effect: string; params: Record<string, unknown> }; created_at: string; created_by: string; change_reason: string | null }[] }
interface Profile { trade_type: string; requires_submittal: boolean; requires_material: boolean; requires_inspection: boolean; requires_owner: boolean; requires_trade_partner: boolean; requires_work_area: boolean; notes: string | null; version: number; updated_by: string }

export default function Rules() {
  const [tab, setTab] = useState<"rules" | "profiles">("rules");
  const q = useQuery({ queryKey: ["rules"], queryFn: () => api.get<{ precedence: string; rules: Rule[]; classification_statuses: Record<string, string> }>("/rules") });
  return (
    <div className="space-y-4">
      <PageHeader title="Rules & configuration" subtitle="Deterministic, versioned rules decide every finding and classification. Each configuration change creates a new immutable version, is audited, and triggers recalculation." />
      {q.data && (
        <Card title="Classification precedence">
          <p className="text-sm text-ink">{q.data.precedence}</p>
          <dl className="mt-3 grid gap-2 text-sm md:grid-cols-4">
            {Object.entries(q.data.classification_statuses).map(([k, v]) => <div key={k} className="rounded border border-line bg-surface-2 p-2"><dt className="mono text-xs font-semibold">{k}</dt><dd className="text-xs text-ink-2">{v}</dd></div>)}
          </dl>
        </Card>
      )}
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "rules", label: "Rule catalogue", count: q.data?.rules.length }, { id: "profiles", label: "Requirement profiles" }]} />
      {q.error ? <ErrorState error={q.error} /> : !q.data ? <Loading /> : tab === "rules" ? <Catalogue rules={q.data.rules} /> : <Profiles />}
    </div>
  );
}

function Catalogue({ rules }: { rules: Rule[] }) {
  const [params, setParams] = useSearchParams();
  const selected = params.get("rule") ?? rules[0]?.code;
  const [cat, setCat] = useState("");
  const shown = useMemo(() => rules.filter((r) => !cat || r.category === cat), [rules, cat]);
  const cats = [...new Set(rules.map((r) => r.category))];
  return (
    <div className="grid gap-4 xl:grid-cols-5">
      <Card className="xl:col-span-3" bodyClass="p-0" actions={
        <select aria-label="Filter category" className="input w-auto py-1 text-xs" value={cat} onChange={(e) => setCat(e.target.value)}>
          <option value="">All categories</option>{cats.map((c) => <option key={c} value={c}>{humanize(c)}</option>)}
        </select>} title={`${shown.length} rules`}>
        <div className="max-h-[720px] overflow-y-auto">
          <table className="w-full">
            <thead className="sticky top-0"><tr><th className="th">Rule</th><th className="th">Category</th><th className="th">Severity</th><th className="th">Effect</th><th className="th">Version</th><th className="th text-right">Active</th></tr></thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.code} onClick={() => setParams({ rule: r.code }, { replace: true })} className={`cursor-pointer ${selected === r.code ? "bg-accent-soft" : "hover:bg-surface-2"}`}>
                  <td className="td"><div className="flex items-center gap-1 mono text-xs font-medium">{r.locked && <Lock size={11} className="text-ink-3" aria-label="Locked" />}{r.code}</div><div className="text-xs text-ink-2">{r.title}</div></td>
                  <td className="td text-xs">{humanize(r.category)}</td><td className="td"><SeverityBadge value={r.severity} /></td>
                  <td className="td">{r.enabled ? <EffectBadge value={r.effect} /> : <Pill>Disabled</Pill>}</td><td className="td text-xs">v{r.version}</td><td className="td text-right">{r.active_findings}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <div className="xl:col-span-2">{selected && <RuleEditor code={selected} />}</div>
    </div>
  );
}

function RuleEditor({ code }: { code: string }) {
  const { can, user } = useApp();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["rule", code], queryFn: () => api.get<RuleDetail>(`/rules/${code}`) });
  const [draft, setDraft] = useState<{ enabled: boolean; severity: string; effect: string; params: Record<string, string>; reason: string } | null>(null);
  useEffect(() => {
    if (q.data) setDraft({ enabled: q.data.enabled, severity: q.data.severity, effect: q.data.effect, reason: "",
      params: Object.fromEntries(Object.entries(q.data.params).map(([k, v]) => [k, Array.isArray(v) ? v.join(", ") : String(v)])) });
  }, [q.data]);
  const save = useMutation({
    mutationFn: () => {
      const r = q.data!;
      const params = Object.fromEntries(Object.entries(draft!.params).map(([k, v]) => {
        const d = r.default_params[k];
        return [k, Array.isArray(d) ? v.split(",").map((x) => x.trim()).filter(Boolean) : typeof d === "number" ? Number(v) : v];
      }));
      return api.post(`/rules/${code}/configuration`, { enabled: draft!.enabled, severity: draft!.severity, effect: draft!.effect, params, reason: draft!.reason });
    },
    onSuccess: () => { qc.invalidateQueries(); toast.show(`${code}: new configuration version saved; all projects recalculated.`); },
    onError: (e) => toast.show(e instanceof ApiError ? e.message : "Save failed.", "blocked"),
  });
  if (!q.data || !draft) return <Card><Loading /></Card>;
  const r = q.data;
  const editable = can("rules.configure");
  return (
    <div className="space-y-4">
      {toast.node}
      <Card title={r.code} actions={r.locked && <Pill tone="blocked"><Lock size={10} /> Locked safety rule</Pill>}>
        <div className="space-y-2 text-sm">
          <div className="font-medium">{r.title}</div>
          <p className="text-ink-2">{r.description}</p>
          <div className="flex flex-wrap gap-2 text-xs text-ink-3"><span>Defaults: {r.default_severity} / {r.default_effect}</span><span>· phase {r.phase}</span><span>· scope {r.scope}</span></div>
          {r.locked && <p className="text-xs text-ink-2">Locked rules cannot be disabled and their effect cannot be lowered below the default, so a configuration change can never silently clear a hard-blocking or review condition.</p>}
        </div>
        <form className="mt-4 space-y-3 border-t border-line pt-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <fieldset disabled={!editable} className="space-y-3">
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={draft.enabled} disabled={r.locked} onChange={(e) => setDraft({ ...draft, enabled: e.target.checked })} /> Enabled</label>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Severity" htmlFor="r-sev"><select id="r-sev" className="input" value={draft.severity} onChange={(e) => setDraft({ ...draft, severity: e.target.value })}>{["CRITICAL", "HIGH", "MEDIUM", "LOW"].map((s) => <option key={s}>{s}</option>)}</select></Field>
              <Field label="Classification effect" htmlFor="r-eff"><select id="r-eff" className="input" value={draft.effect} onChange={(e) => setDraft({ ...draft, effect: e.target.value })}>{["BLOCKING", "REVIEW", "WARNING", "INFORMATIONAL"].map((s) => <option key={s}>{s}</option>)}</select></Field>
            </div>
            {Object.keys(r.default_params).map((k) => (
              <Field key={k} label={humanize(k)} htmlFor={`p-${k}`} hint={Array.isArray(r.default_params[k]) ? "Comma-separated status codes" : r.param_choices[k] ? undefined : "Whole number, 0–365"}>
                {r.param_choices[k] ? (
                  <select id={`p-${k}`} className="input" value={draft.params[k]} onChange={(e) => setDraft({ ...draft, params: { ...draft.params, [k]: e.target.value } })}>{r.param_choices[k].map((c) => <option key={c}>{c}</option>)}</select>
                ) : <input id={`p-${k}`} className="input" value={draft.params[k]} onChange={(e) => setDraft({ ...draft, params: { ...draft.params, [k]: e.target.value } })} />}
              </Field>
            ))}
            <Field label="Reason for change (audited)" htmlFor="r-reason" hint="At least 10 characters."><textarea id="r-reason" className="input min-h-[60px]" value={draft.reason} onChange={(e) => setDraft({ ...draft, reason: e.target.value })} /></Field>
          </fieldset>
          {editable ? <button className="btn-primary w-full" disabled={draft.reason.trim().length < 10 || save.isPending}>{save.isPending ? "Saving & recalculating…" : `Save as version ${r.version + 1}`}</button>
            : <p className="text-xs text-ink-3">{user ? `${user.role_label} cannot change rule configuration.` : "Select a simulated user."} Requires Business Systems Analyst or Project Manager.</p>}
        </form>
      </Card>
      <Card title="Version history" bodyClass="p-0">
        <ul className="divide-y divide-line">
          {r.versions.map((v) => (
            <li key={v.version} className="px-4 py-2.5 text-xs">
              <div className="flex items-center gap-2"><b>v{v.version}</b><span className="text-ink-3">{fmtDateTime(v.created_at)} · {v.created_by}</span></div>
              <div className="mt-0.5 mono text-ink-2">{v.configuration.enabled ? "enabled" : "disabled"} · {v.configuration.severity} · {v.configuration.effect} {Object.keys(v.configuration.params).length ? JSON.stringify(v.configuration.params) : ""}</div>
              {v.change_reason && <div className="mt-0.5 text-ink-2">{v.change_reason}</div>}
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

function Profiles() {
  const { projectId, can } = useApp();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["profiles", projectId], queryFn: () => api.get<Profile[]>(`/projects/${projectId}/requirement-profiles`), enabled: projectId !== null });
  const [edits, setEdits] = useState<Record<string, Profile>>({});
  const [reason, setReason] = useState("");
  const [newTrade, setNewTrade] = useState("");
  const save = useMutation({
    mutationFn: (p: Profile) => api.put(`/projects/${projectId}/requirement-profiles/${p.trade_type}`, { ...p, reason }),
    onSuccess: (_d, p) => { qc.invalidateQueries(); setEdits((e) => { const n = { ...e }; delete n[p.trade_type]; return n; }); toast.show(`Profile ${p.trade_type} saved; readiness recalculated.`); },
    onError: (e) => toast.show(e instanceof ApiError ? e.message : "Save failed.", "blocked"),
  });
  if (!q.data) return <Loading />;
  const editable = can("rules.configure");
  const rows = [...q.data, ...Object.values(edits).filter((e) => !q.data.some((p) => p.trade_type === e.trade_type))];
  const flags: (keyof Profile)[] = ["requires_submittal", "requires_material", "requires_inspection", "requires_owner", "requires_trade_partner", "requires_work_area"];
  return (
    <Card title="Requirement profiles by trade" bodyClass="p-0">
      {toast.node}
      <p className="border-b border-line px-4 py-2 text-xs text-ink-2">Requirements are explicit configuration. An activity whose trade has no profile is flagged REQUIREMENT_PROFILE_MISSING (needs review) — BuildSignal never assumes nothing is required.</p>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[900px]">
          <thead><tr><th className="th">Trade</th>{flags.map((f) => <th key={f} className="th text-center">{humanize(String(f).replace("requires_", ""))}</th>)}<th className="th">Version</th><th className="th" /></tr></thead>
          <tbody>
            {rows.map((p) => {
              const cur = edits[p.trade_type] ?? p;
              const dirty = !!edits[p.trade_type];
              return (
                <tr key={p.trade_type}>
                  <td className="td font-medium">{humanize(p.trade_type)}</td>
                  {flags.map((f) => (
                    <td key={f} className="td text-center"><input type="checkbox" aria-label={`${p.trade_type} ${f}`} disabled={!editable} checked={!!cur[f]} onChange={(e) => setEdits({ ...edits, [p.trade_type]: { ...cur, [f]: e.target.checked } })} /></td>
                  ))}
                  <td className="td text-xs">v{p.version}</td>
                  <td className="td">{dirty && <button className="btn-primary py-1 text-xs" disabled={reason.trim().length < 10 || save.isPending} onClick={() => save.mutate(cur)}>Save</button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {editable && (
        <div className="grid gap-3 border-t border-line p-4 md:grid-cols-2">
          <Field label="Reason for change (required to save, audited)" htmlFor="pr-reason"><input id="pr-reason" className="input" value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <Field label="Add a profile for another trade" htmlFor="pr-new">
            <div className="flex gap-2"><input id="pr-new" className="input" placeholder="e.g. ELEVATOR" value={newTrade} onChange={(e) => setNewTrade(e.target.value.toUpperCase().replace(/[^A-Z0-9_]/g, "_"))} />
              <button className="btn-secondary" disabled={!newTrade} onClick={() => { setEdits({ ...edits, [newTrade]: { trade_type: newTrade, requires_submittal: false, requires_material: false, requires_inspection: false, requires_owner: true, requires_trade_partner: true, requires_work_area: true, notes: null, version: 0, updated_by: "" } }); setNewTrade(""); }}>Add row</button></div>
          </Field>
        </div>
      )}
    </Card>
  );
}
