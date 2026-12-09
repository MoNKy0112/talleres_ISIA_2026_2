"""Deterministic and judge-based scorers for duplicate-detection evaluations."""

from __future__ import annotations

import os
from typing import Literal

from mlflow.entities import Feedback
from mlflow.genai import scorer
from mlflow.genai.judges import make_judge


@scorer
def duplicate_decision_exact(
    outputs: dict, expectations: dict
) -> Feedback:
    """Require exact duplicate classification and duplicate ID agreement."""
    expected_duplicate = bool(expectations.get("is_duplicate"))
    actual_duplicate = bool(outputs.get("is_duplicate"))
    expected_ids = set(expectations.get("duplicate_of", []))
    actual_ids = set(outputs.get("duplicate_of", []))

    decision_matches = actual_duplicate == expected_duplicate
    ids_match = actual_ids == expected_ids
    value = "yes" if decision_matches and ids_match else "no"
    rationale = (
        f"is_duplicate {'coincide' if decision_matches else 'no coincide'} "
        f"(salida={actual_duplicate}, esperado={expected_duplicate}); "
        f"duplicate_of {'coincide' if ids_match else 'no coincide'} "
        f"(salida={sorted(actual_ids)}, esperado={sorted(expected_ids)})."
    )
    return Feedback(value=value, rationale=rationale)


@scorer
def short_circuit_strategy(outputs: dict, expectations: dict) -> Feedback:
    """Check the intended semantic short-circuit or agent route."""
    actual_strategy = outputs.get("strategy")
    expected_strategy = expectations.get("expected_agent_strategy")

    if actual_strategy == "heuristic_fallback":
        return Feedback(
            value="no",
            rationale=(
                "El detector cayó en heuristic_fallback; se esperaba una ruta "
                "semántica sin fallback heurístico."
            ),
        )

    required_strategy = (
        "semantic_short_circuit"
        if expected_strategy == "semantic_short_circuit"
        else "langgraph_semantic_agent"
    )
    matches = actual_strategy == required_strategy
    return Feedback(
        value="yes" if matches else "no",
        rationale=(
            f"strategy {'coincide' if matches else 'no coincide'}: "
            f"salida={actual_strategy!r}, requerido={required_strategy!r}."
        ),
    )


def build_dedup_rationale_judge(judge_model: str | None = None):
    """Build a groundedness judge using MLflow's reserved template variables."""
    model_name = judge_model or os.getenv(
        "GEMINI_JUDGE_MODEL", "gemini-2.5-flash"
    )
    instructions = """
Evalúa si el rationale de la salida está fundamentado en los datos del caso.
Usa únicamente la información de {{ inputs }}, {{ outputs }} y
{{ expectations }}. Comprueba que outputs['rationale'] sea coherente con
outputs['is_duplicate'] y outputs['duplicate_of'], que cite síntomas concretos
presentes en los reportes sin inventar causas raíz, y que distinga similitud
superficial de duplicados reales. Para falsos positivos, confirma que explique
por qué compartir términos o contexto no basta para declarar duplicado. Para
duplicados, confirma que conecte síntomas compatibles con la expectativa.
Responde "yes" solo si el rationale es coherente y no alucina evidencia;
responde "no" en caso contrario.
"""
    return make_judge(
        name="dedup_rationale_groundedness",
        instructions=instructions,
        model=f"gemini:/{model_name}",
        feedback_value_type=Literal["yes", "no"],
        generate_rationale_first=True,
    )
