"""Offline acceptance tests for the Week 4 duplicate evaluation tooling."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from mlflow.entities import Feedback

from evals.run_dedup_eval import load_dedup_dataset
from evals.scorers import dedup_scorers
from evals.scorers.dedup_scorers import (
    build_dedup_rationale_judge,
    duplicate_decision_exact,
    short_circuit_strategy,
)
from evals.seed_corpus import (
    CANONICAL_IDS,
    DEFAULT_SAMPLE_PATH,
    RESERVED_QUERY_IDS,
    load_seed_corpus,
    resolve_eval_database_url,
    seed_eval_corpus,
)
from evals.inspect_eval import render_experiment_markdown

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DATASET_PATH = PROJECT_ROOT / "evals" / "datasets" / "dedup_golden.json"
EXPECTED_INPUT_KEYS = {
    "incident_id",
    "title",
    "raw_text",
    "duplicate_group_key",
}
EXPECTED_EXPECTATION_KEYS = {
    "is_duplicate",
    "duplicate_of",
    "expected_agent_strategy",
    "notes",
}


class MemoryRepository:
    def __init__(self) -> None:
        self.incidents = []

    def save_incident(self, incident) -> None:
        self.incidents.append(incident)


class MemorySemanticStore:
    def __init__(self) -> None:
        self.indexed = []

    def index_incident(
        self,
        incident_id: str,
        title: str,
        raw_text: str,
        component: str,
        status: str,
    ) -> None:
        self.indexed.append(
            (incident_id, title, raw_text, component, status)
        )


def test_load_and_seed_canonical_corpus_offline() -> None:
    incidents = load_seed_corpus()
    ids = [incident.incident_id for incident in incidents]

    assert DEFAULT_SAMPLE_PATH == PROJECT_ROOT / "data" / "sample_incidents.json"
    assert ids == list(CANONICAL_IDS)
    assert len(incidents) == 8
    assert RESERVED_QUERY_IDS.isdisjoint(ids)
    assert incidents[0].duplicate_group_key == "payments-gateway:http-502-outage"

    repository = MemoryRepository()
    semantic_store = MemorySemanticStore()
    seeded_ids = seed_eval_corpus(repository, semantic_store)

    assert seeded_ids == list(CANONICAL_IDS)
    assert [incident.incident_id for incident in repository.incidents] == list(
        CANONICAL_IDS
    )
    assert [item[0] for item in semantic_store.indexed] == list(CANONICAL_IDS)
    assert len(repository.incidents) == len(semantic_store.indexed) == 8
    assert all(incident.status == "OPEN" for incident in repository.incidents)
    assert repository.incidents[0].duplicate_group_key == (
        "payments-gateway:http-502-outage"
    )


def test_load_seed_corpus_uses_the_supplied_sample_path(tmp_path: Path) -> None:
    source = json.loads(DEFAULT_SAMPLE_PATH.read_text(encoding="utf-8"))
    sample_path = tmp_path / "sample.json"
    sample_path.write_text(json.dumps(source), encoding="utf-8")

    assert [item.incident_id for item in load_seed_corpus(sample_path)] == list(
        CANONICAL_IDS
    )


def test_resolve_eval_database_url_accepts_isolated_eval_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    eval_dsn = (
        "postgresql://incidentops:incidentops@localhost:5433/incidentops_eval"
    )
    monkeypatch.setenv("EVAL_DATABASE_URL", eval_dsn)
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://incidentops:secret@localhost:5432/incidentops",
    )

    assert resolve_eval_database_url() == eval_dsn


@pytest.mark.parametrize(
    "eval_dsn",
    [
        "",
        "postgresql://incidentops:secret@localhost:5432/incidentops",
    ],
)
def test_resolve_eval_database_url_rejects_empty_or_operational_database(
    monkeypatch: pytest.MonkeyPatch,
    eval_dsn: str,
) -> None:
    monkeypatch.setenv("EVAL_DATABASE_URL", eval_dsn)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ValueError):
        resolve_eval_database_url()


def test_resolve_eval_database_url_rejects_database_url_collision(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dsn = "postgresql://incidentops:secret@localhost:5433/incidentops_eval"
    monkeypatch.setenv("EVAL_DATABASE_URL", dsn)
    monkeypatch.setenv("DATABASE_URL", dsn)

    with pytest.raises(ValueError, match="coincidir"):
        resolve_eval_database_url()


def test_golden_dataset_has_eight_balanced_cases_and_expected_shape() -> None:
    cases = json.loads(GOLDEN_DATASET_PATH.read_text(encoding="utf-8"))

    assert len(cases) == 8
    assert Counter(case["category"] for case in cases) == {
        "lexical_duplicate": 2,
        "paraphrased_duplicate": 2,
        "false_positive_trap": 2,
        "unique_incident": 2,
    }
    assert {case["case_id"] for case in cases} == {
        f"DEDUP-{index:02}"
        for index in range(1, 9)
    }
    for case in cases:
        assert set(case) == {
            "case_id",
            "category",
            "inputs",
            "expectations",
        }
        assert set(case["inputs"]) == EXPECTED_INPUT_KEYS
        assert set(case["expectations"]) == EXPECTED_EXPECTATION_KEYS
        assert isinstance(case["expectations"]["is_duplicate"], bool)
        assert isinstance(case["expectations"]["duplicate_of"], list)

    assert len(load_dedup_dataset()) == 8


@pytest.mark.parametrize(
    ("outputs", "expectations", "expected_value"),
    [
        (
            {"is_duplicate": True, "duplicate_of": ["INC-1001"]},
            {"is_duplicate": True, "duplicate_of": ["INC-1001"]},
            "yes",
        ),
        (
            {"is_duplicate": False, "duplicate_of": []},
            {"is_duplicate": True, "duplicate_of": ["INC-1001"]},
            "no",
        ),
        (
            {"is_duplicate": True, "duplicate_of": ["INC-OTHER"]},
            {"is_duplicate": True, "duplicate_of": ["INC-1001"]},
            "no",
        ),
    ],
)
def test_duplicate_decision_exact_returns_expected_feedback(
    outputs: dict,
    expectations: dict,
    expected_value: str,
) -> None:
    feedback = duplicate_decision_exact(
        outputs=outputs,
        expectations=expectations,
    )

    assert isinstance(feedback, Feedback)
    assert feedback.value == expected_value
    assert feedback.rationale


@pytest.mark.parametrize(
    ("outputs", "expectations", "expected_value"),
    [
        (
            {"strategy": "langgraph_semantic_agent"},
            {"expected_agent_strategy": "langgraph_semantic_agent"},
            "yes",
        ),
        (
            {"strategy": "semantic_short_circuit"},
            {"expected_agent_strategy": "semantic_short_circuit"},
            "yes",
        ),
        (
            {"strategy": "semantic_short_circuit"},
            {"expected_agent_strategy": "langgraph_semantic_agent"},
            "no",
        ),
        (
            {"strategy": "heuristic_fallback"},
            {"expected_agent_strategy": "langgraph_semantic_agent"},
            "no",
        ),
    ],
)
def test_short_circuit_strategy_returns_expected_feedback(
    outputs: dict,
    expectations: dict,
    expected_value: str,
) -> None:
    feedback = short_circuit_strategy(
        outputs=outputs,
        expectations=expectations,
    )

    assert isinstance(feedback, Feedback)
    assert feedback.value == expected_value
    assert feedback.rationale


def test_rationale_judge_uses_gemini_model_uri_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_make_judge(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(name=kwargs["name"])

    monkeypatch.setattr(dedup_scorers, "make_judge", fake_make_judge)

    judge = build_dedup_rationale_judge(judge_model="gemini-2.5-flash")

    assert judge.name == "dedup_rationale_groundedness"
    assert captured["model"] == "gemini:/gemini-2.5-flash"
    assert captured["generate_rationale_first"] is True


def test_render_experiment_markdown_includes_metrics_cases_and_feedback() -> None:
    markdown = render_experiment_markdown(
        "incidentops-dedup-evals",
        [
            {
                "run_name": "dedup_langgraph_agent",
                "run_id": "run-agent",
                "metrics": {
                    "duplicate_decision_exact/mean": 0.875,
                    "short_circuit_strategy/mean": 0.75,
                    "non_aggregate_metric": 12,
                },
                "cases": [
                    {
                        "inputs": {"incident_id": "INC-1002"},
                        "outputs": {
                            "is_duplicate": False,
                            "rationale": "No hay síntomas compartidos.",
                        },
                        "expectations": {"is_duplicate": False},
                        "feedback": [
                            {
                                "name": "dedup_rationale_groundedness",
                                "value": "yes",
                                "rationale": "Rationale grounded in the report.",
                            }
                        ],
                    },
                    {
                        "inputs": {"incident_id": "INC-1001"},
                        "outputs": {
                            "is_duplicate": True,
                            "rationale": "Coincide el error HTTP 502.",
                        },
                        "expectations": {"is_duplicate": True},
                        "feedback": [
                            {
                                "name": "duplicate_decision_exact",
                                "value": "yes",
                                "rationale": "La decisión y el ID coinciden.",
                            }
                        ],
                    },
                ],
            },
            {
                "run_name": "dedup_heuristic_baseline",
                "run_id": "run-baseline",
                "metrics": {"duplicate_decision_exact/mean": 0.625},
                "cases": [],
            },
        ],
    )

    assert (
        "| Corrida | duplicate_decision_exact/mean | "
        "short_circuit_strategy/mean |"
    ) in markdown
    assert "| dedup_heuristic_baseline | 0.625 | — |" in markdown
    assert "non_aggregate_metric" not in markdown
    assert markdown.index("### INC-1001") < markdown.index("### INC-1002")
    assert "Coincide el error HTTP 502." in markdown
    assert "Rationale grounded in the report." in markdown
    assert "duplicate_decision_exact" in markdown
    assert "value=`yes`" in markdown
