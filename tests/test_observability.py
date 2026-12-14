from __future__ import annotations

import builtins
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.adapters.outbound import observability


@pytest.mark.parametrize("value", ["1", "true", "TRUE", "yes", "on"])
def test_tracing_enabled_for_explicit_truthy_values(monkeypatch, value):
    monkeypatch.setenv("MLFLOW_TRACING_ENABLED", value)

    assert observability.is_mlflow_tracing_enabled() is True


@pytest.mark.parametrize("value", ["false", "0", "no", "off", "invalid", ""])
def test_tracing_disabled_for_false_or_unrecognized_values(monkeypatch, value):
    monkeypatch.setenv("MLFLOW_TRACING_ENABLED", value)

    assert observability.is_mlflow_tracing_enabled() is False


def test_tracing_is_disabled_by_default_and_does_not_import_mlflow(
    monkeypatch,
):
    monkeypatch.delenv("MLFLOW_TRACING_ENABLED", raising=False)
    original_import = builtins.__import__

    def reject_mlflow_import(name, *args, **kwargs):
        if name == "mlflow":
            raise AssertionError("MLflow should not be imported while tracing is off.")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", reject_mlflow_import)

    observability.configure_mlflow_tracing()


def test_configure_tracing_sets_environment_and_autologs_once(monkeypatch):
    autolog = Mock()
    set_tracking_uri = Mock()
    set_experiment = Mock()
    fake_mlflow = SimpleNamespace(
        set_tracking_uri=set_tracking_uri,
        set_experiment=set_experiment,
        langchain=SimpleNamespace(autolog=autolog),
    )
    monkeypatch.setitem(sys.modules, "mlflow", fake_mlflow)
    monkeypatch.setattr(observability, "_configured", False)
    monkeypatch.setenv("MLFLOW_TRACING_ENABLED", "true")
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "http://mlflow.test:5000")
    monkeypatch.setenv("MLFLOW_EXPERIMENT_NAME", "incidentops-tracing")

    observability.configure_mlflow_tracing()
    observability.configure_mlflow_tracing(
        tracking_uri="http://ignored.test",
        experiment_name="ignored-experiment",
    )

    set_tracking_uri.assert_called_once_with("http://mlflow.test:5000")
    set_experiment.assert_called_once_with("incidentops-tracing")
    autolog.assert_called_once_with(log_traces=True, silent=True)


def test_configure_tracing_accepts_explicit_tracking_and_experiment(monkeypatch):
    set_tracking_uri = Mock()
    set_experiment = Mock()
    autolog = Mock()
    fake_mlflow = SimpleNamespace(
        set_tracking_uri=set_tracking_uri,
        set_experiment=set_experiment,
        langchain=SimpleNamespace(autolog=autolog),
    )
    monkeypatch.setitem(sys.modules, "mlflow", fake_mlflow)
    monkeypatch.setattr(observability, "_configured", False)
    monkeypatch.setenv("MLFLOW_TRACING_ENABLED", "true")
    monkeypatch.delenv("MLFLOW_TRACKING_URI", raising=False)
    monkeypatch.delenv("MLFLOW_EXPERIMENT_NAME", raising=False)

    observability.configure_mlflow_tracing(
        tracking_uri="http://explicit.test:5000",
        experiment_name="explicit-experiment",
    )

    set_tracking_uri.assert_called_once_with("http://explicit.test:5000")
    set_experiment.assert_called_once_with("explicit-experiment")
    autolog.assert_called_once_with(log_traces=True, silent=True)


def test_record_trace_attributes_serializes_values_and_skips_invalid_entries(
    monkeypatch,
):
    span = SimpleNamespace(set_attributes=Mock())
    fake_mlflow = SimpleNamespace(get_current_active_span=lambda: span)
    monkeypatch.setitem(sys.modules, "mlflow", fake_mlflow)
    monkeypatch.setenv("MLFLOW_TRACING_ENABLED", "true")

    observability.record_trace_attributes(
        {
            "incidentops.strategy": "langgraph_agent",
            "incidentops.candidate_count": 2,
            "incidentops.context": {"source": "semantic", "count": 2},
            "": "invalid key",
            "incidentops.unsupported": object(),
        }
    )

    span.set_attributes.assert_called_once_with(
        {
            "incidentops.strategy": "langgraph_agent",
            "incidentops.candidate_count": 2,
            "incidentops.context": '{"count": 2, "source": "semantic"}',
        }
    )


def test_record_trace_attributes_is_noop_without_active_span(monkeypatch):
    fake_mlflow = SimpleNamespace(get_current_active_span=lambda: None)
    monkeypatch.setitem(sys.modules, "mlflow", fake_mlflow)
    monkeypatch.setenv("MLFLOW_TRACING_ENABLED", "true")

    observability.record_trace_attributes({"incidentops.strategy": "heuristic"})


def test_record_trace_attributes_is_noop_when_disabled(monkeypatch):
    monkeypatch.delenv("MLFLOW_TRACING_ENABLED", raising=False)
    original_import = builtins.__import__

    def reject_mlflow_import(name, *args, **kwargs):
        if name == "mlflow":
            raise AssertionError("MLflow should not be imported while tracing is off.")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", reject_mlflow_import)

    observability.record_trace_attributes({"incidentops.strategy": "heuristic"})
