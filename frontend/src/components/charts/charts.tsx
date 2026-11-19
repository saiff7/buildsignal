/**
 * Chart building blocks (Recharts). Rules applied: one axis, thin marks with 2px gaps, rounded data-ends,
 * recessive grid, hover tooltips, text in ink tokens (never series color), status colors always paired with
 * labels, legend for >= 2 series, and a table view where light-mode contrast needs relief.
 */
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Readiness } from "../../types/api";
import { readinessLabel } from "../ui";

export const SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"];
export const STATUS_COLOR: Record<Readiness, string> = {
  BLOCKED: "#b23a3d",
  NEEDS_REVIEW: "#c9632f",
  AT_RISK: "#d19a1f",
  READY: "#2f7d4f",
};
const INK2 = "#46516a";
const INK3 = "#77808f";
const GRID = "#ebe7de";

const tooltipStyle = {
  contentStyle: { borderRadius: 6, border: "1px solid #d3cec2", fontSize: 12, color: "#16233b", boxShadow: "0 4px 12px rgba(22,35,59,.08)" },
  labelStyle: { color: "#16233b", fontWeight: 600, marginBottom: 2 },
  cursor: { fill: "rgba(22,35,59,0.05)" },
};

/** Horizontal readiness bars in fixed severity order, each labelled with name + count (never color alone). */
export function ReadinessBars({ data, onSelect }: { data: Record<Readiness, number>; onSelect?: (r: Readiness) => void }) {
  const order: Readiness[] = ["BLOCKED", "NEEDS_REVIEW", "AT_RISK", "READY"];
  const rows = order.map((k) => ({ key: k, name: readinessLabel(k), value: data[k] ?? 0 }));
  return (
    <ResponsiveContainer width="100%" height={168}>
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 36, bottom: 4, left: 8 }} barCategoryGap={6}>
        <XAxis type="number" hide allowDecimals={false} />
        <YAxis type="category" dataKey="name" width={118} tick={{ fill: INK2, fontSize: 12 }} axisLine={false} tickLine={false} />
        <Tooltip {...tooltipStyle} formatter={(v: number) => [`${v} activities`, "Count"]} />
        <Bar dataKey="value" radius={[0, 4, 4, 0]} maxBarSize={26} onClick={(d: { key: Readiness }) => onSelect?.(d.key)} cursor={onSelect ? "pointer" : undefined}>
          {rows.map((r) => <Cell key={r.key} fill={STATUS_COLOR[r.key]} />)}
          <LabelList dataKey="value" position="right" style={{ fill: "#16233b", fontSize: 12, fontWeight: 600 }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Single-series ranked horizontal bars (one hue — identity is carried by the axis label). */
export function RankedBars({ data, height, color = SERIES[0], unit = "findings" }: { data: { name: string; value: number }[]; height?: number; color?: string; unit?: string }) {
  const h = height ?? Math.max(120, data.length * 30 + 16);
  return (
    <ResponsiveContainer width="100%" height={h}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 36, bottom: 4, left: 8 }} barCategoryGap={4}>
        <XAxis type="number" hide allowDecimals={false} />
        <YAxis type="category" dataKey="name" width={190} tick={{ fill: INK2, fontSize: 12 }} axisLine={false} tickLine={false} interval={0} />
        <Tooltip {...tooltipStyle} formatter={(v: number) => [`${v} ${unit}`, "Count"]} />
        <Bar dataKey="value" fill={color} radius={[0, 4, 4, 0]} maxBarSize={20}>
          <LabelList dataKey="value" position="right" style={{ fill: "#16233b", fontSize: 12 }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

const DIMENSION_LABEL: Record<string, string> = {
  completeness: "Completeness",
  validity: "Validity",
  consistency: "Consistency",
  uniqueness: "Uniqueness",
  referential_integrity: "Referential integrity",
  timeliness: "Timeliness",
  provenance: "Provenance",
};
export const DIMENSIONS = Object.keys(DIMENSION_LABEL);
export const dimensionLabel = (d: string) => DIMENSION_LABEL[d] ?? d;

export interface TrendPoint {
  run_id: number;
  trigger: string;
  completed_at: string | null;
  data_quality: Record<string, number | null>;
}

/** Data-quality trend: one line per dimension (fixed slot order), legend + table view. */
export function QualityTrend({ points }: { points: TrendPoint[] }) {
  const [view, setView] = useState<"chart" | "table">("chart");
  const rows = points.map((p) => ({ run: `Run ${p.run_id}`, trigger: p.trigger, ...p.data_quality }));
  // Zoom the y-axis to the observed range (labelled), so small changes are visible without implying a 0 baseline.
  const values = points.flatMap((p) => Object.values(p.data_quality).filter((v): v is number => v != null));
  const floor = values.length ? Math.max(0, Math.floor((Math.min(...values) - 5) / 5) * 5) : 0;
  return (
    <div>
      <div className="mb-2 flex justify-end gap-1" role="group" aria-label="View">
        {(["chart", "table"] as const).map((v) => (
          <button key={v} className={`rounded px-2 py-0.5 text-xs ${view === v ? "bg-navy text-white" : "text-ink-2 hover:bg-surface-2"}`} onClick={() => setView(v)}>
            {v === "chart" ? "Chart" : "Table"}
          </button>
        ))}
      </div>
      {view === "chart" ? (
        <ResponsiveContainer width="100%" height={240}>
          <LineChart data={rows} margin={{ top: 8, right: 16, bottom: 4, left: -8 }}>
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis dataKey="run" tick={{ fill: INK3, fontSize: 11 }} axisLine={{ stroke: GRID }} tickLine={false} />
            <YAxis domain={[floor, 100]} allowDataOverflow={false} tickFormatter={(v) => `${v}%`} tick={{ fill: INK3, fontSize: 11 }} axisLine={false} tickLine={false} width={44} />
            <Tooltip {...tooltipStyle} cursor={{ stroke: "#d3cec2" }}
              labelFormatter={(l, p) => `${l} · ${p?.[0]?.payload?.trigger ?? ""}`}
              formatter={(v: number, name: string) => [`${v?.toFixed?.(1) ?? v}%`, dimensionLabel(name)]} />
            <Legend iconType="plainline" wrapperStyle={{ paddingTop: 4 }} formatter={(v) => <span style={{ color: INK2, fontSize: 12 }}>{dimensionLabel(String(v))}</span>} />
            {DIMENSIONS.map((d, i) => (
              <Line key={d} type="monotone" dataKey={d} stroke={SERIES[i]} strokeWidth={2} dot={{ r: 3, strokeWidth: 0, fill: SERIES[i] }} activeDot={{ r: 5, stroke: "#fff", strokeWidth: 2 }} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      ) : (
        <div className="max-h-[240px] overflow-auto">
          <table className="w-full">
            <thead><tr><th className="th">Run</th><th className="th">Trigger</th>{DIMENSIONS.map((d) => <th key={d} className="th text-right">{dimensionLabel(d)}</th>)}</tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.run}>
                  <td className="td">{r.run}</td><td className="td mono">{r.trigger}</td>
                  {DIMENSIONS.map((d) => {
                    const v = (r as unknown as Record<string, number | null | undefined>)[d];
                    return <td key={d} className="td text-right">{v != null ? `${v}%` : "—"}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/** Classification history across assessment runs (stacked bars, status colors, 2px gaps, legend). */
export function ClassificationTrend({ points }: { points: { run_id: number; trigger: string; blocked: number; needs_review: number; at_risk: number; ready: number }[] }) {
  const keys: [string, Readiness][] = [["blocked", "BLOCKED"], ["needs_review", "NEEDS_REVIEW"], ["at_risk", "AT_RISK"], ["ready", "READY"]];
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={points.map((p) => ({ ...p, run: `Run ${p.run_id}` }))} margin={{ top: 8, right: 8, bottom: 4, left: -16 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="run" tick={{ fill: INK3, fontSize: 11 }} axisLine={{ stroke: GRID }} tickLine={false} />
        <YAxis allowDecimals={false} tick={{ fill: INK3, fontSize: 11 }} axisLine={false} tickLine={false} />
        <Tooltip {...tooltipStyle} labelFormatter={(l, p) => `${l} · ${p?.[0]?.payload?.trigger ?? ""}`} />
        <Legend formatter={(v) => <span style={{ color: INK2, fontSize: 12 }}>{v}</span>} />
        {keys.map(([k, r], i) => (
          <Bar key={k} dataKey={k} name={readinessLabel(r)} stackId="a" fill={STATUS_COLOR[r]} stroke="#fff" strokeWidth={2} maxBarSize={36}
            radius={i === keys.length - 1 ? [4, 4, 0, 0] : [0, 0, 0, 0]} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}
