"""Run MLflow evaluations for the deterministic and LangGraph triage classifiers."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

import mlflow
from mlflow.genai import evaluate

from evals.scorers.triage_scorers import (
    build_triage_rationale_judge,
    domain_contract_and_strategy,
    severity_exact_match,
    team_exact_match,
)
from evals.seed_corpus import prepare_eval_environment, resolve_eval_database_url
from src.adapters.outbound.factory import create_repository
from src.adapters.outbound.langgraph_triage_agent import (
    LangGraphTriageAgent,
    RuleBasedTriageClassifier,
)
from src.adapters.outbound.pgvector_semantic_store import (
    PgVectorIncidentSemanticStore,
)
from src.adapters.outbound.sensitive_data import redact_sensitive_text

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET_PATH = PROJECT_ROOT / "evals" / "datasets" / "triage_golden.json"
EXPERIMENT_NAME = "incidentops-triage-evals"
BASELINE_RUN_NAME = "triage_rules_baseline"
AGENT_RUN_NAME = "triage_langgraph_agent"

_active_classifier: Any | None = None
_active_classifier_kind: str | None = None


def load_triage_dataset(
    dataset_path: str | Path = DEFAULT_DATASET_PATH,
) -> list[dict[str, Any]]:
    """Load, validate, and sanitize the MLflow GenAI dataset records."""
    path = Path(dataset_path)
    with path.open(encoding="utf-8") as dataset_file:
        cases = json.load(dataset_file)
    if not isinstance(cases, list):
        raise ValueError("El dataset golden de triaje debe ser un array JSON.")
    if len(cases) != 10:
        raise ValueError(f"El dataset golden debe contener 10 casos; recibió {len(cases)}.")

    result: list[dict[str, Any]] = []
    case_ids: set[str] = set()
    incident_ids: set[str] = set()
    for index, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            raise ValueError(f"El caso {index} debe ser un objeto JSON.")
        case_id = case.get("case_id")
        inputs = case.get("inputs")
        expectations = case.get("expectations")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(f"El caso {index} debe incluir un case_id.")
        if case_id in case_ids:
            raise ValueError(f"case_id duplicado en dataset golden: {case_id}.")
        if not isinstance(inputs, dict) or not isinstance(expectations, dict):
            raise ValueError(f"El caso {case_id} requiere inputs y expectations.")

        incident_id = inputs.get("incident_id")
        raw_text = inputs.get("raw_text")
        if not isinstance(incident_id, str) or not incident_id.strip():
            raise ValueError(f"El caso {case_id} requiere incident_id no vacío.")
        if incident_id in incident_ids:
            raise ValueError(f"incident_id duplicado en dataset golden: {incident_id}.")
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise ValueError(f"El caso {case_id} requiere raw_text no vacío.")
        if expectations.get("case_id") != case_id:
            raise ValueError(f"case_id no coincide entre el caso {case_id} y expectations.")
        if expectations.get("severity") not in {"P0", "P1", "P2", "P3"}:
            raise ValueError(f"El caso {case_id} tiene una severidad esperada inválida.")
        if expectations.get("recommended_team") not in {
            "Backend-Core",
            "Platform-SRE",
            "Data-DBA",
            "Security-IAM",
        }:
            raise ValueError(f"El caso {case_id} tiene un equipo esperado inválido.")
        if expectations.get("expected_agent_strategy") != "langgraph_agent":
            raise ValueError(f"El caso {case_id} requiere expected_agent_strategy=langgraph_agent.")

        clean_expectations = dict(expectations)
        clean_inputs = {
            "incident_id": incident_id,
            "raw_text": redact_sensitive_text(raw_text),
        }
        result.append(
            {
                "inputs": clean_inputs,
                "expectations": clean_expectations,
            }
        )
        case_ids.add(case_id)
        incident_ids.add(incident_id)

    expected_case_ids = {f"TRIAGE-{index:02}" for index in range(1, 11)}
    if case_ids != expected_case_ids:
        raise ValueError(
            "Los case_id deben cubrir exactamente TRIAGE-01 a TRIAGE-10."
        )
    return result


def predict_fn(incident_id: str, raw_text: str) -> dict[str, Any]:
    """Predict one triage result, exposing no historical IDs to MLflow scorers."""
    if _active_classifier is None or _active_classifier_kind is None:
        raise RuntimeError("No hay clasificador activo para predict_fn.")

    sanitized_text = redact_sensitive_text(raw_text)
    result = _active_classifier.classify(incident_id, sanitized_text)
    strategy = result.strategy
    if _active_classifier_kind == "baseline" and strategy == "heuristic":
        strategy = "heuristic_baseline"

    return {
        "severity": result.severity,
        "recommended_team": result.recommended_team,
        "rationale": result.rationale,
        "strategy": strategy,
        "component": getattr(result, "component", ""),
    }


def _make_classifier(classifier_kind: str, eval_dsn: str):
    """Build classifier dependencies exclusively against the evaluation DSN."""
    repository = create_repository(eval_dsn)
    if classifier_kind == "baseline":
        return repository, RuleBasedTriageClassifier(strategy="heuristic")
    if classifier_kind != "agent":
        raise ValueError(f"Tipo de clasificador no soportado: {classifier_kind}.")

    semantic_store = PgVectorIncidentSemanticStore(dsn=eval_dsn)
    classifier = LangGraphTriageAgent(
        semantic_search=semantic_store,
        model_name=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        api_key=os.getenv("GEMINI_API_KEY"),
    )
    return repository, classifier


def _run_evaluation(
    run_name: str,
    classifier_kind: str,
    eval_dsn: str,
    dataset: list[dict[str, Any]],
    skip_judge: bool,
) -> Any:
    """Run one classifier evaluation with the deterministic scorers."""
    global _active_classifier, _active_classifier_kind

    repository, classifier = _make_classifier(classifier_kind, eval_dsn)
    _active_classifier = classifier
    _active_classifier_kind = classifier_kind
    scorers = [
        severity_exact_match,
        team_exact_match,
        domain_contract_and_strategy,
    ]
    if classifier_kind == "agent" and not skip_judge:
        scorers.append(build_triage_rationale_judge())

    try:
        with mlflow.start_run(run_name=run_name):
            mlflow.log_params(
                {
                    "classifier": classifier_kind,
                    "dataset": str(DEFAULT_DATASET_PATH.relative_to(PROJECT_ROOT)),
                    "eval_database": "incidentops_eval",
                    "judge_enabled": str(classifier_kind == "agent" and not skip_judge),
                }
            )
            return evaluate(data=dataset, predict_fn=predict_fn, scorers=scorers)
    finally:
        close = getattr(repository, "close", None)
        if callable(close):
            close()
        _active_classifier = None
        _active_classifier_kind = None


def _print_comparison(results: list[tuple[str, Any]]) -> None:
    """Print metrics for comparison without enforcing an acceptance threshold."""
    print("\nResumen comparativo de métricas (informativo; sin umbral)")
    for run_name, result in results:
        print(f"\n{run_name}")
        metrics = getattr(result, "metrics", {})
        if not metrics:
            print("  (sin métricas)")
            continue
        for name, value in sorted(metrics.items()):
            print(f"  {name}: {value}")


def run_comparison(skip_judge: bool = False) -> list[tuple[str, Any]]:
    """Prepare isolated evaluation storage and run both classifiers on one dataset."""
    tracking_uri = os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)

    eval_dsn = resolve_eval_database_url()
    prepare_eval_environment()
    dataset = load_triage_dataset()
    results = [
        (
            BASELINE_RUN_NAME,
            _run_evaluation(
                BASELINE_RUN_NAME,
                "baseline",
                eval_dsn,
                dataset,
                skip_judge,
            ),
        ),
        (
            AGENT_RUN_NAME,
            _run_evaluation(
                AGENT_RUN_NAME,
                "agent",
                eval_dsn,
                dataset,
                skip_judge,
            ),
        ),
    ]
    _print_comparison(results)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compara baseline y agente LangGraph de triaje."
    )
    parser.add_argument(
        "--skip-judge",
        action="store_true",
        help="Omite el juez LLM y mantiene activos los scorers deterministas.",
    )
    args = parser.parse_args()
    if not os.getenv("GEMINI_API_KEY", "").strip():
        raise SystemExit("GEMINI_API_KEY es obligatoria para embeddings y clasificación.")
    run_comparison(skip_judge=args.skip_judge)


if __name__ == "__main__":
    main()
