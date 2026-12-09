"""Inspect MLflow deduplication runs and export a Markdown report."""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import mlflow


def _markdown_cell(value: Any) -> str:
    if value is None:
        text = "—"
    elif isinstance(value, (dict, list, tuple)):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    else:
        text = str(value)
    return text.replace("|", r"\|").replace("\r", " ").replace("\n", "<br>")


def render_experiment_markdown(
    experiment_name: str,
    runs: Sequence[Mapping[str, Any]],
) -> str:
    """Render normalized experiment/run/case data without MLflow dependencies."""
    lines = [
        f"# MLflow evaluation: {experiment_name}",
        "",
        "## Métricas agregadas",
        "",
    ]

    metric_names = sorted(
        {
            name
            for run in runs
            for name in (run.get("metrics") or {})
            if name.endswith("/mean")
        }
    )
    headers = ["Corrida", *metric_names]
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join("---" for _ in headers) + " |")
    if runs:
        for run in runs:
            metrics = run.get("metrics") or {}
            row = [
                _markdown_cell(run.get("run_name", "")),
                *[
                    _markdown_cell(metrics.get(metric_name))
                    for metric_name in metric_names
                ],
            ]
            lines.append("| " + " | ".join(row) + " |")
    else:
        lines.append("| (sin corridas) |" + " |" * len(metric_names))

    lines.extend(["", "## Detalle por caso", ""])
    cases: list[tuple[str, Mapping[str, Any], Mapping[str, Any]]] = []
    for run in runs:
        for case in run.get("cases") or []:
            if not isinstance(case, Mapping):
                continue
            inputs = case.get("inputs") or {}
            incident_id = str(inputs.get("incident_id", ""))
            cases.append((incident_id, run, case))
    cases.sort(key=lambda item: (item[0], str(item[1].get("run_name", ""))))

    if not cases:
        lines.append("No se encontraron trazas con detalle de casos.")
        return "\n".join(lines).rstrip() + "\n"

    for incident_id, run, case in cases:
        lines.extend(
            [
                f"### {incident_id or '(sin incident_id)'} — "
                f"{_markdown_cell(run.get('run_name', ''))}",
                "",
                f"- Run ID: `{_markdown_cell(run.get('run_id', ''))}`",
                f"- Inputs: `{_markdown_cell(case.get('inputs', {}))}`",
                f"- Outputs: `{_markdown_cell(case.get('outputs', {}))}`",
                f"- Rationale del sistema: "
                f"{_markdown_cell((case.get('outputs') or {}).get('rationale'))}",
                f"- Expectations: "
                f"`{_markdown_cell(case.get('expectations', {}))}`",
                "- Feedback:",
            ]
        )
        feedback_items = case.get("feedback") or []
        if feedback_items:
            for feedback in feedback_items:
                lines.append(
                    "  - "
                    f"`{_markdown_cell(feedback.get('name', ''))}`: "
                    f"value=`{_markdown_cell(feedback.get('value'))}`; "
                    f"rationale: "
                    f"{_markdown_cell(feedback.get('rationale'))}"
                )
        else:
            lines.append("  - (sin feedback registrado)")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _row_value(row: Mapping[str, Any], *names: str) -> Any:
    for name in names:
        if name in row:
            return row[name]
    return None


def _run_records(search_result: Any) -> list[dict[str, Any]]:
    if hasattr(search_result, "to_dict"):
        rows = search_result.to_dict(orient="records")
    elif isinstance(search_result, Sequence):
        rows = list(search_result)
    else:
        return []

    records: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        run_name = _row_value(
            row,
            "tags.mlflow.runName",
            "run_name",
            "tags.mlflow.run_name",
        )
        run_id = _row_value(row, "run_id", "run_id")
        start_time = _row_value(row, "start_time", "attributes.start_time")
        metrics = {
            key.removeprefix("metrics."): value
            for key, value in row.items()
            if key.startswith("metrics.")
        }
        if not metrics and isinstance(row.get("metrics"), Mapping):
            metrics = dict(row["metrics"])
        records.append(
            {
                "run_name": str(run_name or "(unnamed)"),
                "run_id": str(run_id or ""),
                "start_time": start_time,
                "metrics": metrics,
            }
        )
    return records


