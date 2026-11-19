import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { Search } from "lucide-react";
import { useApp } from "../app/AppContext";
import { api, qs } from "../services/api";
import type { ActivitySummary, Readiness } from "../types/api";
import { Card, Disclaimer, EmptyState, ErrorState, Field, Loading, PageHeader, Pill, ReadinessBadge, readinessLabel } from "../components/ui";
import { fmtDate, fmtDay, humanize } from "../utils/format";

interface LookaheadResp {
  start: string;
  end: string;
  items: ActivitySummary[];
  distribution: Record<string, number>;
  filters: { trades: string[]; areas: string[] };
}

const GROUPS = { date: "Date", area: "Work area", floor: "Floor / zone", trade: "Trade", company: "Responsible company" } as const;
type Group = keyof typeof GROUPS;

function groupKey(a: ActivitySummary, g: Group): string {
  switch (g) {
    case "date": return a.planned_start ?? "";
    case "area": return a.work_area_code ? `${a.work_area_code} · ${a.work_area_name}` : "No work area";
    case "floor": return a.floor ? `${a.floor}${a.zone ? ` · ${a.zone}` : ""}` : "No floor";
    case "trade": return humanize(a.trade_type) ;
    case "company": return a.responsible_company ?? "No responsible company";
  }
}

