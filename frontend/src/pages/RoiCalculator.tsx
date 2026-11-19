import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, Info } from "lucide-react";
import { api } from "../services/api";
import { Card, ErrorState, Field, Loading, PageHeader, Stat } from "../components/ui";
import { fmtMoney } from "../utils/format";

interface Inputs { weekly_activities: number; current_minutes_per_activity: number; expected_minutes_after: number; working_weeks: number; loaded_hourly_cost: number; adoption_pct: number; implementation_cost: number; annual_operating_cost: number }
interface Result {
  label: string; weekly_hours_recovered: number; annual_hours_recovered: number; annual_labor_capacity_value: number; net_annual_value: number; first_year_net_benefit: number;
  break_even_weeks: number | null; break_even_note: string | null; minutes_saved_per_activity: number; formulas: Record<string, string>; caveats: string[];
  sensitivity: { minutes_saved: number; adoption_pct: number; annual_hours: number; net_annual_value: number; first_year_net: number }[];
}

// Illustrative starting assumptions only — every value is editable and none is a measured or company figure.
const DEFAULTS: Inputs = { weekly_activities: 60, current_minutes_per_activity: 15, expected_minutes_after: 7, working_weeks: 48, loaded_hourly_cost: 75, adoption_pct: 60, implementation_cost: 25000, annual_operating_cost: 6000 };
const FIELDS: { key: keyof Inputs; label: string; hint: string; step?: number }[] = [
  { key: "weekly_activities", label: "Activities reviewed per week", hint: "Across the team, in the lookahead" },
  { key: "current_minutes_per_activity", label: "Current minutes checking each activity", hint: "Cross-referencing logs, emails, spreadsheets" },
  { key: "expected_minutes_after", label: "Expected minutes after BuildSignal", hint: "Reviewing findings and evidence" },
  { key: "working_weeks", label: "Working weeks per year", hint: "1–53" },
  { key: "loaded_hourly_cost", label: "Loaded hourly labor cost (USD)", hint: "Your organization's assumption" },
  { key: "adoption_pct", label: "Adoption (%)", hint: "Share of activities actually checked in BuildSignal" },
  { key: "implementation_cost", label: "Initial implementation cost (USD)", hint: "Setup, integration, training", step: 500 },
  { key: "annual_operating_cost", label: "Annual operating cost (USD)", hint: "Hosting, support, maintenance", step: 500 },
];

export default function RoiCalculator() {
  const [inputs, setInputs] = useState<Inputs>(DEFAULTS);
  const [debounced, setDebounced] = useState(inputs);
  useEffect(() => { const t = setTimeout(() => setDebounced(inputs), 250); return () => clearTimeout(t); }, [inputs]);
  const q = useQuery({ queryKey: ["roi", debounced], queryFn: () => api.post<Result>("/roi/calculate", debounced), placeholderData: (p) => p });
  const r = q.data;
  const adoptions = [25, 50, 75, 100];
  const minutes = r ? [...new Set(r.sensitivity.map((s) => s.minutes_saved))] : [];

  return (
    <div className="space-y-4">
      <PageHeader title="ROI calculator" subtitle="A transparent scenario model. Every assumption is editable; results are estimates of recovered labor capacity, not guaranteed cash savings."
        actions={<button className="btn-secondary" onClick={() => api.download("/roi/export.csv", "buildsignal_roi_scenario.csv", inputs)}><Download size={14} /> Export CSV</button>} />
      <div className="flex items-start gap-2 rounded-md border border-line-strong bg-surface-2 px-4 py-2.5 text-[13px] text-ink-2">
        <Info size={16} className="mt-0.5 shrink-0" /> Starting values are illustrative placeholders, not measured or company data. Replace them with your organization's own assumptions.
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Assumptions">
          <form className="space-y-3" onSubmit={(e) => e.preventDefault()}>
            {FIELDS.map((f) => (
              <Field key={f.key} label={f.label} htmlFor={`roi-${f.key}`} hint={f.hint}>
                <input id={`roi-${f.key}`} type="number" min={0} step={f.step ?? 1} className="input" value={inputs[f.key]}
                  onChange={(e) => setInputs({ ...inputs, [f.key]: e.target.value === "" ? 0 : Number(e.target.value) })} />
              </Field>
            ))}
            <button type="button" className="btn-ghost" onClick={() => setInputs(DEFAULTS)}>Reset to placeholders</button>
          </form>
        </Card>
        <div className="space-y-4 xl:col-span-2">
          {q.error ? <ErrorState error={q.error} /> : !r ? <Loading /> : (
            <>
              <div className="text-xs font-semibold tracking-wide text-ink-3 uppercase">{r.label}</div>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
                <Stat label="Weekly hours recovered" value={r.weekly_hours_recovered.toFixed(1)} />
                <Stat label="Annual hours recovered" value={r.annual_hours_recovered.toLocaleString()} />
                <Stat label="Annual labor capacity value" value={fmtMoney(r.annual_labor_capacity_value)} hint="Capacity, not cash" />
                <Stat label="Estimated net annual value" value={fmtMoney(r.net_annual_value)} tone={r.net_annual_value >= 0 ? "ready" : "blocked"} hint="After operating cost" />
                <Stat label="Simple first-year net" value={fmtMoney(r.first_year_net_benefit)} tone={r.first_year_net_benefit >= 0 ? "ready" : "risk"} hint="After implementation" />
                <Stat label="Break-even" value={r.break_even_weeks !== null ? `${r.break_even_weeks} wks` : "Not reached"} hint={r.break_even_note ?? "Working weeks to recover implementation"} />
              </div>
              <Card title="Sensitivity — estimated net annual value" bodyClass="p-0">
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead><tr><th className="th">Minutes saved per activity</th>{adoptions.map((a) => <th key={a} className="th text-right">{a}% adoption</th>)}</tr></thead>
                    <tbody>
                      {minutes.map((m) => (
                        <tr key={m}>
                          <td className="td">{m} min{m === r.minutes_saved_per_activity && <span className="ml-1 text-xs text-ink-3">(current)</span>}</td>
                          {adoptions.map((a) => {
                            const c = r.sensitivity.find((s) => s.minutes_saved === m && s.adoption_pct === a)!;
                            return <td key={a} className={`td text-right tabular-nums ${c.net_annual_value < 0 ? "text-blocked" : ""}`}>{fmtMoney(c.net_annual_value)}<div className="text-[11px] text-ink-3">{c.annual_hours.toLocaleString()} h</div></td>;
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
              <Card title="Formulas and caveats">
                <ul className="space-y-1 text-sm">{Object.entries(r.formulas).map(([k, v]) => <li key={k}><span className="font-medium">{k.replace(/_/g, " ")}</span> = <code className="mono text-ink-2">{v}</code></li>)}</ul>
                <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-ink-2">{r.caveats.map((c) => <li key={c}>{c}</li>)}</ul>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
