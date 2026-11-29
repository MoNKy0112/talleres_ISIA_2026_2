# Contract: Triage Classifier

## Application port

`TriageClassifierPort.classify(incident_id: str, raw_text: str) -> TriageResult`

`IncidentService` accepts an optional classifier. With no injected classifier, it delegates to the deterministic `classify_incident_report` function. Both `triage_incident` and `create_incident` use the selected classifier after input validation.

## Result contract

| Attribute | Domain type | Values |
|---|---|---|
| `strategy` | `str` | `"heuristic"`, `"langgraph_agent"`, `"heuristic_fallback"` |
| `similar_incident_ids` | `tuple[str, ...]` | Zero to three IDs; serialized as a JSON array. |

Other existing classification fields remain unchanged. Direct/default rule-based results use `"heuristic"`. A successful agent result uses `"langgraph_agent"`. Any deterministic classification invoked by the agent due to absent credentials, provider error/timeout, or invalid severity/team uses `"heuristic_fallback"`.

## Semantic context contract

Before reasoning, the graph's `retrieve_similar_incidents` node queries registered incident history via `IncidentSemanticSearchPort` with:

```text
only_open=False
limit=3
min_similarity=0.45
```

It may use retrieved history to inform component, recommended team, and duplicate group key. Empty results, absent search capability, or search exceptions do not abort classification. No playbook or runbook source is consulted. IDs are retained locally for `similar_incident_ids` and omitted from the Gemini prompt.

## Failure behavior

The graph conditionally routes to deterministic classification if `GEMINI_API_KEY` is absent, Gemini errors/times out, or the candidate severity/team is outside domain-supported literals. Search errors alone continue to the reasoning node. Invalid inbound text is rejected before classifier invocation.
