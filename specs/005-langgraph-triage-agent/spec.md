# Feature Specification: LangGraph Triage Agent

**Feature Branch**: `005-langgraph-triage-agent`

**Created**: 2026-11-28

**Status**: Implemented

**Input**: User description: Understand incident reports beyond literal keywords, use similar historical incidents as context, and continue responding if the AI service fails.

## Clarifications

### Session 2026-11-28

- Q: Should `"heuristic"` be a third valid `strategy` value for legacy/default results, in addition to `"langgraph_agent"` and `"heuristic_fallback"`? → `"heuristic"` is the domain default and compatibility value, including direct/legacy rule-classifier calls; `"langgraph_agent"` identifies successful agent classification; `"heuristic_fallback"` identifies deterministic classification selected by the composition factory without credentials or invoked after agent failure.
- Q: What incident information may be sent to Google Gemini for classification? → Before sending report or historical text, replace API keys, Bearer tokens, values in `password=...` or `secret=...`, email addresses, and phone numbers with `[REDACTED]`; send only the minimum necessary sanitized context, and keep historical incident IDs local for result references.

## User Scenarios & Testing

### User Story 1 - Accurate classification with historical context (Priority: P1)

Support teams need reports classified according to the actual impact and likely cause, even when reporters describe the problem in unfamiliar words. Similar past incidents provide useful context without replacing the current report.

**Why this priority**: Incorrect severity or routing can delay response to a critical outage or security incident.

**Independent Test**: Submit a paraphrased report and a report with relevant incident history; verify the classification and returned context.

**Acceptance Scenarios**:

1. **Given** checkout is completely unable to collect card payments, and the report contains neither “502” nor “urgente”, **When** the report is submitted for direct triage, **Then** it is classified as `P0`, assigned to `payments-gateway` and `Backend-Core`, and returned with `strategy="langgraph_agent"`.
2. **Given** the incident history contains similar open and resolved payment incidents, **When** the agent retrieves context before classifying through `retrieve_similar_incidents` with `only_open=False`, `limit=3`, and `min_similarity=0.45`, **Then** it uses up to three returned incidents as reference for `component`, `recommended_team`, and `duplicate_group_key`; **And** it returns their IDs in `similar_incident_ids` without consulting external playbooks or runbooks.
3. **Given** the history search returns no similar incident or fails, **When** a valid report is classified, **Then** the agent continues using the report text, returns a classification and an empty `similar_incident_ids` list, and does not abort solely because of the history search result.
4. **Given** the report or a historical incident contains an API key, Bearer token, `password=...`, `secret=...`, email address, or phone number, **When** its text is sent to Google Gemini, **Then** each matching secret or direct identifier is replaced by `[REDACTED]` and only the minimum necessary sanitized context is sent; **And** historical IDs remain available as result references without being sent to the model.

---

### User Story 2 - Reliable response when intelligent classification is unavailable (Priority: P1)

Support teams need a valid classification even when the intelligent service cannot be used.

**Why this priority**: Classification must remain available during provider outages, exhausted quotas, invalid model responses, or missing credentials.

**Independent Test**: Simulate each unavailable or invalid model condition and verify that the report receives a valid deterministic classification without an AI-service error.

**Acceptance Scenarios**:

1. **Given** `GEMINI_API_KEY` is absent, Gemini returns an error or times out, or the agent produces a severity or team outside the valid literals, **When** an incident report is classified, **Then** `RuleBasedTriageClassifier` classifies it through `classify_incident_report` and returns valid severity, component, responsible team, and correlation key with `strategy="heuristic_fallback"`; **And** the caller receives a classification rather than an AI-service failure.
2. **Given** a caller uses `RuleBasedTriageClassifier` directly or constructs a domain result without specifying a strategy, **When** the classification is returned, **Then** `strategy` defaults to `"heuristic"` and `similar_incident_ids` defaults to an empty tuple in the domain, serialized as an empty JSON list.

---

### User Story 3 - Consistent and safe classification across channels (Priority: P1)

