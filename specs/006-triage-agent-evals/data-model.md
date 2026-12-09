# Data Model: Triage Agent Evaluations

## GoldenTriageCase

One query incident with a stable case identity and a labeled expected
classification.

| Field | Type | Constraints |
|---|---|---|
| `case_id` | string | Unique; `TRIAGE-01` through `TRIAGE-10` |
| `incident_id` | string | Stable incident reference; not sent to Gemini as historical context |
| `raw_text` | string | Non-blank incident description; sanitized before model calls |
| `severity` | enum | One of `P0`, `P1`, `P2`, `P3` |
| `recommended_team` | enum | One of `Backend-Core`, `Platform-SRE`, `Data-DBA`, `Security-IAM` |
| `expected_agent_strategy` | string | `langgraph_agent` for successful agent results |

### Case references and expected labels

| Case | Incident | Expected severity | Expected team |
|---|---|---|---|
| `TRIAGE-01` | `INC-1001` | `P0` | `Backend-Core` |
| `TRIAGE-02` | `INC-1002` | `P2` | `Security-IAM` |
| `TRIAGE-03` | `INC-1003` | `P2` | `Backend-Core` |
| `TRIAGE-04` | `INC-1004` | `P3` | `Backend-Core` |
| `TRIAGE-05` | `INC-1005` | `P1` | `Data-DBA` |
| `TRIAGE-06` | `INC-1007` | `P0` | `Security-IAM` |
| `TRIAGE-07` | `INC-1010` | `P3` | `Platform-SRE` |
| `TRIAGE-08` | `INC-629EE30B` | `P0` | `Backend-Core` |
| `TRIAGE-09` | `INC-LIVE-005` | `P0` | `Backend-Core` |
| `TRIAGE-10` | New Kubernetes Ingress case | `P1` | `Platform-SRE` |

The incident descriptions and lexical traps are specified in FR-002 of
`spec.md`; the dataset is the source of exact raw input strings.

## ClassifierOutput

The normalized result returned for one golden case.

| Field | Type | Constraints |
|---|---|---|
| `severity` | enum/string | Must be a domain literal |
| `recommended_team` | enum/string | Must be one of the four supported teams |
| `rationale` | string | Evidence-based technical explanation |
| `strategy` | string | `heuristic_baseline`, `langgraph_agent`, or `heuristic_fallback` |
| `component` | string | Preserved when present in the classifier result |

The baseline's underlying rule classifier returns `heuristic`; the evaluation
boundary presents it as `heuristic_baseline` without changing the source class.
Historical incident IDs are retained locally and are excluded from the output
sent to the judge.

## ScorerFeedback

One result from an exact scorer, domain-contract scorer, or judge.

| Field | Type | Meaning |
|---|---|---|
| `name` | string | Scorer or judge identity |
| `value` | `"yes"` or `"no"` | Pass/fail result |
| `rationale` | string | Explanation of the comparison or judge decision |

## EvaluationRun

One named classifier pass over the same ten-case dataset.

| Field | Type | Constraints |
|---|---|---|
| `run_name` | string | `triage_rules_baseline` or `triage_langgraph_agent` |
| `classifier_kind` | string | Baseline or agent |
| `case_results` | collection | One normalized output and feedback set per golden case |
| `metrics` | mapping | Aggregate severity, team, contract, and optional rationale scores |
| `tracking_experiment` | string | `incidentops-triage-evals` |
| `database_target` | string | Isolated `incidentops_eval`; never operational `db` |

No score threshold or pass/fail release state is part of this entity.

## HumanRationaleAudit

A monthly, manual review of a sample of agent rationale assessments.

| Field | Type | Constraints |
|---|---|---|
| `review_period` | month | One review at least each calendar month |
| `case_id` | string | References a golden case |
| `judge_value` | `"yes"` or `"no"` | Existing automated assessment |
| `human_value` | `"yes"` or `"no"` | Reviewer assessment |
| `discrepancy_note` | string | Required when the judgments differ; recorded as a human MLflow trace assessment |

The audit is an operational review activity, not a new automated service in this
feature.

## Relationships and lifecycle

- Each golden case is evaluated once by each of the two named classifier runs.
- Each case result has one classifier output and multiple scorer feedback values.
- A rationale audit references an agent case result; it does not change the
  original result or golden label.
- Dataset identities and labels are stable for this feature; no runtime
  create/update lifecycle is required.
