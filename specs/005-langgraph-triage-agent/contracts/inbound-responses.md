# Contract: Inbound Classification Responses

All existing response fields and meanings from Week 2 and Guided Practice Week 3 remain unchanged. New metadata is additive.

## Direct triage

REST `POST /api/v1/incidents/triage`, CLI `triage`, and MCP `triage_incident` serialize:

- Existing fields: `incident_id`, `severity`, `component`, `rationale`, `recommended_team`, `duplicate_group_key`, `consistency_ratio`.
- Added fields: `strategy` and `similar_incident_ids`.

The MCP result is a JSON-compatible object; `similar_incident_ids` is an array. Direct triage does not persist an incident.

## Full incident creation

REST creation, CLI `create`, and MCP `create_incident` preserve their existing incident and duplicate-assessment fields and add:

- `triage_strategy`: the classification strategy (`heuristic`, `langgraph_agent`, or `heuristic_fallback`).
- `similar_incident_ids`: an array with zero to three history references.

Classification metadata is the metadata of the classifier result used for the created record. Existing duplicate-detection output remains separate.

## Invalid input and failures

- Blank/whitespace `incident_id` or report text is rejected before classification, semantic lookup, or storage.
- REST maps validation to HTTP 422; CLI reports an error and exits 1; MCP returns a controlled tool error.
- Model failures recover through deterministic fallback; semantic-search failures do not fail an otherwise available agent classification.
- No response contains unsanitized credentials, secrets, or direct identifiers sent to Gemini; incident IDs used for response references are not sent to Gemini.
