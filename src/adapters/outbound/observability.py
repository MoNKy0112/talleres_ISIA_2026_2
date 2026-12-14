"""Opt-in MLflow tracing helpers for outbound adapters."""

from __future__ import annotations

import json
import math
import os
from collections.abc import Mapping
from threading import Lock
from typing import Any

_configured = False
_configuration_lock = Lock()
_TRUE_VALUES = {"1", "true", "yes", "on"}


def is_mlflow_tracing_enabled() -> bool:
    """Return whether MLflow tracing was explicitly enabled in the environment."""
    return os.getenv("MLFLOW_TRACING_ENABLED", "false").strip().lower() in _TRUE_VALUES


def configure_mlflow_tracing(
    tracking_uri: str | None = None,
    experiment_name: str | None = None,
) -> None:
    """Configure LangChain autologging once, and only when tracing is enabled."""
    global _configured

    if not is_mlflow_tracing_enabled():
        return

    with _configuration_lock:
        if _configured:
            return

        # Keep MLflow out of import-time paths and never load it when tracing is off.
        import mlflow

        resolved_tracking_uri = tracking_uri or os.getenv("MLFLOW_TRACKING_URI")
        resolved_experiment_name = experiment_name or os.getenv(
            "MLFLOW_EXPERIMENT_NAME"
        )
        if resolved_tracking_uri:
            mlflow.set_tracking_uri(resolved_tracking_uri)
        if resolved_experiment_name:
            mlflow.set_experiment(resolved_experiment_name)
        mlflow.langchain.autolog(log_traces=True, silent=True)
        _configured = True


def _to_serializable_attribute(value: Any) -> str | bool | int | float:
    """Keep scalar types native and encode structured values as JSON strings."""
    if isinstance(value, bool | int | str):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def record_trace_attributes(attributes: Mapping[str, Any]) -> None:
    """Attach serializable attributes to the active MLflow span when available."""
    if not is_mlflow_tracing_enabled() or not attributes:
        return

    try:
        import mlflow

        span = mlflow.get_current_active_span()
        if span is None:
            return

        serializable: dict[str, str | bool | int | float] = {}
        for key, value in attributes.items():
            if not isinstance(key, str) or not key.strip():
                continue
            try:
                serializable[key] = _to_serializable_attribute(value)
            except (TypeError, ValueError, OverflowError):
                continue
        if serializable:
            span.set_attributes(serializable)
    except Exception:
        # Tracing is optional and must never make an incident operation fail.
        return
