# AI design (optional capability)

AI is a supporting feature for **unstructured** information. It is never the source of truth: it cannot create findings, change severity, change classifications, approve anything or declare anything safe. Everything else in BuildSignal works with AI disabled (`BUILDSIGNAL_AI_ENABLED=false`) or with no model installed, and all tests run without a model.

## Runtime

- Provider: Ollama at `OLLAMA_BASE_URL` (default `http://127.0.0.1:11434`), model `OLLAMA_MODEL` (default `qwen3:8b`), `think: false`, temperature 0, fixed seed, `num_predict` cap.
- **Local-only:** the base URL must resolve to a loopback host (`127.0.0.1`, `localhost`, `::1`); anything else is rejected before any request.
- No tools, no function calling, no browsing: the model receives text and returns JSON.
- Timeout (`BUILDSIGNAL_AI_TIMEOUT_SECONDS`) and bounded retries (`BUILDSIGNAL_AI_MAX_RETRIES`); failures fall back to manual review / template output.
- No paid APIs, no remote inference, no telemetry.

## Function A — field-note extraction

Input: a fictional coordination note. Output (Pydantic `LlmExtraction`): referenced activity codes, trade, issue category, materials, dates (text + ISO), owners, verbatim supporting quotes, uncertain fields, confidence.

Guardrails (`validate_extraction`):

| Check | Failure handling |
|---|---|
| Output matches the schema | Schema-invalid → `NEEDS_MANUAL_REVIEW`, nothing stored as structured data |
| Each quote is an exact substring of the note | Invalid quotes listed; no valid quote → manual review |
| Activity codes appear in the note and exist in the project | Unknown / unsupported codes flagged |
| Dates appear in the note; ISO value valid and equal to the parsed text | Mismatches counted as unsupported claims |
| Materials and owners appear in the note | Unsupported values flagged |
| Trade normalises to a known project trade | Flagged when unknown |
| Model confidence ≥ 0.6 and no uncertain fields | Otherwise manual review |
| Instruction-like text in the note (injection heuristics) | Flagged; note is still treated purely as data |

Results are stored in `ai_extractions` as `UNVERIFIED` or `NEEDS_MANUAL_REVIEW`. A reviewer with the right role may **accept as reference** or **reject**; acceptance does not create findings or change records.

## Function B — finding explanation

Input: a deterministic finding and its evidence. Output (`LlmExplanation`): plain-language explanation, why the rule fired, missing information, cited source-record IDs, suggested *administrative* follow-up.

Guardrails: schema validation; cited IDs must be a subset of the finding's evidence; prohibited-claim patterns (e.g. "safe to", "ready to start", "can proceed", "severity should", "reclassify") cause rejection. On any failure or if the model is unavailable, a deterministic **template explanation** built from the finding is returned, labelled as such. The UI always shows the original source evidence separately and states that it is authoritative.

## Prompt-injection resistance

Notes and records are wrapped in delimiters and described as untrusted data in the system prompt; the model has no actions available; the output space is a fixed schema; every claim is checked against the note or the evidence; the result is advisory and requires human acceptance. These layers reduce, but do not eliminate, the risk of misleading text.

## Structured output

Constrained decoding uses a **strict** JSON schema derived from the Pydantic model: every property required, `$ref`s inlined, defaults removed, arrays bounded. An earlier version used Pydantic's default schema, in which defaulted fields were optional, and the model returned near-empty objects. This defect was found by the AI evaluation and fixed (see [evaluation_plan.md](evaluation_plan.md)).

## Evaluation

`make evaluate-ai` runs 10 fictional notes, reported separately from deterministic metrics, and records `NOT_RUN` when no model is available. Results from such a small synthetic set are not real-world performance estimates.
