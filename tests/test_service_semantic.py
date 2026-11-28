"""Tests for optional semantic ports integrated in IncidentService."""

import pytest

from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.services import IncidentService, ValidationError
from src.domain.models import DuplicateDetectionResult, SimilarIncidentMatch
from src.adapters.outbound.factory import create_incident_service
from src.adapters.outbound.langgraph_duplicate_detector import (
    HeuristicDuplicateDetector,
    LangGraphDuplicateDetector,
)


class SemanticStoreStub:
    def __init__(self, repository=None, fail_index: bool = False) -> None:
        self.repository = repository
        self.fail_index = fail_index
        self.indexed: list[dict[str, object]] = []

    def index_incident(self, **kwargs) -> None:
        if self.fail_index:
            raise RuntimeError("embedding quota exceeded")
        assert self.repository.incident_id_exists(kwargs["incident_id"])
        self.indexed.append(kwargs)

    def search_similar(self, **kwargs) -> list[SimilarIncidentMatch]:
        return [
            SimilarIncidentMatch(
                incident_id="INC-OTHER",
                title="Similar report",
                component="payments-gateway",
                status="OPEN",
                similarity_score=0.8,
                snippet="Similar report text",
            )
        ]


class DuplicateDetectorStub:
    def __init__(self) -> None:
        self.called = False

    def detect_open_duplicates(self, **kwargs) -> DuplicateDetectionResult:
        self.called = True
        return DuplicateDetectionResult(
            is_duplicate=True,
            duplicate_of=["INC-DUPLICATE"],
            strategy="test",
            rationale="verified duplicate",
            candidate_ids=["INC-DUPLICATE"],
        )


def test_create_incident_uses_injected_detector_and_indexes_after_save() -> None:
    repository = SQLiteIncidentRepository()
    store = SemanticStoreStub(repository)
    detector = DuplicateDetectorStub()
    service = IncidentService(
        repository,
        semantic_store=store,
        duplicate_detector=detector,
    )

    result = service.create_incident(
        title="Payment gateway fails",
        raw_text="Card payments fail with HTTP 502.",
        incident_id="INC-SEMANTIC-CREATE",
    )

    assert detector.called
    assert result.is_duplicate is True
    assert result.duplicate_of == ["INC-DUPLICATE"]
    assert store.indexed[0]["incident_id"] == "INC-SEMANTIC-CREATE"
    repository.close()


def test_index_failure_warns_but_does_not_abort_incident_creation(capsys) -> None:
    repository = SQLiteIncidentRepository()
    service = IncidentService(
        repository,
        semantic_store=SemanticStoreStub(fail_index=True),
    )

    result = service.create_incident(
        title="Gateway issue",
        raw_text="The gateway returns errors.",
        incident_id="INC-INDEX-FAILURE",
    )

    assert result.incident_id == "INC-INDEX-FAILURE"
    assert repository.incident_id_exists("INC-INDEX-FAILURE")
    assert "embedding quota exceeded" in capsys.readouterr().err
    repository.close()


@pytest.mark.parametrize(
    ("query", "limit"),
    [("", 5), ("   ", 5), ("valid query", 0), ("valid query", -1)],
)
def test_search_similar_incidents_rejects_invalid_input(query, limit) -> None:
    service = IncidentService(semantic_store=SemanticStoreStub())

    with pytest.raises(ValidationError):
        service.search_similar_incidents(query, limit=limit)


def test_search_similar_incidents_requires_configured_store() -> None:
    service = IncidentService()

    with pytest.raises(ValidationError, match="no está configurado"):
        service.search_similar_incidents("database error")


def test_search_similar_incidents_returns_store_matches() -> None:
    service = IncidentService(semantic_store=SemanticStoreStub())

    matches = service.search_similar_incidents(
        "card payment failure",
        limit=3,
        only_open=False,
    )

    assert len(matches) == 1
    assert matches[0].incident_id == "INC-OTHER"


def test_factory_uses_only_heuristic_for_sqlite(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    service = create_incident_service("sqlite:///:memory:")

    assert service._semantic_store is None
    assert isinstance(service._duplicate_detector, HeuristicDuplicateDetector)
    service._repository.close()


def test_factory_uses_heuristic_for_postgres_without_gemini_key(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    service = create_incident_service("postgresql://user:pass@localhost/incidents")

    assert service._semantic_store is None
    assert isinstance(service._duplicate_detector, HeuristicDuplicateDetector)


def test_factory_composes_semantic_store_and_langgraph_with_gemini(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")

    service = create_incident_service("postgresql://user:pass@localhost/incidents")

    assert service._semantic_store is not None
    assert isinstance(service._duplicate_detector, LangGraphDuplicateDetector)
