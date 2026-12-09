"""Run MLflow evaluations for heuristic and LangGraph deduplication."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

import mlflow
from mlflow.genai import evaluate

from evals.scorers import (
    build_dedup_rationale_judge,
    duplicate_decision_exact,
    short_circuit_strategy,
)
from evals.seed_corpus import prepare_eval_environment, resolve_eval_database_url
from src.adapters.outbound.factory import create_repository
from src.adapters.outbound.langgraph_duplicate_detector import (
    HeuristicDuplicateDetector,
    LangGraphDuplicateDetector,
)
from src.adapters.outbound.pgvector_semantic_store import (
    PgVectorIncidentSemanticStore,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET_PATH = PROJECT_ROOT / "evals" / "datasets" / "dedup_golden.json"
EXPERIMENT_NAME = "incidentops-dedup-evals"

_active_detector: Any | None = None


def load_dedup_dataset() -> list[dict[str, Any]]:
    """Load golden cases in the MLflow GenAI evaluate dataset shape."""
    with DEFAULT_DATASET_PATH.open(encoding="utf-8") as dataset_file:
        cases = json.load(dataset_file)
    if not isinstance(cases, list):
        raise ValueError("El dataset golden debe ser un arreglo JSON.")

    dataset: list[dict[str, Any]] = []
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("Cada caso del dataset debe ser un objeto JSON.")
        inputs = case.get("inputs")
        expectations = case.get("expectations")
        if not isinstance(inputs, dict) or not isinstance(expectations, dict):
            raise ValueError(
                f"Caso inválido en dataset golden: {case.get('case_id')!r}."
            )
        dataset.append({"inputs": inputs, "expectations": expectations})
    return dataset


def predict_fn(
    incident_id: str,
    title: str,
    raw_text: str,
    duplicate_group_key: str,
) -> dict[str, Any]:
    """Run the selected detector; arguments map directly to dataset inputs."""
    if _active_detector is None:
        raise RuntimeError("No hay detector activo para predict_fn.")

    result = _active_detector.detect_open_duplicates(
        incident_id=incident_id,
        title=title,
        raw_text=raw_text,
        duplicate_group_key=duplicate_group_key,
    )
    # Keep the actual adapter strategy for diagnosis while giving the scorer a
    # stable strategy vocabulary independent of the adapter's internal name.
    if result.strategy == "langgraph_llm_verification":
        strategy = "langgraph_semantic_agent"
    else:
        strategy = result.strategy
    return {
        "is_duplicate": result.is_duplicate,
        "duplicate_of": result.duplicate_of,
        "strategy": strategy,
        "detector_strategy": result.strategy,
        "rationale": result.rationale,
    }


def _make_detector(detector_kind: str, eval_dsn: str):
    repository = create_repository(eval_dsn)
    heuristic = HeuristicDuplicateDetector(repository)
    if detector_kind == "heuristic":
        return repository, heuristic

    semantic_store = PgVectorIncidentSemanticStore(dsn=eval_dsn)
    agent = LangGraphDuplicateDetector(
        semantic_store,
        heuristic,
        model_name=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        api_key=os.getenv("GEMINI_API_KEY"),
    )
    return repository, agent


def _run_evaluation(
    run_name: str,
    detector_kind: str,
    eval_dsn: str,
    dataset: list[dict[str, Any]],
    skip_judge: bool,
) -> Any:
    global _active_detector
    repository, detector = _make_detector(detector_kind, eval_dsn)
    _active_detector = detector

    scorers = [duplicate_decision_exact]
    if detector_kind == "agent":
        scorers.append(short_circuit_strategy)
        if not skip_judge:
            scorers.append(build_dedup_rationale_judge())

    with mlflow.start_run(run_name=run_name):
        mlflow.log_params(
            {
                "detector": detector_kind,
                "dataset": str(DEFAULT_DATASET_PATH.relative_to(PROJECT_ROOT)),
                "eval_database": "incidentops_eval",
                "judge_enabled": str(not skip_judge and detector_kind == "agent"),
            }
        )
        result = evaluate(
            data=dataset,
            predict_fn=predict_fn,
            scorers=scorers,
        )

    close = getattr(repository, "close", None)
    if callable(close):
        close()
    return result


def _print_comparison(results: list[tuple[str, Any]]) -> None:
    print("\nResumen comparativo de métricas")
    for run_name, result in results:
        print(f"\n{run_name}")
        metrics = getattr(result, "metrics", {})
        if not metrics:
            print("  (sin métricas)")
            continue
        for name, value in sorted(metrics.items()):
            print(f"  {name}: {value}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evalúa detección de duplicados con MLflow."
    )
    parser.add_argument(
        "--skip-judge",
        action="store_true",
        help="Omite el juez LLM para una corrida rápida determinista.",
    )
    args = parser.parse_args()

    if not os.getenv("GEMINI_API_KEY", "").strip():
        raise SystemExit("GEMINI_API_KEY es obligatoria para esta evaluación.")

    tracking_uri = os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)

    eval_dsn = resolve_eval_database_url()
    prepare_eval_environment()
    dataset = load_dedup_dataset()

    results = [
        (
            "dedup_heuristic_baseline",
            _run_evaluation(
                "dedup_heuristic_baseline",
                "heuristic",
                eval_dsn,
                dataset,
                args.skip_judge,
            ),
        ),
        (
            "dedup_langgraph_agent",
            _run_evaluation(
                "dedup_langgraph_agent",
                "agent",
                eval_dsn,
                dataset,
                args.skip_judge,
            ),
        ),
    ]
    _print_comparison(results)


if __name__ == "__main__":
    main()
