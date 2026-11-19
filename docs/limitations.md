# Limitations

Stated plainly so nothing is presented as more than it is.

## Product scope

- **Decision support only.** BuildSignal does not authorise work, establish safety, verify field conditions or replace a superintendent's judgment.
- **No live integrations.** Data arrives as exported CSV/JSON/XLSX files. There is no connection to any scheduling, project-management, document-management or procurement product, and none is claimed.
- **Synthetic data.** All demo data is fictional. Rules and thresholds were designed against that dataset and the golden scenarios; behaviour on real exports is untested.
- **No delay prediction.** The engine detects configured record conditions; it does not forecast schedule outcomes.

## Engineering

- **Authentication is simulated.** Demo users are selected in the UI and sent in a header; there is no login, SSO or per-project authorisation.
- **Single-process, local-first.** SQLite by default with no rate limiting and no encryption at rest. PostgreSQL works through the configurable URL, but the test suite runs on SQLite; PostgreSQL has not been exercised in this environment.
- **Docker files were written but not run here.** The Docker daemon was not running on the build machine, so `docker compose up` is untested.
- **Dependency rules evaluate finish-to-start ties only** (other types are stored and loop-checked). There is no critical-path or float calculation.
- **Requirement profiles are per trade**, not per activity type or work package.
- **Stale and timestamp checks** depend on source systems supplying sensible `Last Modified` values.
- **The audit chain is tamper-evident, not tamper-proof**; external anchoring is not implemented.
- **Frontend tests** are a production build/type-check and a small optional Playwright smoke suite; there are no component unit tests.
- **The browser bundle is one ~820 kB chunk** (no code splitting); acceptable locally, worth splitting for remote use.

## AI

- Optional, and limited to extraction and explanation. The AI golden set is 10 synthetic notes, so the recorded metrics (e.g. trade accuracy 30% with `qwen3:8b`) say nothing reliable about real-world performance.
- Injection defences are heuristic plus structural (no tools, schema, verification, human acceptance); they reduce but do not eliminate risk.

## Evaluation

- 71/71 golden scenarios and an exact seed match show that the implementation matches its specification. The scenarios were written alongside the rules, so they cannot reveal misunderstandings shared by both.

## Future integration opportunities (not implemented)

Live scheduling / project-management / document-management APIs, BIM model linkage, computer vision, predictive schedule models, subcontractor portals, mobile app, notifications, enterprise SSO and multi-tenant deployment.
