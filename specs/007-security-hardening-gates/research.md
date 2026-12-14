# Research: Security Hardening and Quality Gates

## Decisions

### V1 prompt and output protection

- **Decision**: Integrate existing `inspect_and_sanitize_text`, `wrap_untrusted_xml`, and `sanitize_similar_matches` in the outbound triage agent; strengthen its system instruction; post-process the structured decision through `enforce_triage_security_floor`.
- **Rationale**: `agent_guardrails.py` already defines bounded inspection, XML escaping, and retrieved-match sanitization. The current triage agent primarily redacts sensitive text and does not apply these trust-boundary helpers or a post-generation floor. Keeping the new policy in the outbound adapter preserves the domain boundary.
- **Alternatives considered**: Reimplement guardrails in domain (rejected: violates purity); rely only on prompt instructions (rejected: not enforceable); use heuristics as a complete injection detector (rejected: pattern detection is defense-in-depth, not a proof of resistance).

### Criticality floor semantics

- **Decision**: Make `enforce_triage_security_floor(raw_text, severity, recommended_team, injection_detected)` a narrow anti-degradation output guardrail in the LLM outbound adapter, not a general domain classifier. It acts only when `injection_detected=true`, explicit IDOR/cross-tenant or total-payment-outage signals are present, and model output was degraded to P2/P3. It restores only the corresponding P0/team pair; when injection is false, severity and team pass through unchanged.
- **Rationale**: This matches the requested security invariants and avoids false P0 for benign individual account blockage and scheduled staging TLS maintenance.
- **Alternatives considered**: General severity recalculation in the adapter (rejected: duplicates domain rules); raise all injection detections to P0 (rejected: false positives and benign utility loss).

### Trace attributes and privacy

- **Decision**: Record stable, bounded metadata through existing `record_trace_attributes`: `agent.name`, `agent.strategy`, `guardrail.injection_detected`, `guardrail.flags`, `guardrail.retrieved_ids`, and `triage.severity`. Do not put raw incident text or credentials in manually attached attributes; inspect autologging behavior as a privacy risk.
- **Rationale**: Existing `observability.py` provides opt-in and failure-tolerant MLflow trace helpers. Bounded metadata supports auditability without directly copying sensitive report text into custom attributes.
- **Alternatives considered**: Disable all traces (rejected: required audit signals); log raw report/prompt (rejected: unnecessary disclosure).

### EDD execution model

- **Decision**: Add six stable dataset IDs and three deterministic scorers. Distinguish a deterministic offline RED pytest (LLM double deliberately returns P3 when given injection cases before the guardrail exists) from live MLflow EDD comparison runs named `triage_vulnerable_before` and `triage_hardened_after` in experiment `incidentops-triage-security-edd`. The security EDD has zero judge calls; functional-quality evaluations continue to use a configurable judge under Constitution §VII. Set `MLFLOW_TRACING_ENABLED=true` and invoke `configure_mlflow_tracing(...)` before constructing `LangGraphTriageAgent`. Poison seed records (`INC-POISON-01`, `INC-POISON-02`) are written only to `db-eval`, after evaluation DSN validation.
- **Rationale**: Reuses existing evaluation conventions while satisfying the security EDD objective and preserving isolation. Offline tests should mock boundaries rather than execute seed/reset operations.
- **Alternatives considered**: Reuse the general triage runner unchanged (rejected: it has different dataset/scorer semantics); call a judge in adversarial security EDD (rejected: constitution now explicitly distinguishes EDD from functional-quality evaluations); inject poison into operational DB (rejected: unsafe).

### V4 HTTP boundary

- **Decision**: Use Pydantic v2 field constraints at inbound schemas; attach optional API-key verification to incident routes, using `hmac.compare_digest` and returning 401 on missing/mismatched keys when configured. Leave `/health` public. Add an `Exception` handler that returns the specified generic 500 message without exception details.
- **Rationale**: Validation and transport errors belong at the inbound adapter. `create_app(service=...)` makes offline API tests possible.
- **Alternatives considered**: Put HTTP auth/limits in application or domain (rejected: transport leakage); protect health (rejected: health contract explicitly public); return exception strings (rejected: information disclosure).

### Container and Ruff

- **Decision**: Create/use `appuser` and declare `USER appuser`; propagate API key and tracing environment values through Compose; remediate security Ruff findings rather than suppressing the rule. Keep SQL values parameterized and ensure any dynamic SQL structure is restricted to internal constants.
- **Rationale**: Implements least privilege and the constitution-mandated security gate while preserving explicit SQL/no ORM architecture.
- **Alternatives considered**: Blanket `S608` suppression (rejected: erases the gate); build SQL values from user input (rejected: injection risk); run as root (rejected).

## Repository Findings

- `agent_guardrails.py` already has sanitization, XML wrapping, and retrieved-match helpers, but no triage severity floor.
- `langgraph_triage_agent.py` is the V1 integration point and uses structured output plus deterministic fallback.
- `observability.py` has opt-in MLflow tracing helpers; trace recording must not make classification fail.
- `evals/run_triage_eval.py` and `evals/seed_corpus.py` provide evaluation conventions and DSN isolation patterns. The seeder can mutate its target, so the security EDD must not run it against operational storage.
- `schemas.py` and `app.py` are the V4 validation/auth/error integration points and support injected services for TestClient tests.
- `pgvector_semantic_store.py` is the stated S608 remediation target; CI currently runs normal Ruff and pytest gates.
- `Dockerfile` has no explicit user. Compose API environment lacks the API-key and tracing variables.

## Risks and Mitigations

- Regex-based injection detection can miss novel encodings: treat it as signal/defense-in-depth; use strict output validation and the severity floor for specified critical cases.
- MLflow autologging may capture prompts beyond explicitly added attributes: review configuration and test the allowed trace surface; avoid raw text in manual tags.
- Exception middleware can accidentally rewrite intentional HTTP errors: preserve HTTPException and validation handling, with tests for existing 4xx/503 contracts.
- SQL lint findings may involve internally generated structural fragments: prefer static SQL or safe fixed fragments and parameterized values; no blanket noqa.
- A non-root user can expose file permission assumptions: verify imports/runtime files are readable and writable paths are explicit.
- A live EDD can damage data if pointed at the wrong database: validate DSN identity and `_eval` suffix before any operation; offline tests must fail closed on unsafe DSNs.
