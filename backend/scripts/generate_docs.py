"""Generate docs/data_dictionary.md and the rule catalogue in docs/readiness_rules.md from the code itself.

Generated documentation cannot drift from the implementation: run `uv run python scripts/generate_docs.py`.
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

import app.models  # noqa: E402,F401
from app.database import Base  # noqa: E402
from app.services.ingestion.templates import SPECS  # noqa: E402
from app.services.readiness_engine import rules as _rules  # noqa: E402,F401
from app.services.readiness_engine.catalog import RULES  # noqa: E402

DOCS = BACKEND.parent / "docs"
MARK = "<!-- GENERATED: rule catalogue (scripts/generate_docs.py) -->"


def data_dictionary() -> str:
    out = [
        "# Data dictionary",
        "",
        "Generated from the SQLAlchemy models (`backend/app/models`) by `backend/scripts/generate_docs.py`. "
        "Timestamps are naive UTC. `PK` primary key, `FK` foreign key, `UQ` unique constraint.",
        "",
    ]
    for table in sorted(Base.metadata.tables.values(), key=lambda t: t.name):
        out += [f"## `{table.name}`", ""]
        uniques = [
            ", ".join(c.name for c in con.columns)
            for con in table.constraints
            if con.__class__.__name__ == "UniqueConstraint"
        ]
        checks = [str(con.sqltext) for con in table.constraints if con.__class__.__name__ == "CheckConstraint"]
        if uniques:
            out.append("Unique: " + "; ".join(f"({u})" for u in uniques) + "  ")
        if checks:
            out.append("Check: " + "; ".join(f"`{c}`" for c in checks) + "  ")
        out += ["", "| Column | Type | Null | Keys / references |", "|---|---|---|---|"]
        for col in table.columns:
            keys = []
            if col.primary_key:
                keys.append("PK")
            for fk in col.foreign_keys:
                keys.append(f"FK → `{fk.column.table.name}.{fk.column.name}` (on delete {fk.ondelete or 'NO ACTION'})")
            if col.unique:
                keys.append("UQ")
            if col.index:
                keys.append("indexed")
            out.append(f"| `{col.name}` | {col.type} | {'yes' if col.nullable else 'no'} | {'; '.join(keys)} |")
        out.append("")
    out += [
        "## Import field mappings",
        "",
        "Source header → canonical field for each import category (also downloadable as CSV templates).",
        "",
    ]
    for spec in SPECS.values():
        out += [
            f"### {spec.label} (`{spec.record_type}`)",
            "",
            f"{spec.description} Key: `{' + '.join(spec.key_fields)}`. "
            f"Default source system `{spec.default_source_system}`.",
            "",
            "| Source header | Aliases | Canonical field | Type | Required |",
            "|---|---|---|---|---|",
        ]
        for f in spec.fields:
            out.append(
                f"| {f.header} | {', '.join(f.aliases) or '—'} | `{f.canonical}` | {f.kind}"
                f"{f' ({f.enum})' if f.enum else ''} | {'yes' if f.required else ''} |"
            )
        out.append("")
    return "\n".join(out)


def rule_catalogue() -> str:
    lines = [
        MARK,
        "",
        f"{len(RULES)} rules. 🔒 = locked safety rule (cannot be disabled; effect cannot be lowered).",
        "",
    ]
    cats: dict[str, list] = {}
    for rd in RULES.values():
        cats.setdefault(rd.category, []).append(rd)
    for cat, rds in cats.items():
        lines += [
            f"### {cat.replace('_', ' ').title()}",
            "",
            "| Code | Checks | Default severity | Default effect | Parameters |",
            "|---|---|---|---|---|",
        ]
        for rd in sorted(rds, key=lambda r: r.code):
            params = ", ".join(f"`{k}={v}`" for k, v in rd.params.items()) or "—"
            lock = " 🔒" if rd.locked else ""
            phase = "" if rd.phase == "primary" else f" *(phase: {rd.phase})*"
            lines.append(f"| `{rd.code}`{lock} | {rd.description}{phase} | {rd.severity} | {rd.effect} | {params} |")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    (DOCS / "data_dictionary.md").write_text(data_dictionary())
    rr = DOCS / "readiness_rules.md"
    text = rr.read_text()
    head = text.split(MARK)[0].rstrip()
    rr.write_text(head + "\n\n" + rule_catalogue())
    print("Generated docs/data_dictionary.md and the rule catalogue in docs/readiness_rules.md")