export default function Lookahead() {
  const { projectId } = useApp();
  const [params, setParams] = useSearchParams();
  const [group, setGroup] = useState<Group>((params.get("group") as Group) || "date");
  const filters = {
    start: params.get("start") ?? "", end: params.get("end") ?? "", trade: params.get("trade") ?? "",
    area: params.get("area") ?? "", readiness: params.get("readiness") ?? "", search: params.get("search") ?? "",
  };
  const set = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    setParams(next, { replace: true });
  };
  const q = useQuery({
    queryKey: ["lookahead", projectId, filters],
    queryFn: () => api.get<LookaheadResp>(`/projects/${projectId}/lookahead${qs(filters)}`),
    enabled: projectId !== null,
  });
  const groups = useMemo(() => {
    const m = new Map<string, ActivitySummary[]>();
    (q.data?.items ?? []).forEach((a) => {
      const k = groupKey(a, group);
      m.set(k, [...(m.get(k) ?? []), a]);
    });
    return [...m.entries()].sort((a, b) => (a[0] === "" ? 1 : b[0] === "" ? -1 : a[0].localeCompare(b[0])));
  }, [q.data, group]);

  return (
    <div className="space-y-4">
      <PageHeader title="Three-week lookahead"
        subtitle={q.data ? <>Planned activities from {fmtDate(q.data.start)} to {fmtDate(q.data.end)}. Select an activity to see exactly why it received its classification.</> : undefined} />
      <Disclaimer compact />
      <Card bodyClass="p-3">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
          <Field label="From" htmlFor="f-start"><input id="f-start" type="date" className="input" value={filters.start} onChange={(e) => set("start", e.target.value)} /></Field>
          <Field label="To" htmlFor="f-end"><input id="f-end" type="date" className="input" value={filters.end} onChange={(e) => set("end", e.target.value)} /></Field>
          <Field label="Trade" htmlFor="f-trade">
            <select id="f-trade" className="input" value={filters.trade} onChange={(e) => set("trade", e.target.value)}>
              <option value="">All trades</option>{q.data?.filters.trades.map((t) => <option key={t} value={t}>{humanize(t)}</option>)}
            </select>
          </Field>
          <Field label="Work area" htmlFor="f-area">
            <select id="f-area" className="input" value={filters.area} onChange={(e) => set("area", e.target.value)}>
              <option value="">All areas</option>{q.data?.filters.areas.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </Field>
          <Field label="Readiness" htmlFor="f-ready">
            <select id="f-ready" className="input" value={filters.readiness} onChange={(e) => set("readiness", e.target.value)}>
              <option value="">All statuses</option>
              {(["BLOCKED", "NEEDS_REVIEW", "AT_RISK", "READY"] as Readiness[]).map((r) => <option key={r} value={r}>{readinessLabel(r)}</option>)}
            </select>
          </Field>
          <Field label="Search" htmlFor="f-search">
            <div className="relative"><Search size={14} className="absolute top-2.5 left-2 text-ink-3" />
              <input id="f-search" className="input pl-7" placeholder="ID or description" value={filters.search} onChange={(e) => set("search", e.target.value)} /></div>
          </Field>
          <Field label="Group by" htmlFor="f-group">
            <select id="f-group" className="input" value={group} onChange={(e) => { setGroup(e.target.value as Group); set("group", e.target.value); }}>
              {Object.entries(GROUPS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </Field>
        </div>
        {q.data && (
          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-ink-2">
            <span>{q.data.items.length} activities</span>
            {(["BLOCKED", "NEEDS_REVIEW", "AT_RISK", "READY"] as Readiness[]).map((r) => q.data.distribution[r] ? (
              <button key={r} onClick={() => set("readiness", filters.readiness === r ? "" : r)}><ReadinessBadge value={r} /> <span className="ml-0.5">{q.data.distribution[r]}</span></button>
            ) : null)}
            {Object.values(filters).some(Boolean) && <button className="link ml-2" onClick={() => setParams({})}>Clear filters</button>}
          </div>
        )}
      </Card>

      {q.error ? <ErrorState error={q.error} retry={() => q.refetch()} /> : q.isLoading ? <Loading /> : groups.length === 0 ? (
        <Card><EmptyState title="No activities match these filters">Widen the date range or clear filters.</EmptyState></Card>
      ) : (
        <Card bodyClass="p-0">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1100px]">
              <thead>
                <tr>
                  <th className="th">Activity</th><th className="th">Trade</th><th className="th">Work area</th><th className="th">Planned start</th>
                  <th className="th">Planned finish</th><th className="th">Responsible company</th><th className="th">Owner</th>
                  <th className="th" title="Linked RFIs, submittals, materials and inspections">Linked</th><th className="th" title="Active non-informational findings">Findings</th><th className="th">Readiness</th>
                </tr>
              </thead>
              <tbody>
                {groups.map(([key, items]) => (
                  <GroupRows key={key} label={group === "date" ? fmtDay(key || null) : key} items={items} />
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}

function GroupRows({ label, items }: { label: string; items: ActivitySummary[] }) {
  return (
    <>
      <tr><td colSpan={10} className="border-b border-line bg-canvas px-3 py-1.5 text-xs font-semibold text-ink-2">{label} <span className="font-normal text-ink-3">· {items.length}</span></td></tr>
      {items.map((a) => (
        <tr key={a.id} className="hover:bg-surface-2">
          <td className="td"><Link to={`/activities/${a.id}`} className="link mono">{a.activity_code}</Link><div className="max-w-[320px] text-xs text-ink-2">{a.description}</div></td>
          <td className="td text-xs">{humanize(a.trade_type)}</td>
          <td className="td text-xs">{a.work_area_code ?? <span className="text-review">—</span>}</td>
          <td className="td text-xs whitespace-nowrap">{fmtDate(a.planned_start)}</td>
          <td className="td text-xs whitespace-nowrap">{fmtDate(a.planned_finish)}</td>
          <td className="td text-xs">{a.responsible_company?.replace(" (fictional)", "") ?? <span className="text-ink-3" title="No trade partner recorded. Whether one is required depends on the trade's requirement profile.">None recorded</span>}
            {a.trade_partner_status === "INACTIVE" && <Pill tone="blocked">Inactive</Pill>}</td>
          <td className="td text-xs">{a.owner_name ?? <span className="text-review">Unassigned</span>}</td>
          <td className="td text-center">{a.linked_records}</td>
          <td className="td text-center">{a.open_findings ? <span className="font-semibold">{a.open_findings}</span> : <span className="text-ink-3">0</span>}</td>
          <td className="td"><ReadinessBadge value={a.readiness_status} /></td>
        </tr>
      ))}
    </>
  );
}
