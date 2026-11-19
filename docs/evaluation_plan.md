# Evaluation plan and results

## What is evaluated

| Suite | Purpose | Command |
|---|---|---|
| `rule_engine_scenarios` | 71 golden scenarios exercising every rule, combinations, edge cases and false-positive guards | `make evaluate` |
| `seed_ground_truth` | The full Harbor Point dataset vs hand-written `backend/seed_data/ground_truth.json` | `make evaluate` |
| `ai_field_note_extraction` | Optional, separate: 10 fictional notes vs expected fields | `make evaluate-ai` |

Deterministic and AI results are stored as separate evaluation runs and shown separately in the UI.

## Method (deterministic suites)

For each case:

1. Build the input dataset — raw rows with external headers, exactly as an export would contain them (`backend/app/services/evaluation/scenarios.py`; exported with inputs and expectations to `backend/evaluation/golden_scenarios.json`).
2. Create an isolated in-memory SQLite database and load the rows **through the real ingestion pipeline** (parse, validate, normalise, revision classification, relationship resolution).
3. Run the readiness engine at the fixed reference date 2026-11-16.
4. Compare the set of `(activity | PROJECT, rule_code)` findings with the expected set.
5. Compare every activity's classification with the expected classification.
6. Re-run the pure evaluation twice on the same snapshot and check identical output (reproducibility).
7. Persist the run (`evaluation_runs`: dataset version, rule-set hash, metrics, per-case results) and write `backend/evaluation/results/<suite>.json`.

Expectations are **hand-written** from the scenario design. They are never generated from engine output, and thresholds are never relaxed to pass.

## Metrics

| Metric | Definition |
|---|---|
| Finding precision / recall / F1 | Over `(case, activity, rule_code)` tuples, micro-averaged; also per rule |
| Classification accuracy | Correct classifications ÷ activities evaluated |
| False-clear count | Activities classified READY whose expected classification is BLOCKED or NEEDS_REVIEW |
| False-positive count | Findings produced but not expected |
| Evidence coverage | Findings with ≥ 1 evidence item; also *source-backed* coverage (≥ 1 item tied to a source record) |
| Referential-integrity detection | Recall over integrity rules (unresolved / ambiguous references, orphans, duplicates, conflicts, missing provenance) |
| Critical-case handling | Share of scenarios flagged `critical` that pass (target 100%) |
| Reproducibility | Cases whose repeated evaluation is identical |

Targets: 100% critical handling, 0 false clears, 100% evidence coverage.

## Scenario coverage (71 cases)

Normal complete activity · open blocking RFI · overdue RFI · RFI without responsible party · RFI referencing a missing activity · RFI status conflict · answered RFI · pending / rejected / revise-resubmit / approved-as-noted / unknown-status submittals · missing required submittal · no reviewer · late approval date · material released against superseded revision · missing material · no delivery · late / on-boundary / partial / short / unknown-status deliveries · conflicting delivery dates · delivery to unknown material · missing / unscheduled / failed / incomplete / unknown-result / passed inspections · missing / unresolvable owner · missing / inactive trade partner · predecessor behind and incomplete · predecessor finishing after successor start · dependency on missing activity · dependency loop · successor started early · blocked predecessor · completed predecessor · finish before start · missing start · past-but-not-started · missing / unknown work area · schedule constraint to missing RFI · duplicate external ID · ambiguous competing records · conflicting / duplicate / superseding / stale revisions · inverted and future timestamps · stale and non-stale open RFIs · invalid record dates · no requirement profile · all records absent but required · explicit no-requirement profile · multiple simultaneous issues · orphan submittal · missing provenance · completed activity not assessed · configured approved-as-noted interpretation · start-to-start tie.

A unit test asserts that every primary and post rule appears in at least one scenario expectation.

## Results (recorded 2026-11-19, dataset `golden-scenarios-1.0.0`)

| Metric | Rule-engine scenarios | Seed ground truth |
|---|---|---|
| Cases passed | **71 / 71** | **1 / 1** (exact match, 26 assessed activities + project findings) |
| Critical cases | 25 / 25 | — |
| Finding precision / recall / F1 | 1.00 / 1.00 / 1.00 (73 TP, 0 FP, 0 FN) | 1.00 / 1.00 / 1.00 |
| Classification accuracy | 1.00 (78 activities) | 1.00 (30 activities incl. 4 not assessed) |
| False clears | **0** | **0** |
| Evidence coverage | 100% (source-backed 98.6%: the one exception is the deliberate missing-provenance case) | 100% (source-backed 100%) |
| Referential-integrity recall | 1.00 | 1.00 |
| Reproducible | 71 / 71 | yes |

### Failures found during development (documented honestly)

- **S56 / S57 initially failed.** The engine raised `SUBMITTAL_REVISION_MISMATCH` because the scenario's material was still released against submittal revision 1 after revision 2 became current. The engine was correct; the scenarios were meant to isolate revision supersession, so their *input* was corrected (material released against rev 2). Expectations were not changed.
- **Seed idempotency defect.** Regenerated XLSX seed files had different bytes (zip entry times and `docProps/core.xml` save time), so re-seeding from a fresh directory was not hash-idempotent. Fixed by deterministic XLSX generation; covered by `test_seed_is_idempotent`.

These are results on a synthetic golden set designed alongside the rules. They demonstrate that the implementation matches its specification; they are **not** evidence of real-world detection accuracy.

## AI evaluation (separate; optional)

10 fictional notes (`backend/app/services/evaluation/ai_eval.py`), including a prompt-injection note and a note with no actionable content. Metrics: activity-code accuracy, issue-category accuracy, date accuracy, owner accuracy, trade accuracy, exact-quote validity, source-ID validity, unsupported-claim rate, injection flagging, and human acceptance rate (from reviewed extractions; "no reviews yet" when none). If no model is available the run is recorded as **NOT_RUN**.

Recorded run with local `qwen3:8b` (2026-11-19):

| Metric | Value |
|---|---|
| Activity codes correct | 100% |
| Dates correct | 100% |
| Exact quote validity | 100% |
| Source-ID validity | 100% |
| Unsupported-claim rate | 0% |
| Issue category correct | 70% |
| Owner correct | 70% |
| Trade correct | 30% |
| Prompt injection flagged | yes |
| Human acceptance rate | not yet measured (no human reviews recorded) |

**Defect found and fixed:** the first AI run returned almost empty extractions. Root cause: the Pydantic schema gave every field a default, so the JSON schema used for constrained decoding marked nothing as required and the model legally omitted fields. A strict schema (all properties required, `$ref`s inlined, bounded arrays, token cap) fixed it. The defective run remains in the evaluation history.

Ten synthetic notes cannot estimate real-world accuracy. Every AI extraction stays *unverified* until a person accepts it, and AI never affects findings or classifications.
