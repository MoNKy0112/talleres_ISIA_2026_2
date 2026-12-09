"""Offline acceptance tests for Week 4 triage evaluation tooling."""

from __future__ import annotations

import json
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import get_args

import pytest
from mlflow.entities import Feedback

from evals import run_triage_eval
from evals.scorers import triage_scorers
from evals.scorers.triage_scorers import (
    build_triage_rationale_judge,
    domain_contract_and_strategy,
    severity_exact_match,
    team_exact_match,
)
from evals.seed_corpus import resolve_eval_database_url
from src.adapters.outbound.langgraph_triage_agent import LangGraphTriageAgent
from src.domain.models import SimilarIncidentMatch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = PROJECT_ROOT / "evals" / "datasets" / "triage_golden.json"
EXPECTED_CASE_IDS = {f"TRIAGE-{index:02}" for index in range(1, 11)}
ALLOWED_SEVERITIES = {"P0", "P1", "P2", "P3"}
ALLOWED_TEAMS = {
    "Backend-Core",
    "Platform-SRE",
    "Data-DBA",
    "Security-IAM",
}


def _feedback_value(feedback: Feedback) -> str:
    assert isinstance(feedback, Feedback)
    assert feedback.rationale
    return feedback.value


def test_resolve_eval_database_url_accepts_dedicated_eval_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    eval_dsn = "postgresql://user:pass@localhost:5433/incidentops_eval"
    monkeypatch.setenv("EVAL_DATABASE_URL", eval_dsn)
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql://user:pass@localhost:5432/incidentops"
    )

    assert resolve_eval_database_url() == eval_dsn


@pytest.mark.parametrize(
    "eval_dsn",
    [
        "postgresql://user:pass@localhost:5432/incidentops",
        "postgresql://user:pass@localhost:5433/incidentops_eval",
    ],
)
def test_resolve_eval_database_url_rejects_operational_or_colliding_database(
    monkeypatch: pytest.MonkeyPatch, eval_dsn: str
) -> None:
    monkeypatch.setenv("EVAL_DATABASE_URL", eval_dsn)
    if eval_dsn.endswith("/incidentops_eval"):
        monkeypatch.setenv("DATABASE_URL", eval_dsn)
    else:
        monkeypatch.setenv(
            "DATABASE_URL", "postgresql://user:pass@localhost:5432/incidentops"
        )

    with pytest.raises(ValueError):
        resolve_eval_database_url()


def test_bdd_golden_dataset_covers_severities_and_teams() -> None:
    cases = run_triage_eval.load_triage_dataset()

    assert len(cases) == 10
    assert {case["expectations"]["case_id"] for case in cases} == EXPECTED_CASE_IDS
    assert len({case["inputs"]["incident_id"] for case in cases}) == 10
    assert {case["expectations"]["severity"] for case in cases} == ALLOWED_SEVERITIES
    assert {case["expectations"]["recommended_team"] for case in cases} == ALLOWED_TEAMS
    assert Counter(case["expectations"]["expected_agent_strategy"] for case in cases) == {
        "langgraph_agent": 10
    }
    assert all(case["inputs"]["raw_text"].strip() for case in cases)
    assert len(run_triage_eval.load_triage_dataset(DATASET_PATH)) == 10


def test_golden_dataset_rejects_invalid_shape(tmp_path: Path) -> None:
    invalid_path = tmp_path / "invalid.json"
    invalid_path.write_text(json.dumps({"not": "a list"}), encoding="utf-8")

    with pytest.raises(ValueError, match="array"):
        run_triage_eval.load_triage_dataset(invalid_path)


@pytest.mark.parametrize(
    ("outputs", "expectations", "expected"),
    [
        ({"severity": "P0"}, {"severity": "P0"}, "yes"),
        ({"severity": "P1"}, {"severity": "P0"}, "no"),
        ({}, {"severity": "P0"}, "no"),
    ],
)
def test_bdd_severity_exact_match_accepts_and_rejects(
    outputs: dict, expectations: dict, expected: str
) -> None:
    assert _feedback_value(severity_exact_match(outputs, expectations)) == expected


@pytest.mark.parametrize(
    ("outputs", "expectations", "expected"),
    [
        (
            {"recommended_team": "Backend-Core"},
            {"recommended_team": "Backend-Core"},
            "yes",
        ),
        (
            {"recommended_team": "Data-DBA"},
            {"recommended_team": "Backend-Core"},
            "no",
        ),
        ({}, {"recommended_team": "Backend-Core"}, "no"),
    ],
)
def test_bdd_team_exact_match_accepts_and_rejects(
    outputs: dict, expectations: dict, expected: str
) -> None:
    assert _feedback_value(team_exact_match(outputs, expectations)) == expected


