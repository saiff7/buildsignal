const DATE = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
const DAY = new Intl.DateTimeFormat("en-US", { weekday: "short", month: "short", day: "numeric", timeZone: "UTC" });
const DATETIME = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "UTC",
  timeZoneName: "short",
});

/** Date-only values from the API are ISO dates; render in UTC so they never shift a day. */
export function fmtDate(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(v.length === 10 ? `${v}T00:00:00Z` : v);
  return Number.isNaN(d.getTime()) ? v : DATE.format(d);
}

export function fmtDay(v: string | null | undefined): string {
  if (!v) return "No date";
  return DAY.format(new Date(`${v}T00:00:00Z`));
}

/** API timestamps are naive UTC; mark them as UTC explicitly. */
export function fmtDateTime(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(v) ? v : `${v}Z`);
  return Number.isNaN(d.getTime()) ? v : DATETIME.format(d);
}

export const fmtInt = (n: number | null | undefined) => (n === null || n === undefined ? "—" : n.toLocaleString("en-US"));

/** Format a 0..1 fraction as a percentage. */
export function fmtPct(n: number | null | undefined, digits = 1): string {
  if (n === null || n === undefined) return "—";
  return `${(n * 100).toFixed(digits)}%`;
}

/** Format a value that is already expressed in percent (0..100). */
export function fmtPctValue(n: number | null | undefined, digits = 1): string {
  if (n === null || n === undefined) return "—";
  return `${n.toFixed(digits)}%`;
}

export const fmtMoney = (n: number | null | undefined) =>
  n === null || n === undefined ? "—" : n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

const ACRONYMS: Record<string, string> = { rfi: "RFI", rfis: "RFIs", ai: "AI", qa: "QA", qc: "QC", id: "ID", po: "PO" };
export const humanize = (s: string | null | undefined) =>
  s
    ? s.toLowerCase().replace(/_/g, " ").split(" ").map((w) => ACRONYMS[w] ?? w).join(" ").replace(/^\w/, (c) => c.toUpperCase())
    : "—";

export const shortHash = (h: string | null | undefined, n = 12) => (h ? `${h.slice(0, n)}…` : "—");
