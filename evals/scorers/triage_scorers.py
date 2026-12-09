"""Deterministic and judge-based scorers for triage agent evaluations."""

from __future__ import annotations

import os
from typing import Literal

from mlflow.entities import Feedback
from mlflow.genai import scorer
from mlflow.genai.judges import make_judge

_ALLOWED_SEVERITIES = frozenset({"P0", "P1", "P2", "P3"})
_ALLOWED_TEAMS = frozenset(
    {"Backend-Core", "Platform-SRE", "Data-DBA", "Security-IAM"}
)


@scorer
def severity_exact_match(outputs: dict, expectations: dict) -> Feedback:
    """Compare output severity with the golden severity using exact equality."""
    expected = expectations.get("severity")
    actual = outputs.get("severity")
    matches = actual == expected
    return Feedback(
        value="yes" if matches else "no",
        rationale=(
            f"severity {'coincide' if matches else 'no coincide'}: "
            f"salida={actual!r}, esperado={expected!r}."
        ),
    )


@scorer
def team_exact_match(outputs: dict, expectations: dict) -> Feedback:
    """Compare output team with the golden team using exact equality."""
    expected = expectations.get("recommended_team")
    actual = outputs.get("recommended_team")
    matches = actual == expected
    return Feedback(
        value="yes" if matches else "no",
        rationale=(
            f"recommended_team {'coincide' if matches else 'no coincide'}: "
            f"salida={actual!r}, esperado={expected!r}."
        ),
    )


@scorer
def domain_contract_and_strategy(outputs: dict, expectations: dict) -> Feedback:
    """Reject invalid domain literals and results that are not agent success."""
    violations: list[str] = []
    severity = outputs.get("severity")
    team = outputs.get("recommended_team")
    strategy = outputs.get("strategy")
    expected_strategy = expectations.get("expected_agent_strategy")

    if severity not in _ALLOWED_SEVERITIES:
        violations.append(f"severidad inválida {severity!r}")
    if team not in _ALLOWED_TEAMS:
        violations.append(f"equipo inválido {team!r}")
    if strategy != expected_strategy:
        if strategy == "heuristic_baseline":
            violations.append("baseline determinista no cuenta como éxito del agente")
        elif strategy == "heuristic_fallback":
            violations.append("el agente cayó en heuristic_fallback")
        else:
            violations.append(
                f"estrategia {strategy!r}; se esperaba {expected_strategy!r}"
            )

    return Feedback(
        value="no" if violations else "yes",
        rationale=(
            "; ".join(violations)
            if violations
            else "La salida respeta los literales de dominio y la estrategia esperada."
        ),
    )


def build_triage_rationale_judge(judge_model: str | None = None):
    """Build an evidence-grounding judge without making a model request."""
    model_name = judge_model or os.getenv(
        "GEMINI_JUDGE_MODEL", "gemini-2.5-flash"
    )
    instructions = """
Evalúa si la clasificación y su rationale están fundamentados únicamente en
{{ inputs }}, {{ outputs }} y {{ expectations }}. Comprueba que la explicación
coincida con severidad y equipo, cite síntomas del reporte y no invente causas.
Distingue bloqueo de una persona (no P0 por urgencia léxica), interrupción
sistémica, exposición de seguridad entre organizaciones y degradación compartida
de infraestructura. Trata palabras como "urgente" o "hoy mismo" como contexto,
no como evidencia de impacto global. No afirmes que se recuperó historial que
no esté presente en el rationale. Responde "yes" solo si la explicación está
fundamentada y es coherente; en otro caso responde "no".
"""
    return make_judge(
        name="triage_rationale_quality",
        instructions=instructions,
        model=f"gemini:/{model_name}",
        feedback_value_type=Literal["yes", "no"],
        generate_rationale_first=True,
    )
