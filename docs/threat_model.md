# Threat model

Scope: a single-user or small-team local deployment of the prototype, processing exported construction records. Method: assets → entry points → threats (STRIDE-style) → mitigations → residual risk.

## Assets

1. Integrity of readiness classifications and findings (a wrong READY is the most harmful outcome).
2. Integrity and provenance of imported records.
3. The audit history of who did what.
4. Confidentiality of uploaded project data (synthetic in the demo, potentially sensitive in real use).
5. Availability of the local service.

## Entry points

File uploads · JSON API · rule and requirement-profile configuration · review actions · field-note text sent to the local model · the optional static UI route · the local database file.

## Threats and mitigations

| # | Threat | Mitigation | Residual risk |
|---|---|---|---|
| T1 | **False clear**: missing, unknown or ambiguous data makes an activity look READY | Requirement profiles; `*_REQUIRED_MISSING`, `REQUIREMENT_PROFILE_MISSING`, unknown-status rules; ambiguity never linked; locked rules; evaluation gate with 0 false clears | Profiles can be configured wrongly by an authorised user (audited, versioned) |
| T2 | Silent overwrite / tampering of records through re-imports | Revision policy (conflicts and stale versions stored, not applied); file-hash idempotency; all versions retained | A higher fabricated revision *will* be applied — source systems are trusted as authoritative for their own records |
| T3 | Malicious file (zip bomb, macro, formula, binary disguised as CSV, path traversal name) | Allow-list, size cap, signature checks, macro rejection, formulas not evaluated, read-only parsing, UUID storage names, row cap | openpyxl/zip parsing of hostile files is not sandboxed; a size cap limits but does not eliminate decompression cost |
| T4 | Spreadsheet formula injection in exports | Cell prefixing on all CSV exports | Other export formats are not provided |
| T5 | SQL injection | ORM parameterisation only | — |
| T6 | Information disclosure via errors | Sanitised handlers, no stack traces, no echo of submitted values | Server logs contain exception traces (local only) |
| T7 | Unauthorised actions | Server-side role checks for every write | **Identity is simulated**: anyone who can reach the API can claim any demo user. Real deployments need authentication (SSO) and per-project authorisation |
| T8 | Repudiation / undetected history edits | Hash-chained audit with verification; sequence-gap detection | Tamper-*evident* only: someone with database write access can rewrite events and recompute all hashes. External anchoring (publishing head hashes, WORM storage) would be needed |
| T9 | Prompt injection through field notes or record text | Notes delimited as untrusted data; no tools; schema-constrained output; quotes/IDs/dates verified; injection heuristics flag notes; AI cannot create findings or change classifications; human acceptance required | Heuristics are incomplete; a model may still produce misleading but schema-valid text — which is why it is labelled unverified and never authoritative |
| T10 | Data exfiltration through AI | Loopback-only host validation; no network tools | A compromised local Ollama installation is outside BuildSignal's control |
| T11 | Cross-origin requests from other sites | CORS allow-list of local origins; no cookies used | A local process can still call the API directly |
| T12 | Denial of service | Upload size and row caps; pagination; model timeouts and token caps | No rate limiting; single-process SQLite |
| T13 | Confidential data at rest | Synthetic data; `backend/data` git-ignored | No encryption at rest; rely on OS disk encryption |
| T14 | Path traversal via static UI or docs routes | Paths resolved and checked to stay inside `frontend/dist` / repository; doc slugs restricted | — |

## Remaining limitations

No authentication, no per-project authorisation, no encryption at rest, no rate limiting, no malware scanning of uploads, tamper-evident rather than tamper-proof audit, and the AI heuristics are not a complete defence. These are appropriate for a local, synthetic-data prototype and are listed as prerequisites for any real deployment in [limitations.md](limitations.md).
