"""Source-to-canonical mapping specifications for every import category.

Each external header maps to exactly one canonical field. Aliases are explicit and documented; there is
no fuzzy header matching. The specs also drive downloadable templates and the import preview.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class FieldSpec:
    canonical: str
    header: str
    kind: str  # text | date | datetime | int | decimal | bool | enum | list | trade
    required: bool = False
    aliases: tuple[str, ...] = ()
    enum: str | None = None
    description: str = ""
    example: str = ""


@dataclass(frozen=True)
class RecordTypeSpec:
    record_type: str
    label: str
    key_fields: tuple[str, ...]
    default_source_system: str
    description: str
    fields: tuple[FieldSpec, ...] = field(default_factory=tuple)

    def field(self, canonical: str) -> FieldSpec:
        for f in self.fields:
            if f.canonical == canonical:
                return f
        raise KeyError(canonical)


REVISION = FieldSpec(
    "source_revision",
    "Revision",
    "int",
    aliases=("Rev", "Source Revision", "Version"),
    description="Revision number from the source system (higher supersedes lower)",
    example="0",
)
TIMESTAMP = FieldSpec(
    "source_timestamp",
    "Last Modified",
    "datetime",
    aliases=("Updated At", "Source Timestamp", "Modified", "Last Updated"),
    description="When the source system last modified the record (ISO-8601)",
    example="2026-11-12T14:30:00Z",
)

SPECS: dict[str, RecordTypeSpec] = {
    "activities": RecordTypeSpec(
        "activities",
        "Project activities",
        ("activity_code",),
        "SCHEDULE_EXPORT",
        "Schedule activities exported from a scheduling tool.",
        (
            FieldSpec(
                "activity_code",
                "Activity ID",
                "text",
                True,
                ("Activity Code", "Task ID"),
                description="Unique activity identifier",
                example="ACT-104",
            ),
            FieldSpec(
                "description",
                "Description",
                "text",
                True,
                ("Activity Name", "Task Name"),
                example="Level 4 mechanical equipment installation",
            ),
            FieldSpec("trade_type", "Trade", "trade", False, ("Trade Type",), example="MECHANICAL"),
            FieldSpec("area_code", "Area Code", "text", False, ("Work Area", "Location Code"), example="WA-L4"),
            FieldSpec(
                "trade_partner_code",
                "Company",
                "text",
                False,
                ("Trade Partner", "Subcontractor Code"),
                description="Trade partner company code",
                example="TP-03",
            ),
            FieldSpec(
                "owner_email",
                "Owner Email",
                "text",
                False,
                ("Responsible Owner", "Owner"),
                example="j.reyes@example.com",
            ),
            FieldSpec("planned_start", "Start", "date", False, ("Task Start", "Planned Start"), example="2026-11-19"),
            FieldSpec(
                "planned_finish", "Finish", "date", False, ("Task Finish", "Planned Finish"), example="2026-11-28"
            ),
            FieldSpec("actual_start", "Actual Start", "date", example=""),
            FieldSpec("actual_finish", "Actual Finish", "date", example=""),
            FieldSpec("status", "Status", "enum", True, ("Activity Status",), "activity_status", example="Not Started"),
            FieldSpec("priority", "Priority", "enum", False, (), "priority", example="Critical"),
            FieldSpec(
                "external_schedule_id", "Schedule ID", "text", False, ("P6 ID", "Schedule Activity ID"), example="A1040"
            ),
            FieldSpec(
                "constraint_rfis",
                "Constraint RFIs",
                "list",
                False,
                ("Linked RFIs",),
                description="RFIs the schedule lists as constraints (semicolon separated)",
                example="RFI-042",
            ),
            REVISION,
            TIMESTAMP,
        ),
    ),
    "rfis": RecordTypeSpec(
        "rfis",
        "Requests for Information",
        ("rfi_number",),
        "RFI_LOG",
        "RFI log export.",
        (
            FieldSpec("rfi_number", "RFI Number", "text", True, ("RFI #", "RFI ID"), example="RFI-042"),
            FieldSpec("subject", "Subject", "text", True, ("Title",), example="AHU-4 support steel conflict"),
            FieldSpec("description", "Description", "text", False, ("Question",), example=""),
            FieldSpec("status", "Status", "enum", True, (), "rfi_status", example="Open"),
            FieldSpec("priority", "Priority", "enum", False, (), "priority", example="High"),
            FieldSpec("submitted_date", "Submitted Date", "date", False, ("Date Initiated",), example="2026-11-09"),
            FieldSpec("due_date", "Due Date", "date", False, ("Response Due",), example="2026-11-17"),
            FieldSpec("response_date", "Response Date", "date", False, ("Answered Date",), example=""),
            FieldSpec(
                "responsible_party",
                "Responsible Party",
                "text",
                False,
                ("Ball In Court", "Assignee"),
                example="Structural Engineer of Record",
            ),
            FieldSpec("blocks_work", "Blocks Work", "bool", False, ("Work Stopping", "Schedule Impact"), example="Yes"),
            FieldSpec("related_activities", "Related Activities", "list", False, ("Activity IDs",), example="ACT-104"),
            FieldSpec("external_reference", "External Reference", "text", False, ("System ID",), example="RL-10042"),
            REVISION,
            TIMESTAMP,
        ),
    ),
    "submittals": RecordTypeSpec(
        "submittals",
        "Submittals and approvals",
        ("submittal_number",),
        "SUBMITTAL_LOG",
        "Submittal log export. The revision column is both the domain revision and the source revision.",
        (
            FieldSpec(
                "submittal_number", "Submittal Number", "text", True, ("Submittal #", "Submittal ID"), example="SUB-019"
            ),
            FieldSpec("title", "Title", "text", True, ("Description",), example="AHU-4A/4B product data"),
            FieldSpec(
                "specification_section", "Spec Section", "text", False, ("Specification Section",), example="23 73 13"
            ),
            FieldSpec("revision", "Revision", "int", True, ("Rev",), example="1"),
            FieldSpec("status", "Status", "enum", True, ("Review Status",), "submittal_status", example="Under Review"),
            FieldSpec("submitted_date", "Submitted Date", "date", example="2026-11-02"),
            FieldSpec("required_date", "Required Date", "date", False, ("Approval Needed By",), example="2026-11-14"),
            FieldSpec("review_date", "Review Date", "date", False, ("Returned Date",), example=""),
            FieldSpec("reviewer", "Reviewer", "text", False, ("Ball In Court",), example="MEP Engineer of Record"),
            FieldSpec("related_activities", "Related Activities", "list", False, ("Activity IDs",), example="ACT-104"),
            FieldSpec("external_reference", "External Reference", "text", example="SL-2019"),
            TIMESTAMP,
        ),
    ),
    "materials": RecordTypeSpec(
        "materials",
        "Material orders",
        ("material_code",),
        "PROCUREMENT",
        "Procurement / material order log.",
        (
            FieldSpec("material_code", "Material Code", "text", True, ("Material ID", "Item Code"), example="MAT-007"),
            FieldSpec("description", "Description", "text", True, ("Item",), example="Air handling units AHU-4A/4B"),
            FieldSpec("supplier", "Supplier", "text", example="Fictional Air Systems Co."),
            FieldSpec("quantity", "Quantity", "decimal", False, ("Qty Ordered",), example="2"),
            FieldSpec("unit", "Unit", "text", False, ("UOM",), example="EA"),
            FieldSpec(
                "required_date", "Required On Site", "date", False, ("Need By", "ROS Date"), example="2026-11-18"
            ),
            FieldSpec("criticality", "Criticality", "enum", False, (), "criticality", example="High"),
            FieldSpec("related_activities", "Related Activities", "list", False, ("Activity IDs",), example="ACT-104"),
            FieldSpec(
                "submittal_number", "Submittal Ref", "text", False, ("Released Against Submittal",), example="SUB-019"
            ),
            FieldSpec("submittal_revision", "Submittal Rev", "int", example="1"),
            FieldSpec(
                "external_reference", "PO Number", "text", False, ("External Reference", "PO"), example="PO-4410"
            ),
            REVISION,
            TIMESTAMP,
        ),
    ),
    "deliveries": RecordTypeSpec(
        "deliveries",
        "Delivery updates",
        ("delivery_code",),
        "LOGISTICS",
        "Logistics / delivery tracker.",
        (
            FieldSpec("delivery_code", "Delivery ID", "text", True, ("Delivery Code",), example="DEL-007"),
            FieldSpec(
                "material_ref",
                "Material Ref",
                "text",
                True,
                ("Material Code", "Material"),
                description="Material code, documented project alias, or PO number",
                example="MAT-007",
            ),
            FieldSpec(
                "expected_delivery_date",
                "Expected Date",
                "date",
                False,
                ("ETA", "Expected Delivery"),
                example="2026-11-25",
            ),
            FieldSpec("actual_delivery_date", "Actual Date", "date", False, ("Received Date",), example=""),
            FieldSpec(
                "delivery_status", "Status", "enum", True, ("Delivery Status",), "delivery_status", example="In Transit"
            ),
            FieldSpec("quantity_received", "Qty Received", "decimal", False, ("Quantity Received",), example="0"),
            FieldSpec("delivery_reference", "Delivery Reference", "text", False, ("ASN", "BOL"), example="ASN-88231"),
            REVISION,
            TIMESTAMP,
        ),
    ),
    "inspections": RecordTypeSpec(
        "inspections",
        "Inspections",
        ("inspection_code",),
        "QA_QC",
        "QA/QC inspection log.",
        (
            FieldSpec("inspection_code", "Inspection ID", "text", True, ("Inspection Code",), example="INS-004"),
            FieldSpec(
                "inspection_type", "Type", "text", True, ("Inspection Type",), example="Above-ceiling inspection"
            ),
            FieldSpec("area_code", "Area Code", "text", False, ("Work Area",), example="WA-L2"),
            FieldSpec("required_date", "Required Date", "date", example="2026-11-20"),
            FieldSpec("scheduled_date", "Scheduled Date", "date", example="2026-11-19"),
            FieldSpec("completed_date", "Completed Date", "date", example=""),
            FieldSpec("status", "Status", "enum", True, (), "inspection_status", example="Scheduled"),
            FieldSpec("result", "Result", "enum", False, (), "inspection_result", example=""),
            FieldSpec("inspector", "Inspector", "text", example="Third-party inspector (fictional)"),
            FieldSpec("related_activities", "Related Activities", "list", False, ("Activity IDs",), example="ACT-118"),
            REVISION,
            TIMESTAMP,
        ),
    ),
    "dependencies": RecordTypeSpec(
        "dependencies",
        "Activity dependencies",
        ("predecessor", "successor"),
        "SCHEDULE_EXPORT",
        "Schedule logic ties. Finish-to-start (FS) relationships are evaluated by the dependency rules.",
        (
            FieldSpec("predecessor", "Predecessor", "text", True, ("Predecessor ID",), example="ACT-102"),
            FieldSpec("successor", "Successor", "text", True, ("Successor ID",), example="ACT-104"),
            FieldSpec(
                "dependency_type", "Type", "enum", False, ("Relationship Type",), "dependency_type", example="FS"
            ),
            REVISION,
            TIMESTAMP,
        ),
    ),
    "trade_partners": RecordTypeSpec(
        "trade_partners",
        "Trade partner records",
        ("external_reference",),
        "PROJECT_DIRECTORY",
        "Trade partner directory export.",
        (
            FieldSpec("external_reference", "Company Code", "text", True, ("Vendor ID",), example="TP-03"),
            FieldSpec("company_name", "Company Name", "text", True, ("Company",), example="Northshore Mechanical"),
            FieldSpec("trade_type", "Trade", "trade", False, (), example="MECHANICAL"),
            FieldSpec("status", "Status", "enum", True, (), "partner_status", example="Active"),
            REVISION,
            TIMESTAMP,
        ),
    ),
}


def _norm_header(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(header).strip().lower()).strip()


@dataclass
class HeaderMapping:
    mapped: dict[str, str]  # source header -> canonical field
    methods: dict[str, str]  # source header -> EXACT | ALIAS
    unmapped: list[str]
    missing_required: list[str]  # canonical fields with no matching header
    duplicate_targets: list[str]

    def as_dict(self) -> dict:
        return {
            "mapped": [
                {"source_header": h, "canonical_field": c, "method": self.methods[h]} for h, c in self.mapped.items()
            ],
            "unmapped_headers": self.unmapped,
            "missing_required_fields": self.missing_required,
            "duplicate_targets": self.duplicate_targets,
        }


def map_headers(spec: RecordTypeSpec, headers: list[str]) -> HeaderMapping:
    lookup: dict[str, tuple[str, str]] = {}
    for f in spec.fields:
        lookup[_norm_header(f.header)] = (f.canonical, "EXACT")
        for alias in f.aliases:
            lookup.setdefault(_norm_header(alias), (f.canonical, "ALIAS"))
    mapped: dict[str, str] = {}
    methods: dict[str, str] = {}
    unmapped: list[str] = []
    seen_targets: dict[str, str] = {}
    duplicates: list[str] = []
    for h in headers:
        hit = lookup.get(_norm_header(h))
        if not hit:
            unmapped.append(h)
            continue
        canonical, method = hit
        if canonical in seen_targets:
            duplicates.append(canonical)
            continue
        seen_targets[canonical] = h
        mapped[h] = canonical
        methods[h] = method
    missing = [f.canonical for f in spec.fields if f.required and f.canonical not in seen_targets]
    return HeaderMapping(mapped, methods, unmapped, missing, duplicates)


def template_csv(record_type: str) -> str:
    spec = SPECS[record_type]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([f.header for f in spec.fields])
    writer.writerow([f.example for f in spec.fields])
    return buf.getvalue()


def spec_as_dict(spec: RecordTypeSpec) -> dict:
    return {
        "record_type": spec.record_type,
        "label": spec.label,
        "description": spec.description,
        "key_fields": list(spec.key_fields),
        "default_source_system": spec.default_source_system,
        "fields": [
            {
                "canonical_field": f.canonical,
                "header": f.header,
                "aliases": list(f.aliases),
                "type": f.kind,
                "required": f.required,
                "enum": f.enum,
                "description": f.description,
                "example": f.example,
            }
            for f in spec.fields
        ],
    }
