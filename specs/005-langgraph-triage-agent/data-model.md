# Data Model: LangGraph Triage Agent

## TriageResult

Immutable domain value returned by the classifier.

| Field | Type | Default | Constraint / meaning |
|---|---|---|---|
| `incident_id` | `str` | Required | Identifier associated with the report. |
| `severity` | `SeverityLevel` | Required | One of `P0`, `P1`, `P2`, `P3`. |
| `component` | `str` | Required | IncidentOps affected component. |
| `rationale` | `str` | Required | Explanation of classification. |
| `recommended_team` | `RecommendedTeam` | Required | One of `Backend-Core`, `Platform-SRE`, `Data-DBA`, `Security-IAM`. |
| `duplicate_group_key` | `str` | Required | Component and symptom grouping key. |
| `consistency_ratio` | `float` | `1.0` | Existing compatibility field. |
| `strategy` | `str` | `"heuristic"` | `"heuristic"` for the domain default or direct/legacy rules; `"langgraph_agent"` for successful agent classification; `"heuristic_fallback"` when the factory selects rules without credentials or agent failure invokes them. |
| `similar_incident_ids` | `tuple[str, ...]` | `()` | Zero to three retrieved incident identifiers; local response references, never model input. |

The added fields follow all existing required fields and have defaults so existing constructors and earlier-week tests remain valid. `similar_incident_ids` is immutable in the domain as `tuple[str, ...] = ()`; REST/CLI/MCP serialization emits it as a JSON `list[str]`.

## Classifier ports and adapters

### `TriageClassifierPort`

Application-owned protocol with `classify(incident_id: str, raw_text: str) -> TriageResult`.

### `IncidentSemanticSearchPort`

Existing application-owned protocol. The agent uses `search_similar` with report text, `limit=3`, `only_open=False`, and `min_similarity=0.45`. Search failure/empty result is represented by no contextual matches; it does not fail classification.

### Graph state (outbound implementation detail)

Carries the incident identifier, raw report text, retrieved match context and local IDs, structured classification candidate, and fallback/error decision. The model prompt receives only sanitized minimum text and no incident IDs. This state is not exposed as a public contract.

## IncidentCreatedResult

Preserves all existing registration fields and adds classification metadata:

| Field | Type | Constraint / meaning |
|---|---|---|
| `strategy` | `str` | Internal value copied from `TriageResult.strategy`; serialized as `triage_strategy` for creation responses. |
| `similar_incident_ids` | `tuple[str, ...]` in result | Up to three semantic history references serialized as a JSON list. |

These fields are copied from the same classification used to construct/persist the incident. They do not replace duplicate-detection fields such as `is_duplicate` or `duplicate_of`.

## Inbound serialization names

- Direct triage (`TriageResponse`, CLI `triage`, MCP `triage_incident`) exposes `strategy` and `similar_incident_ids`.
- Full creation (`IncidentCreatedResponse`, CLI `create`, MCP `create_incident`) exposes `triage_strategy` and `similar_incident_ids`.
- All prior response fields remain unchanged; `similar_incident_ids` is always a JSON list, including when empty.

## Gemini input redaction

Before report or retrieved-history text is sent to any Gemini service (structured model prompt or embeddings for semantic query/indexing), replace each matched item in these categories with the literal `[REDACTED]`: API-key values, Bearer-token credentials, values in `password=...` and `secret=...` assignments, email addresses, and phone numbers (7–15 digits, allowing a leading `+`, spaces, parentheses, and hyphens). Retain historical IDs only in local result state; do not include them in the prompt or embedding text.

The LLM prompt may request structured fields using domain-provided `SeverityLevel` (`P0`–`P3`) and team-name literals (`RecommendedTeam` in the current domain model), but MUST NOT restate the deterministic severity policy. Strict literal validation uses the domain-provided values; `src/domain/triage_rules.py` and `classify_incident_report` remain the authority for deterministic policy and fallback.

## Validation and lifecycle rules

- Blank/whitespace `incident_id`, `raw_text`, or creation `title` is rejected before classifier, semantic search, or persistence is invoked.
- Direct triage classifies and returns without registering an incident.
- Full creation validates, classifies, performs existing duplicate assessment, persists one incident, and returns its classification plus classification metadata.
- Valid model output requires a supported severity and supported team; invalid values route to deterministic fallback.
- Search returns at most three matches at or above similarity 0.45 across both open and resolved history.