def _latest_runs(
    records: Sequence[Mapping[str, Any]], run_name_filter: str | None
) -> list[dict[str, Any]]:
    selected: dict[str, Mapping[str, Any]] = {}
    for record in records:
        name = str(record.get("run_name", "(unnamed)"))
        if run_name_filter is not None and name != run_name_filter:
            continue
        current = selected.get(name)
        if current is None or (record.get("start_time") or 0) > (
            current.get("start_time") or 0
        ):
            selected[name] = record
    return [dict(selected[name]) for name in sorted(selected)]


def _as_mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return {}
        return dict(parsed) if isinstance(parsed, Mapping) else {}
    return {}


def _attribute(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def _trace_case(trace: Any) -> dict[str, Any]:
    info = _attribute(trace, "info")
    data = _attribute(trace, "data")
    spans = _attribute(data, "spans", []) or []
    inputs: dict[str, Any] = {}
    outputs: dict[str, Any] = {}
    expectations: dict[str, Any] = {}

    # MLflow's evaluate trace normally records the prediction on a root span.
    # Searching all spans also supports instrumentation that wraps predict_fn.
    for span in spans:
        span_inputs = _as_mapping(_attribute(span, "inputs"))
        span_outputs = _as_mapping(_attribute(span, "outputs"))
        if span_inputs:
            inputs.update(span_inputs)
            nested_expectations = span_inputs.get("expectations")
            if isinstance(nested_expectations, Mapping):
                expectations.update(nested_expectations)
        if span_outputs:
            outputs.update(span_outputs)

    # Some MLflow versions keep expectations as a trace assessment.
    assessments = _attribute(info, "assessments", []) or []
    feedback: list[dict[str, Any]] = []
    for assessment in assessments:
        expectation_value = _attribute(assessment, "expectation")
        if expectation_value is not None:
            name = _attribute(assessment, "name")
            value = _attribute(expectation_value, "value", expectation_value)
            if name:
                expectations[str(name)] = value

        feedback_value = _attribute(assessment, "feedback")
        if feedback_value is not None:
            feedback.append(
                {
                    "name": _attribute(assessment, "name", ""),
                    "value": _attribute(feedback_value, "value", feedback_value),
                    "rationale": _attribute(assessment, "rationale"),
                }
            )

    # Flattened trace input formats may carry the prediction payload nested.
    for key in ("inputs", "outputs", "expectations"):
        nested = inputs.get(key)
        if isinstance(nested, Mapping):
            if key == "inputs":
                inputs = dict(nested)
            elif key == "expectations":
                expectations.update(nested)
    if not outputs and isinstance(inputs.get("outputs"), Mapping):
        outputs = dict(inputs["outputs"])

    return {
        "inputs": inputs,
        "outputs": outputs,
        "expectations": expectations,
        "feedback": feedback,
    }


def inspect_experiment(
    experiment_name: str,
    run_name: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch latest named runs and their traces, returning normalized records."""
    experiment = mlflow.get_experiment_by_name(experiment_name)
    if experiment is None:
        raise ValueError(f"No existe el experimento MLflow {experiment_name!r}.")

    search_result = mlflow.search_runs(
        experiment_ids=[experiment.experiment_id],
        order_by=["attributes.start_time DESC"],
    )
    latest_runs = _latest_runs(_run_records(search_result), run_name)

    for run in latest_runs:
        traces = mlflow.search_traces(
            locations=[experiment.experiment_id],
            run_id=run["run_id"],
            return_type="list",
        )
        run["cases"] = [_trace_case(trace) for trace in traces]

    return latest_runs


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspecciona corridas y trazas de una evaluación MLflow."
    )
    parser.add_argument(
        "--experiment",
        default="incidentops-dedup-evals",
        help="Nombre del experimento MLflow.",
    )
    parser.add_argument(
        "--run-name",
        help="Limita la inspección a la corrida más reciente con este nombre.",
    )
    parser.add_argument(
        "--tracking-uri",
        default=os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000"),
        help="Tracking URI de MLflow.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Ruta opcional para guardar el reporte Markdown.",
    )
    args = parser.parse_args()

    mlflow.set_tracking_uri(args.tracking_uri)
    runs = inspect_experiment(args.experiment, args.run_name)
    markdown = render_experiment_markdown(args.experiment, runs)
    print(markdown, end="")

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(markdown, encoding="utf-8")


if __name__ == "__main__":
    main()