Reporters and support staff need the same classification behavior through REST, the terminal, and MCP, while invalid reports are rejected before processing or registration.

**Why this priority**: Different entry points must not produce contradictory decisions or persist incomplete reports.

**Independent Test**: Submit equivalent valid and invalid reports through the supported interfaces and compare their business results and errors.

**Acceptance Scenarios**:

1. **Given** `incident_id` or `raw_text` is empty or contains only spaces, **When** the report is submitted through REST, CLI, or MCP, **Then** it is rejected before invoking the agent, searching history, or storing an incident; **And** REST returns `422`, CLI exits with code `1`, and MCP returns a controlled tool error.
2. **Given** the same valid report is submitted through `POST /api/v1/incidents/triage`, CLI `triage`, or MCP `triage_incident`, **When** each channel processes it through the shared `IncidentService`, **Then** existing fields remain available with additive `strategy` and `similar_incident_ids`; **And** when submitted through REST, CLI `create`, or MCP `create_incident`, existing creation fields remain available with additive `triage_strategy` and `similar_incident_ids`; **And** full creation registers the incident while direct triage does not.

---

### Edge Cases

- No similar historical incident is available: the system still returns a classification and an empty `similar_incident_ids` list.
- More than three similar incidents are available: no more than three IDs are returned.
- A report or historical excerpt contains an API key, Bearer token, `password=...`, `secret=...`, email address, or phone number: each matching value is replaced by `[REDACTED]` before text is sent to Google Gemini, while the incident reference remains available to the caller.
- A word indicating urgency, such as “hoy”, appears without evidence of broad impact: urgency alone does not determine a service-wide severity.
- The report describes a cross-organization data exposure without using a standard security keyword: the impact is still recognized and routed appropriately.
- The history service is unavailable or returns no matches: the agent continues with the report text and returns no similar IDs; deterministic fallback is reserved for missing AI credentials, AI errors/timeouts, or invalid severity/team values.

## Requirements

### Functional Requirements

- **FR-001**: The system MUST classify the reported impact and problem meaning rather than rely solely on literal keywords.
- **FR-002**: The system MUST provide severity, affected component, responsible team, and correlation key for a valid report.
- **FR-003**: Domain `TriageResult` MUST define `strategy: str = "heuristic"` and immutable `similar_incident_ids: tuple[str, ...] = ()`. Direct-triage JSON from REST, CLI, and MCP MUST expose `strategy` and `similar_incident_ids` as a JSON list; full-creation JSON MUST expose the same strategy value under `triage_strategy` and `similar_incident_ids` as a JSON list. `"langgraph_agent"` identifies successful agent classification; `"heuristic_fallback"` identifies deterministic classification selected by the factory when Gemini credentials are absent or invoked after agent failure; `"heuristic"` is reserved for the domain default and direct/legacy deterministic use.
- **FR-004**: Before classification, the agent MUST retrieve similar registered incidents, including open and resolved records, through a dedicated `retrieve_similar_incidents` step using `only_open=False`, `limit=3`, and `min_similarity=0.45`; the returned IDs MUST be limited to three and may inform `component`, `recommended_team`, and `duplicate_group_key`.
- **FR-005**: Historical incident retrieval MUST NOT use external playbooks or runbooks. If retrieval returns no matches or fails, classification MUST continue from the report text without aborting solely because of retrieval.
- **FR-006**: If `GEMINI_API_KEY` is absent, the AI provider errors or times out, or the agent returns severity/team values outside the valid domain `SeverityLevel`/`TeamName` literals (`RecommendedTeam` in the current domain model), the system MUST use `RuleBasedTriageClassifier` through `classify_incident_report` and return `strategy="heuristic_fallback"` with valid classification fields. The composition factory MUST select this fallback mode when credentials are absent.
- **FR-007**: When `RuleBasedTriageClassifier` is invoked directly in compatibility mode, or a domain result is created without an explicit strategy, `strategy` MUST be `"heuristic"`; absent historical references MUST be represented by an empty domain tuple and serialized JSON list.
- **FR-008**: The system MUST reject blank or whitespace-only `incident_id` and `raw_text` before invoking the agent, retrieving history, or storing an incident, with the specified REST, CLI, and MCP error behavior.
- **FR-009**: REST, CLI, MCP `triage_incident`, and MCP `create_incident` MUST use the shared `IncidentService` classification behavior and preserve all Week 2 and Guided Practice Week 3 response fields; direct triage MUST expose `strategy`, full creation MUST expose `triage_strategy`, and both MUST expose `similar_incident_ids`.
- **FR-010**: Direct triage MUST NOT register an incident; full incident creation MUST register it after successful validation.
- **FR-011**: Before report or historical text is sent to any Google Gemini service, including structured classification prompts and embeddings used for semantic search or indexing, the system MUST replace API keys, Bearer tokens, values in `password=...` or `secret=...`, email addresses, and phone numbers with `[REDACTED]`, and send only the minimum necessary sanitized context; historical incident IDs MUST remain available as response references without being sent to the model or embedding service.

