# Implementation Plan: LangGraph Triage Agent

**Branch**: `005-langgraph-triage-agent` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification at `specs/005-langgraph-triage-agent/spec.md`

## Summary

Add an injectable `TriageClassifierPort` to the shared application service, preserve a pure deterministic domain baseline, and compose an outbound LangGraph classifier when Gemini credentials are configured. When `GEMINI_API_KEY` is absent, the factory injects `RuleBasedTriageClassifier` in fallback mode and its results use `strategy="heuristic_fallback"`; `"heuristic"` remains the domain default and direct/legacy rule-call value. The graph retrieves up to three similar registered incidents as optional context, redacts defined sensitive data before sending text to Gemini, requests structured output constrained to domain-provided literals without duplicating deterministic severity policy, validates those literals, and routes failures to deterministic classification. Direct-triage responses expose `strategy`; creation responses expose `triage_strategy`; both expose `similar_incident_ids` as JSON lists. Existing response fields remain unchanged. Offline BDD tests use deterministic semantic-search and LLM doubles, including direct MCP tool-call parity.

## Technical Context

**Language/Version**: Python >=3.10

**Primary Dependencies**: Existing FastAPI, Pydantic v2, Typer, MCP, LangGraph, `langchain-google-genai`, pytest; no new dependency planned.

**Storage**: Existing repository abstraction; PostgreSQL/pgvector semantic search where configured. Classifier behavior remains usable without a semantic-search adapter.

**Testing**: pytest, fully offline; deterministic fakes for `IncidentSemanticSearchPort` and structured LLM behavior.

**Target Platform**: Existing Python API/CLI/MCP runtime.

**Project Type**: Hexagonal backend service with REST, CLI, and MCP inbound adapters.

**Performance Goals**: No latency or throughput target is defined by the specification; no new performance SLO is introduced by this plan.

**Constraints**: Domain remains framework- and infrastructure-free; all classification channels use the shared service; AI and semantic-search failures cannot prevent classification; only sanitized minimum context is sent to Gemini; offline test suite requires no API credentials, network, or Docker.

**Scale/Scope**: One report per classification call; retrieve at most three similar incidents at similarity >=0.45, including open and resolved records. No additional data-volume target is specified.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle / gate | Initial status | Design constraint |
|---|---|---|
| Pure deterministic domain | PASS | Extend `TriageResult` only with standard-library types/defaults; preserve `classify_incident_report`; no AI, MCP, framework, storage, or application imports. |
| Strict hexagonal boundaries | PASS | Define classifier/search protocols in `src/application/ports.py`; implement AI and rule-classifier adapters in outbound; inject ports into `IncidentService`; compose concrete adapters in outbound factory. |
| Shared use cases and adapter parity | PASS | REST, CLI, MCP triage and creation delegate to `IncidentService`; serializers only map fields. |
| Replaceable persistence | PASS | Semantic search remains behind the existing port; do not add database logic to domain/application/inbound layers. |
| Offline verifiable quality | PASS | BDD and MCP tests use fakes; no live Gemini, embeddings, PostgreSQL, or Docker requirement in standard test suite. |
| AI fallback | PASS | Graph has explicit conditional routing to deterministic fallback; factory selects `RuleBasedTriageClassifier` in `"heuristic_fallback"` mode when key is absent; missing/failed semantic retrieval alone does not cause classifier fallback. |
| Ruff import boundaries | PASS WITH VERIFICATION | Existing hierarchical `ruff.toml` bans cover domain/application/inbound imports; run `uv run ruff check src/` after implementation and confirm outbound imports remain legal. |
| Backward compatibility | PASS | New domain fields have defaults; response additions are additive; preserve prior Week 2 / Guided Practice Week 3 fields and semantics. |

No constitution exception is requested.

## Project Structure

### Documentation (this feature)

```text
specs/005-langgraph-triage-agent/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── triage-classifier.md
│   └── inbound-responses.md
└── tasks.md                 # created later by /speckit.tasks
```

### Source Code (repository root)

```text
src/
├── domain/
│   ├── models.py                          # extend TriageResult with defaulted metadata
│   └── triage_rules.py                    # unchanged deterministic rule authority
├── application/
│   ├── ports.py                           # classifier protocol
│   └── services.py                        # optional injected classifier used by triage/create
└── adapters/
    ├── inbound/
    │   ├── api/{schemas.py,app.py}        # additive response fields
    │   ├── cli.py                         # factory composition and JSON output
    │   └── mcp_server.py                  # response parity and tool documentation
    └── outbound/
        ├── langgraph_triage_agent.py      # rule adapter and LangGraph adapter; no policy duplication
        └── factory.py                     # credential-aware classifier composition

tests/
└── test_spec_005_triage_agent.py          # five offline BDD scenarios, including MCP parity
```

**Structure Decision**: Extend the existing single Python service and its established hexagonal layers. Keep all model/provider orchestration in outbound adapters, and expose behavior through existing application use cases and inbound channels.

## Complexity Tracking

No constitution violations or additional architectural layers are proposed.

## Constitution Check (post-design)

| Gate | Result |
|---|---|
| Pure deterministic domain and backward-compatible result defaults | PASS |
| Classifier and semantic search dependencies flow through application ports | PASS |
| REST, CLI, and MCP share the same application use cases | PASS |
| AI/search failures preserve availability and fallback rules | PASS |
| Sanitized external model context and no external playbooks/runbooks | PASS |
| Severity policy remains authoritative in `src/domain/triage_rules.py` and is not duplicated in the LLM prompt | PASS |
| Direct triage uses `strategy`; creation uses `triage_strategy`; both serialize similar IDs as JSON lists | PASS |
| Offline BDD/test doubles and direct MCP parity | PASS |
| Ruff boundary configuration and static verification | PASS, pending implementation verification |

Design is ready for task breakdown. The only implementation-time verification is running the stated lint and offline test gates.
