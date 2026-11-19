# Interview talking points

## One-liner

BuildSignal shows how I build dependable business software around messy, interconnected operational data: multi-source ingestion, relational normalisation, explicit entity resolution, deterministic versioned rules, evidence on every finding, human review and a tamper-evident audit trail, with AI as an optional, guarded helper.

## Three-minute technical and business presentation

**Problem (30 s).** On a construction project, an upcoming activity depends on records spread across systems: RFIs, submittals, procurement, deliveries, inspections, ownership, logic ties. Teams cross-check them by hand before lookahead meetings. The expensive failure is quiet: an activity looks fine because a missing or conflicting record was never noticed.

**What I built (45 s).** A local-first platform that ingests exported CSV, JSON and Excel files from different systems and normalises them into a 33-table relational model with full provenance — file, row, revision and hash for every record. A resolver connects records across systems using exact IDs, documented mappings or exact external references, and it never guesses. Ambiguity becomes a finding. Fifty-two deterministic, versioned rules produce findings with verbatim source evidence and classify each activity as Blocked, Needs Review, At Risk or Ready under a documented precedence.

**Why it's trustworthy (45 s).** It's fail-closed by design. Requirements are configured per trade, so a missing record is a finding, not a pass, and an unconfigured trade needs review. "Approved as noted" isn't treated as approval unless policy says so. Safety-critical rules are locked. Human review records follow-up, but only data or versioned configuration changes a classification. If someone resolves a finding and the data hasn't changed, it reopens. Every import, rule change and review goes into a SHA-256 hash chain that the UI can verify.

**Evidence it works (30 s).** I wrote 71 ground-truth scenarios by hand. Each one loads through the real import pipeline. All 71 pass, including all 25 critical cases, with zero false clears and 100% evidence coverage. The full demo project also matches a hand-written ground-truth file exactly. Development surfaced real defects: non-deterministic Excel generation broke idempotent re-seeding, and an AI JSON schema let the model omit fields. I fixed and documented both.

**Business framing (30 s).** The value is time recovered from manual cross-checking and earlier visibility of coordination gaps. The ROI calculator is an editable scenario model, not a promise: recovered hours are capacity, not cash, and the assumptions belong to the organisation. The product is deliberately read-only toward source systems, so it can sit beside existing tools rather than replace them.

## Likely questions

- **Why not let an LLM decide readiness?** Readiness needs to be reproducible, explainable and auditable; a rule engine gives the same answer every time and cites its inputs. AI helps where data is unstructured (field notes), and its output is validated against the source and accepted by a person.
- **How do you handle conflicting sources?** Every version is kept. Same revision with different values is a conflict: stored, not applied, raised as a finding. Higher revisions supersede; lower ones are stale. No source silently overwrites another.
- **How do you match records across systems without shared keys?** Exact canonical ID, then a documented project mapping, then an exact external reference such as a schedule ID or PO number. Each link stores its method and confidence. Two candidates means no link and a finding.
- **What does READY mean?** Only that all *configured administrative* prerequisites are documented and no warnings remain. The UI calls it "Checks satisfied", and every readiness screen carries a disclaimer.
- **How would this go to production?** SSO and per-project authorisation, PostgreSQL, scheduled ingestion from real exports or APIs, external anchoring of the audit head hash, rule calibration with superintendents on real data, and monitoring of data-quality trends.
- **How is this different from your PayOps Sentinel project?** That one centred on an MCP-based AI investigation agent. This one is centred on data integration and quality engineering: ingestion, normalisation, entity resolution, referential integrity, dependency analysis and analytics, with AI as a minor optional feature.

## Numbers to remember

33 tables · 8 import categories · 3 file formats · 52 rules (18 locked) · 7 data-quality dimensions · 71 golden scenarios (25 critical) · 0 false clears · 170 backend tests · demo: 30 activities, 5 blocked / 10 review / 5 at risk / 6 ready.
