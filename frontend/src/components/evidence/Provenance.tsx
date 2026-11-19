import { useState } from "react";
import { FileText, Link2 } from "lucide-react";
import { Link } from "react-router-dom";
import type { Evidence, LinkInfo, Provenance as Prov } from "../../types/api";
import { fmtDateTime, humanize, shortHash } from "../../utils/format";
import { Pill } from "../ui";

export function ProvenanceLine({ p }: { p: Prov | null | undefined }) {
  const [open, setOpen] = useState(false);
  if (!p) return <span className="text-xs text-blocked">No source provenance</span>;
  return (
    <div className="text-[11px] text-ink-3">
      <button className="inline-flex items-center gap-1 hover:text-ink" onClick={() => setOpen(!open)} aria-expanded={open}>
        <FileText size={11} /> {p.source_filename} · {p.locator} · {p.source_system} · rev {p.source_revision}
      </button>
      {open && (
        <div className="mt-1 rounded border border-line bg-surface-2 p-2 text-[11px] text-ink-2">
          <div>Source record #{p.source_record_id} · external ID <span className="mono">{p.external_id}</span> · {humanize(p.apply_status)}</div>
          <div>Imported {fmtDateTime(p.imported_at)} · batch {p.import_batch_id ?? "—"} · <Link className="link" to={`/data-sources/imports/${p.source_file_id}`}>import #{p.source_file_id}</Link></div>
          <div>Payload SHA-256 <span className="mono">{shortHash(p.payload_sha256, 16)}</span> · file SHA-256 <span className="mono">{shortHash(p.file_sha256, 16)}</span></div>
          <div className="mt-1 overflow-x-auto">
            <table className="text-[11px]">
              <tbody>
                {Object.entries(p.raw_payload).map(([k, v]) => (
                  <tr key={k}><td className="pr-3 text-ink-3">{k}</td><td className="mono text-ink">{v === "" ? <i className="text-ink-3">(empty)</i> : v}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export function LinkBadge({ link }: { link: LinkInfo }) {
  const tone = link.match_method === "EXTERNAL_REFERENCE" ? "risk" : "accent";
  return (
    <span title={`Relationship declared by ${link.relationship_source ?? "unknown source"}`}>
      <Pill tone={tone}><Link2 size={10} /> {humanize(link.match_method)} · {link.confidence.toFixed(2)}</Pill>
    </span>
  );
}

export function EvidenceTable({ evidence }: { evidence: Evidence[] }) {
  if (!evidence.length) return <div className="px-4 py-3 text-sm text-blocked">No evidence recorded — this finding requires review.</div>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[820px]">
        <thead>
          <tr>
            <th className="th">Type</th><th className="th">Source file · locator</th><th className="th">Field</th>
            <th className="th">Exact source value</th><th className="th">External ID · rev</th><th className="th">Source hash</th><th className="th">Imported</th>
          </tr>
        </thead>
        <tbody>
          {evidence.map((e) => (
            <tr key={e.id}>
              <td className="td"><Pill tone={e.evidence_type === "MISSING_PROVENANCE" ? "blocked" : e.evidence_type === "CONFIGURATION" ? "neutral" : "accent"}>{humanize(e.evidence_type)}</Pill></td>
              <td className="td text-xs">
                {e.source_filename ? <><div className="font-medium">{e.source_filename}</div><div className="text-ink-3">{e.source_locator} · {e.source_system}</div></> : <span className="text-ink-2">{e.evidence_reference}</span>}
              </td>
              <td className="td text-xs">{e.field_name ?? "—"}</td>
              <td className="td">
                {e.quoted_value !== null ? <code className="rounded bg-surface-2 px-1.5 py-0.5 mono text-ink">{e.quoted_value === "" ? "(empty)" : `"${e.quoted_value}"`}</code> : <span className="text-ink-3">—</span>}
                {e.source_filename && <div className="mt-1 text-[11px] text-ink-3">{e.evidence_reference.split(" — ")[1] ?? ""}</div>}
              </td>
              <td className="td text-xs mono">{e.external_id ? `${e.external_id} · r${e.source_revision}` : "—"}</td>
              <td className="td text-xs mono" title={e.source_hash ?? undefined}>{shortHash(e.source_hash)}</td>
              <td className="td text-xs whitespace-nowrap">{fmtDateTime(e.imported_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
