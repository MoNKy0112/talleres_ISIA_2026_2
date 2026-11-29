# Research: LangGraph Triage Agent

## Decision: Put classification behind an application port

**Decision**: Add `TriageClassifierPort.classify(incident_id, raw_text) -> TriageResult` to `src/application/ports.py`; inject an optional classifier into `IncidentService`. If omitted, the service calls the existing pure `classify_incident_report`.

**Rationale**: The service remains the shared use case, preserving existing callers and deterministic behavior while allowing outbound classifiers to be substituted. Both direct triage and full incident creation must invoke the same configured classifier.

**Alternatives considered**: Importing LangGraph from the service or domain; rejected because it reverses dependency direction and contaminates the pure domain.

## Decision: Keep a deterministic adapter and agent-owned fallback

**Decision**: Provide a `RuleBasedTriageClassifier` that wraps `classify_incident_report` and can label direct rule use as `"heuristic"` or agent-triggered fallback as `"heuristic_fallback"`. `LangGraphTriageAgent` owns fallback transitions for missing credentials, provider error/timeout, or invalid severity/team output. The composition factory uses the rule adapter when `GEMINI_API_KEY` is absent and the agent when it is present.

**Rationale**: This separates configured selection from runtime recovery, maintains compatibility defaults, and makes the fallback observable in metadata.

**Alternatives considered**: Making the domain classifier aware of AI state or exception types; rejected as domain policy must remain pure and deterministic.

## Decision: Treat semantic retrieval as optional context

**Decision**: A dedicated graph node calls the injected `IncidentSemanticSearchPort` with `only_open=False`, `limit=3`, and `min_similarity=0.45`. It includes available incident references/context in graph state; empty results or exceptions produce empty references and continue to reasoning.

**Rationale**: Retrieval informs classification without becoming a dependency for availability. It reuses the existing semantic-search contract and permits offline fakes.

**Alternatives considered**: Requiring a successful history lookup before classification or using external runbooks; rejected by the feature requirements and ADR-005.

## Decision: Validate structured model output at the adapter boundary

**Decision**: Use LangGraph `StateGraph` and `ChatGoogleGenerativeAI` with structured output constrained to the classification fields; validate severity and team against the domain literal sets and route invalid values or provider failures to the deterministic node.

**Rationale**: Structured output improves recoverability, but model responses remain untrusted at runtime. Adapter-boundary validation ensures only valid domain values become `TriageResult`.

**Alternatives considered**: Trusting provider schema enforcement alone; rejected because provider/model output can still fail or violate constraints.

## Decision: Sanitize outbound context and keep reference IDs local

**Decision**: Redact credentials, secrets, and direct identifiers in report and historical text before sending minimum necessary context to Gemini. Keep retrieved incident IDs in local graph state for the response, not in the model prompt.

**Rationale**: This implements the clarification on external data sharing while retaining useful semantic context and returned references.

**Alternatives considered**: Sending original text and identifiers; rejected due to avoidable disclosure. Sending no historical text; rejected because it removes the agreed classification context.

## Decision: Preserve inbound contracts with additive response metadata

**Decision**: Add `strategy` and `similar_incident_ids` to REST, CLI, and MCP serialized results; expose `triage_strategy` in full incident creation output while preserving existing field names/values. In the domain model use `tuple[str, ...]` and serialize it as JSON array/list.

**Rationale**: Immutable tuple representation avoids mutable defaults in a frozen domain result; conversion at inbound serialization preserves JSON conventions. Additive metadata protects Week 2 and Guided Practice Week 3 consumers.

**Alternatives considered**: Replacing or renaming existing response fields; rejected as a breaking contract change.

## Decision: Fully offline acceptance verification

**Decision**: Create `tests/test_spec_005_triage_agent.py` with five isolated BDD scenarios using a deterministic semantic-port fake and fake structured LLM; test the actual MCP tools through the MCP server's in-memory/direct invocation facilities.

**Rationale**: This verifies graph behavior, failures, and adapter parity without network, credentials, or Docker, as required by the constitution.

**Alternatives considered**: Live Gemini/embedding integration tests as required checks; rejected because external availability is nondeterministic and violates the offline gate.

## Dependency and integration findings

- Python >=3.10, LangGraph, `langchain-google-genai`, MCP, Pydantic v2, FastAPI, Typer, and pytest are already declared in `pyproject.toml`.
- `IncidentSemanticSearchPort` and `SimilarIncidentMatch` already exist. The current semantic-store adapter is PostgreSQL/pgvector-backed; its production provisioning remains outside this feature's behavioral contract.
- The default SQLite path has no semantic search adapter. The agent must tolerate an absent search port and proceed with report-only context, just as it tolerates an empty/error result.
- Existing API and MCP serialization use dataclass-to-dict conversion, making tuple-to-array conversion a serialization boundary concern to verify in acceptance tests.
- Existing inbound layer rules explicitly forbid direct LangGraph adapter imports; all production composition must occur through `src/adapters/outbound/factory.py`.

## Unresolved performance targets

No classification latency, throughput, or volume target is specified. This plan does not invent an SLO; add operational targets separately if product requirements define them.