### Key Entities

- **Incident report**: A reporter’s description, identifier, and (for full registration) title, used to determine impact and routing.
- **Historical incident reference**: An earlier incident relevant to understanding the current report, represented to the caller by its ID.
- **Classification result**: The incident’s severity, affected component, responsible team, correlation key, strategy used, and similar historical incident IDs. `TriageResult.similar_incident_ids` is a tuple in the domain and a JSON list in REST, CLI, and MCP output.
- **Strategy**: `"heuristic"` for the default or direct deterministic classification, `"langgraph_agent"` for an agent-produced classification, or `"heuristic_fallback"` when deterministic classification is invoked as an agent fallback.

## Success Criteria

### Measurable Outcomes

- **SC-001**: The paraphrased total checkout payment outage scenario is returned as `P0`, `payments-gateway`, and `Backend-Core`, without requiring “502” or “urgente”.
- **SC-002**: Every result returns zero to three `similar_incident_ids` from open or resolved incident history, and an empty or unavailable history does not prevent classification.
- **SC-003**: All specified AI failure conditions return a valid deterministic classification with `strategy="heuristic_fallback"` rather than an AI-service error.
- **SC-004**: All blank-input cases are rejected before classification or registration, with the specified result for each channel.
- **SC-005**: Equivalent reports submitted through REST, CLI, and MCP preserve the Week 2 and Guided Practice Week 3 fields and return equivalent classifications plus the new strategy and history fields.
- **SC-006**: Direct triage creates zero incident records; a successful full-creation request creates exactly one.
- **SC-007**: Direct deterministic classification defaults to `strategy="heuristic"`; agent classification and its deterministic fallback are distinguishable as `"langgraph_agent"` and `"heuristic_fallback"`.
- **SC-008**: In every tested Gemini request, including prompt and embedding requests, API keys, Bearer tokens, `password=...`, `secret=...`, email addresses, and phone numbers in source text are replaced by `[REDACTED]`, while classification remains available.

## Assumptions

- A complete inability to collect card payments in checkout represents a global outage of a critical service and therefore maps to `P0`.
- Historical context is limited to incidents available in the organization’s incident history; the system does not query external playbooks or runbooks.
- The similar-incident list is empty when no relevant historical incident is available.
- `strategy` and `similar_incident_ids` are additive response fields; existing response fields and their meanings remain unchanged.
- `"heuristic"` is reserved for the domain default and direct/legacy deterministic calls; the factory selects `"heuristic_fallback"` when `GEMINI_API_KEY` is absent, and agent-produced classifications and runtime fallbacks use their explicit labels.
- Gemini failure, missing credentials, or invalid severity/team values are handled by the deterministic baseline without requiring the caller to retry through another channel.
- A failed or empty history lookup does not itself trigger deterministic fallback; the agent continues with the report text when AI classification remains available.
- Report and historical text are sanitized using the explicit redaction categories in FR-011 before any Gemini prompt or embedding request; historical incident IDs remain local references.
