"""Unit tests for pgvector semantic-search adapter policies."""

import pytest

from src.adapters.outbound.pgvector_semantic_store import (
    PgVectorIncidentSemanticStore,
)
from src.domain.models import SimilarIncidentMatch


class FixedEmbeddings:
    def __init__(self, vector: list[float] | None = None) -> None:
        self.vector = vector if vector is not None else [0.0] * 768

    def embed_query(self, text: str) -> list[float]:
        return self.vector


def test_store_rejects_embedding_dimension_mismatch() -> None:
    store = PgVectorIncidentSemanticStore(
        "postgresql://example", embeddings=FixedEmbeddings([0.1, 0.2])
    )

    with pytest.raises(ValueError, match="768 dimensiones"):
        store._embed("test query")


def test_duplicate_detector_separates_candidates_from_duplicate_decision(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = PgVectorIncidentSemanticStore(
        "postgresql://example", embeddings=FixedEmbeddings()
    )
    calls: list[dict[str, object]] = []

    def fake_search_similar(**kwargs) -> list[SimilarIncidentMatch]:
        calls.append(kwargs)
        return [
            SimilarIncidentMatch(
                incident_id="INC-HIGH",
                title="Similar outage",
                component="payments",
                status="OPEN",
                similarity_score=0.91,
                snippet="Payment processing is unavailable.",
            ),
            SimilarIncidentMatch(
                incident_id="INC-CANDIDATE",
                title="Related issue",
                component="payments",
                status="IN_PROGRESS",
                similarity_score=0.63,
                snippet="Some payment requests are slow.",
            ),
        ]

    monkeypatch.setattr(store, "search_similar", fake_search_similar)

    result = store.detect_open_duplicates(
        incident_id="INC-NEW",
        title="Payment outage",
        raw_text="Card transactions fail.",
        duplicate_group_key="payments:outage",
    )

    assert result.is_duplicate is True
    assert result.duplicate_of == ["INC-HIGH"]
    assert result.candidate_ids == ["INC-HIGH", "INC-CANDIDATE"]
    assert result.strategy == "pgvector_cosine_similarity"
    assert calls[0]["only_open"] is True
    assert calls[0]["exclude_incident_id"] == "INC-NEW"
    assert calls[0]["min_similarity"] == 0.45
