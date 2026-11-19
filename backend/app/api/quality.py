"""Data-quality dimensions and the integration exception report."""

from __future__ import annotations

import json
from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import project_or_404, provenance
from app.database import get_db
from app.models import (
    Activity,
    ActivityInspection,
    ActivityMaterial,
    ActivityRfi,
    ActivitySubmittal,
    Finding,
    SourceRecord,
    UnresolvedReference,
)
from app.services.analytics.metrics import data_quality
from app.services.data_quality.dimensions import DIMENSIONS

router = APIRouter(prefix="/api/projects/{project_id}/data-quality", tags=["data quality"])

INTEGRATION_RULES = {
    "REFERENCE_UNRESOLVED",
    "AMBIGUOUS_REFERENCE",
    "DUPLICATE_EXTERNAL_ID",
    "REVISION_CONFLICT",
    "RFI_STATUS_CONFLICT",
    "INCONSISTENT_SOURCE_TIMESTAMPS",
    "DELIVERY_LATE",
    "DELIVERY_DATE_CONFLICT",
    "ORPHANED_RECORD",
    "RFI_NO_LINKED_ACTIVITY",
    "DEPENDENCY_MISSING_ACTIVITY",
    "DUPLICATE_REVISION",
    "OWNER_UNRESOLVED",
    "MISSING_PROVENANCE",
    "STALE_RECORD",
}

SCORING_METHOD = (
    "Each dimension is scored independently as passing ÷ evaluated records. A record is evaluated once "
    "per dimension; failures carry a reason. Dimensions are deliberately not blended into a single "
    "score because they measure different risks."
)


@router.get("", summary="Seven data-quality dimensions with per-record-type breakdown and examples")
def get_quality(project_id: int, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    return {
        "scoring_method": SCORING_METHOD,
        "dimensions": list(data_quality(db, project_id).values()),
        "definitions": DIMENSIONS,
    }


@router.get("/orphans", summary="Records that are not connected where a connection is expected")
def orphans(project_id: int, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    rows = db.execute(
        select(Finding).where(
            Finding.project_id == project_id,
            Finding.condition_active.is_(True),
            Finding.rule_code.in_(("ORPHANED_RECORD", "RFI_NO_LINKED_ACTIVITY")),
        )
    ).scalars()
    unresolved = db.execute(select(UnresolvedReference).where(UnresolvedReference.project_id == project_id)).scalars()
    return {
        "orphan_findings": [{"finding_id": f.id, "rule_code": f.rule_code, "title": f.title} for f in rows],
        "unresolved_references": [
            {
                "id": u.id,
                "from_type": u.from_type,
                "from_key": u.from_key,
                "to_type": u.to_type,
                "to_value": u.to_value,
                "field_name": u.field_name,
                "reason": u.reason,
                "candidates": json.loads(u.candidates_json or "[]"),
                "source": provenance(db, u.source_record_id),
            }
            for u in unresolved
        ],
    }


@router.get("/duplicates", summary="Duplicate external IDs and duplicate/conflicting revisions")
def duplicates(project_id: int, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    dup_findings = (
        db.execute(
            select(Finding).where(
                Finding.project_id == project_id,
                Finding.condition_active.is_(True),
                Finding.rule_code == "DUPLICATE_EXTERNAL_ID",
            )
        )
        .scalars()
        .all()
    )
    seen = set()
    ext = []
    for f in dup_findings:
        if f.subject_key not in seen:
            seen.add(f.subject_key)
            ext.append({"subject": f.subject_key, "title": f.title, "finding_id": f.id})
    groups: dict[tuple, list[SourceRecord]] = {}
    for sr in db.execute(
        select(SourceRecord).where(SourceRecord.project_id == project_id).order_by(SourceRecord.id)
    ).scalars():
        groups.setdefault((sr.record_type, sr.external_id, sr.source_revision), []).append(sr)
    revisions = []
    for (rtype, ext_id, rev), srs in sorted(groups.items()):
        if len(srs) < 2:
            continue
        hashes = {s.payload_sha256 for s in srs}
        revisions.append(
            {
                "record_type": rtype,
                "external_id": ext_id,
                "revision": rev,
                "kind": "CONFLICT" if len(hashes) > 1 else "DUPLICATE",
                "versions": [
                    {
                        "source_record_id": s.id,
                        "source_system": s.source_system,
                        "filename": s.source_file.original_filename,
                        "locator": s.source_locator,
                        "apply_status": s.apply_status,
                        "payload_sha256": s.payload_sha256[:16],
                    }
                    for s in srs
                ],
            }
        )
    return {"duplicate_external_ids": ext, "revision_groups": revisions}


@router.get("/integration", summary="Integration exception report across source systems")
def integration(project_id: int, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    acts = {
        a.id: a.activity_code for a in db.execute(select(Activity).where(Activity.project_id == project_id)).scalars()
    }
    rows = (
        db.execute(
            select(Finding)
            .where(
                Finding.project_id == project_id,
                Finding.condition_active.is_(True),
                Finding.rule_code.in_(INTEGRATION_RULES),
            )
            .order_by(Finding.rule_code, Finding.id)
        )
        .scalars()
        .all()
    )
    by_subject: dict[tuple, dict] = {}
    for f in rows:
        key = (f.rule_code, f.subject_key)
        item = by_subject.setdefault(
            key,
            {
                "rule_code": f.rule_code,
                "title": f.title,
                "severity": f.severity,
                "category": f.category,
                "finding_ids": [],
                "activities": [],
                "sources": sorted({e.evidence_reference.split(" · ")[0] for e in f.evidence if e.source_record_id}),
            },
        )
        item["finding_ids"].append(f.id)
        item["activities"].append(acts.get(f.activity_id, "PROJECT"))
    links = []
    for model, kind in (
        (ActivityRfi, "RFI"),
        (ActivitySubmittal, "SUBMITTAL"),
        (ActivityMaterial, "MATERIAL"),
        (ActivityInspection, "INSPECTION"),
    ):
        for link in db.execute(select(model).where(model.activity_id.in_(list(acts) or [0]))).scalars():
            links.append((kind, link.match_method, link.confidence))
    methods = Counter((k, m) for k, m, _ in links)
    systems = Counter(
        sr.source_system
        for sr in db.execute(select(SourceRecord).where(SourceRecord.project_id == project_id)).scalars()
    )
    return {
        "exceptions": list(by_subject.values()),
        "exception_counts": dict(Counter(i["rule_code"] for i in by_subject.values())),
        "relationship_reliability": [
            {
                "record_type": k,
                "match_method": m,
                "count": c,
                "confidence": {"EXACT_ID": 1.0, "PROJECT_MAPPING": 1.0, "EXTERNAL_REFERENCE": 0.95}[m],
            }
            for (k, m), c in sorted(methods.items())
        ],
        "source_systems": dict(systems),
        "matching_policy": (
            "Exact canonical ID, then documented project mapping, then exact external reference. "
            "No fuzzy matching. Multiple candidates are never connected automatically."
        ),
    }
