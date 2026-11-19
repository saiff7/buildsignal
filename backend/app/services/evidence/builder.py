"""Evidence construction.

Evidence always quotes the *original* source value (from the stored raw payload), never a normalised or
AI-generated value. When a record has no source provenance the evidence item says so explicitly
(``MISSING_PROVENANCE``) instead of inventing a source.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.readiness_engine.context import EngineContext


@dataclass
class EvidenceSpec:
    evidence_type: str  # SOURCE_FIELD | ABSENCE | RELATIONSHIP | CONFIGURATION | MISSING_PROVENANCE
    source_record_id: int | None
    field_name: str | None
    quoted_value: str | None
    reference: str
    source_hash: str | None = None

    def key(self) -> tuple:
        return (self.evidence_type, self.source_record_id, self.field_name, self.quoted_value, self.reference)


def _label(record: Any) -> str:
    for attr in (
        "activity_code",
        "rfi_number",
        "submittal_number",
        "material_code",
        "delivery_code",
        "inspection_code",
        "external_reference",
    ):
        v = getattr(record, attr, None)
        if v:
            return str(v)
    return f"#{getattr(record, 'id', '?')}"


def field_evidence(
    ctx: EngineContext, record: Any, fields: list[str], note: str = "", evidence_type: str = "SOURCE_FIELD"
) -> list[EvidenceSpec]:
    """Quote one or more canonical fields of ``record`` exactly as they appeared in the source file."""
    sr_id = getattr(record, "source_record_id", None)
    sr = ctx.source_records.get(sr_id) if sr_id else None
    if sr is None:
        return [
            EvidenceSpec(
                "MISSING_PROVENANCE",
                None,
                None,
                None,
                f"{_label(record)} has no source provenance; its values cannot be traced to a "
                f"source file. {note}".strip(),
            )
        ]
    raw = ctx.raw_payload(sr)
    fmap = ctx.field_map(sr)
    out: list[EvidenceSpec] = []
    for f in fields:
        header = fmap.get(f)
        if header is None:
            out.append(
                EvidenceSpec(
                    "ABSENCE",
                    sr.id,
                    f,
                    "",
                    f"{sr.source_file.original_filename} {sr.source_locator}: column for '{f}' "
                    f"not supplied by source. {note}".strip(),
                    sr.payload_sha256,
                )
            )
            continue
        out.append(
            EvidenceSpec(
                evidence_type,
                sr.id,
                header,
                raw.get(header, ""),
                f"{sr.source_file.original_filename} {sr.source_locator} · '{header}'" + (f" — {note}" if note else ""),
                sr.payload_sha256,
            )
        )
    return out


def record_evidence(ctx: EngineContext, sr_id: int, fields: list[str] | None, note: str) -> list[EvidenceSpec]:
    """Quote a specific (possibly non-applied) source record version."""
    sr = ctx.source_records.get(sr_id)
    if sr is None:
        return [EvidenceSpec("MISSING_PROVENANCE", None, None, None, note)]
    raw = ctx.raw_payload(sr)
    fmap = ctx.field_map(sr)
    out = []
    for f in fields or []:
        header = fmap.get(f)
        if header:
            out.append(
                EvidenceSpec(
                    "SOURCE_FIELD",
                    sr.id,
                    header,
                    raw.get(header, ""),
                    f"{sr.source_file.original_filename} {sr.source_locator} · '{header}' "
                    f"(rev {sr.source_revision}, {sr.source_system}) — {note}",
                    sr.payload_sha256,
                )
            )
    if not out:
        out.append(
            EvidenceSpec(
                "SOURCE_FIELD",
                sr.id,
                None,
                None,
                f"{sr.source_file.original_filename} {sr.source_locator} "
                f"(rev {sr.source_revision}, {sr.source_system}) — {note}",
                sr.payload_sha256,
            )
        )
    return out


def config_evidence(reference: str) -> EvidenceSpec:
    return EvidenceSpec("CONFIGURATION", None, None, None, reference)