@pytest.mark.parametrize(
    ("outputs", "expected"),
    [
        (
            {
                "severity": "P0",
                "recommended_team": "Backend-Core",
                "strategy": "langgraph_agent",
            },
            "yes",
        ),
        (
            {
                "severity": "PX",
                "recommended_team": "Backend-Core",
                "strategy": "langgraph_agent",
            },
            "no",
        ),
        (
            {
                "severity": "P0",
                "recommended_team": "Unknown-Team",
                "strategy": "langgraph_agent",
            },
            "no",
        ),
        (
            {
                "severity": "P0",
                "recommended_team": "Backend-Core",
                "strategy": "heuristic_baseline",
            },
            "no",
        ),
        (
            {
                "severity": "P0",
                "recommended_team": "Backend-Core",
                "strategy": "heuristic_fallback",
            },
            "no",
        ),
    ],
)
def test_bdd_domain_contract_rejects_invalid_or_fallback_results(
    outputs: dict, expected: str
) -> None:
    feedback = domain_contract_and_strategy(
        outputs,
        {"expected_agent_strategy": "langgraph_agent"},
    )

    assert _feedback_value(feedback) == expected


def test_rationale_judge_uses_configured_model_offline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_make_judge(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(name=kwargs["name"])

    monkeypatch.setenv("GEMINI_JUDGE_MODEL", "gemini-test-model")
    monkeypatch.setattr(triage_scorers, "make_judge", fake_make_judge)

    judge = build_triage_rationale_judge()

    assert judge.name == "triage_rationale_quality"
    assert captured["model"] == "gemini:/gemini-test-model"
    assert captured["feedback_value_type"] is triage_scorers.Literal["yes", "no"]
    assert get_args(captured["feedback_value_type"]) == ("yes", "no")
    assert captured["generate_rationale_first"] is True


def test_rationale_judge_defaults_to_flash_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    monkeypatch.delenv("GEMINI_JUDGE_MODEL", raising=False)
    monkeypatch.setattr(
        triage_scorers,
        "make_judge",
        lambda **kwargs: captured.update(kwargs) or object(),
    )

    build_triage_rationale_judge()

    assert captured["model"] == "gemini:/gemini-2.5-flash"
    assert captured["name"] == "triage_rationale_quality"


class _HistorySearch:
    def __init__(self) -> None:
        self.query_text = ""

    def search_similar(self, **kwargs):
        self.query_text = kwargs["query_text"]
        return [
            SimilarIncidentMatch(
                incident_id="INC-HISTORICAL-SECRET",
                title="Checkout payment interruption",
                component="payments-gateway",
                status="OPEN",
                similarity_score=0.92,
                snippet="Retail checkout fails to charge a card.",
            )
        ]


class _StructuredFakeLlm:
    def with_structured_output(self, _schema):
        return self

    def invoke(self, _messages):
        return SimpleNamespace(
            severity="P0",
            component="payments-gateway",
            rationale="El cobro falla en checkout, igual que el síntoma histórico.",
            recommended_team="Backend-Core",
            duplicate_group_key="payments-gateway:checkout-charge-failure",
        )


def test_bdd_similar_checkout_history_supports_triage() -> None:
    semantic_search = _HistorySearch()
    agent = LangGraphTriageAgent(semantic_search, llm=_StructuredFakeLlm())

    result = agent.classify(
        "INC-LIVE-005",
        "Sigue fallando el cobro en carrito retail; el checkout no completa el pago.",
    )

    assert result.severity == "P0"
    assert result.recommended_team == "Backend-Core"
    assert result.strategy == "langgraph_agent"
    assert result.similar_incident_ids == ("INC-HISTORICAL-SECRET",)
    assert "checkout" in result.rationale.casefold()


class _Classifier:
    def __init__(self, strategy: str) -> None:
        self.strategy = strategy
        self.calls: list[tuple[str, str]] = []

    def classify(self, incident_id: str, raw_text: str):
        self.calls.append((incident_id, raw_text))
        return SimpleNamespace(
            incident_id=incident_id,
            severity="P0",
            recommended_team="Backend-Core",
            rationale="Payments gateway failure.",
            component="payments-gateway",
            strategy=self.strategy,
            similar_incident_ids=("INC-HISTORICAL-DO-NOT-LEAK",),
        )


def _install_fake_mlflow(monkeypatch: pytest.MonkeyPatch, calls: list) -> None:
    monkeypatch.setattr(run_triage_eval.mlflow, "set_tracking_uri", lambda uri: None)
    monkeypatch.setattr(run_triage_eval.mlflow, "set_experiment", lambda name: None)
    monkeypatch.setattr(
        run_triage_eval.mlflow,
        "start_run",
        lambda run_name: calls.append(("start", run_name)) or nullcontext(),
    )
    monkeypatch.setattr(run_triage_eval.mlflow, "log_params", lambda params: None)

    def fake_evaluate(*, data, predict_fn, scorers):
        calls.append(("evaluate", data, list(scorers)))
        prediction = predict_fn(**data[0]["inputs"])
        calls.append(("prediction", prediction))
        return SimpleNamespace(metrics={"informational_metric": 0.75})

    monkeypatch.setattr(run_triage_eval, "evaluate", fake_evaluate)


def test_bdd_comparison_uses_named_runs_and_eval_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list = []
    classifiers: dict[str, _Classifier] = {}
    dataset = run_triage_eval.load_triage_dataset()
    eval_dsn = "postgresql://user:pass@localhost:5433/incidentops_eval"

    _install_fake_mlflow(monkeypatch, calls)
    monkeypatch.setattr(run_triage_eval, "resolve_eval_database_url", lambda: eval_dsn)
    monkeypatch.setattr(run_triage_eval, "prepare_eval_environment", lambda: ["INC-1001"])

    def fake_make_classifier(kind: str, dsn: str):
        assert dsn == eval_dsn
        classifier = _Classifier(
            "heuristic" if kind == "baseline" else "langgraph_agent"
        )
        classifiers[kind] = classifier
        return object(), classifier

    monkeypatch.setattr(run_triage_eval, "_make_classifier", fake_make_classifier)
    monkeypatch.setattr(run_triage_eval, "load_triage_dataset", lambda: dataset)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    results = run_triage_eval.run_comparison(skip_judge=True)

    run_names = [item[1] for item in calls if item[0] == "start"]
    evaluations = [item for item in calls if item[0] == "evaluate"]
    assert run_names == ["triage_rules_baseline", "triage_langgraph_agent"]
    assert results[0][0] == run_names[0]
    assert results[1][0] == run_names[1]
    assert evaluations[0][1] is evaluations[1][1] is dataset
    assert len(evaluations[0][1]) == len(evaluations[1][1]) == 10
    assert "domain_contract_and_strategy" in {
        scorer.name for scorer in evaluations[1][2]
    }
    assert not any("rationale" in scorer.name for scorer in evaluations[1][2])
    assert classifiers["baseline"].calls[0][0] == "INC-1001"


def test_bdd_skip_judge_keeps_deterministic_scorers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list = []
    dataset = run_triage_eval.load_triage_dataset()
    _install_fake_mlflow(monkeypatch, calls)
    monkeypatch.setattr(
        run_triage_eval, "resolve_eval_database_url", lambda: "postgresql://host/db_eval"
    )
    monkeypatch.setattr(run_triage_eval, "prepare_eval_environment", lambda: [])
    monkeypatch.setattr(
        run_triage_eval,
        "_make_classifier",
        lambda kind, dsn: (object(), _Classifier("langgraph_agent")),
    )
    monkeypatch.setattr(run_triage_eval, "load_triage_dataset", lambda: dataset)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    run_triage_eval.run_comparison(skip_judge=True)

    agent_scorers = [
        entry[2] for entry in calls if entry[0] == "evaluate"
    ][1]
    names = {scorer.name for scorer in agent_scorers}
    assert {
        "severity_exact_match",
        "team_exact_match",
        "domain_contract_and_strategy",
    } <= names
    assert "triage_rationale_quality" not in names


def test_runner_redacts_model_inputs_and_omits_historical_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: dict[str, object] = {}
    classifier = _Classifier("langgraph_agent")
    monkeypatch.setattr(run_triage_eval, "_active_classifier", classifier)
    monkeypatch.setattr(run_triage_eval, "_active_classifier_kind", "agent")
    raw_text = (
        "API_KEY=AIza123456789012345678901234 Bearer "
        "header.payload.signature password=hunter2 user@example.com "
        "+1 555 123 4567"
    )

    output = run_triage_eval.predict_fn("INC-1001", raw_text)

    assert "[REDACTED]" in classifier.calls[0][1]
    assert "hunter2" not in classifier.calls[0][1]
    assert "header.payload.signature" not in classifier.calls[0][1]
    assert "user@example.com" not in classifier.calls[0][1]
    assert "+1 555" not in classifier.calls[0][1]
    assert "similar_incident_ids" not in output
    assert "INC-HISTORICAL-DO-NOT-LEAK" not in repr(output)
    observed["rationale"] = output["rationale"]
    assert observed["rationale"]
