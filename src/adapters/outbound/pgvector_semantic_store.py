"""Adaptador outbound de embeddings semánticos sobre PostgreSQL y pgvector."""

from collections.abc import Iterator
from contextlib import contextmanager
import os
from typing import Protocol, cast

import psycopg
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from src.application.ports import DuplicateDetectorPort, IncidentSemanticSearchPort
from src.domain.models import (
    OPEN_DUPLICATE_STATUSES,
    DuplicateDetectionResult,
    IncidentStatus,
    SimilarIncidentMatch,
)
from src.adapters.outbound.sensitive_data import redact_sensitive_text

_EMBEDDING_DIMENSIONS = 768
_DUPLICATE_SIMILARITY_THRESHOLD = 0.80
_SNIPPET_LENGTH = 240


class EmbeddingsProvider(Protocol):
    """Parte mínima del proveedor de embeddings usada por este adaptador."""

    def embed_query(self, text: str) -> list[float]:
        """Genera un vector para una consulta o documento."""


class PgVectorIncidentSemanticStore(
    IncidentSemanticSearchPort, DuplicateDetectorPort
):
    """Indexa y busca incidentes con embeddings y distancia coseno pgvector.

    Las conexiones son de vida corta, una por operación. El proveedor puede
    inyectarse para pruebas o para sustituir Google sin alterar los puertos.
    """

    def __init__(
        self,
        dsn: str,
        embeddings: EmbeddingsProvider | None = None,
    ) -> None:
        if not dsn.strip():
            raise ValueError("dsn debe ser una cadena no vacía.")
        self._dsn = dsn
        self._embeddings = embeddings or GoogleGenerativeAIEmbeddings(
            model=os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001"),
            output_dimensionality=_EMBEDDING_DIMENSIONS,
            google_api_key=os.getenv("GEMINI_API_KEY"),
        )

    @contextmanager
    def _connection(self) -> Iterator[psycopg.Connection]:
        with psycopg.connect(self._dsn, row_factory=dict_row) as connection:
            self._initialize_schema(connection)
            register_vector(connection)
            yield connection

    @staticmethod
    def _initialize_schema(connection: psycopg.Connection) -> None:
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
        # pgvector's type must be committed before psycopg registers its adapter.
        connection.commit()
        connection.execute(
            f"""
            CREATE TABLE IF NOT EXISTS incident_embeddings (
                incident_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                component TEXT NOT NULL,
                status TEXT NOT NULL,
                embedding vector({_EMBEDDING_DIMENSIONS}) NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS incident_embeddings_embedding_hnsw
            ON incident_embeddings
            USING hnsw (embedding vector_cosine_ops)
            """
        )

    def index_incident(
        self,
        incident_id: str,
        title: str,
        raw_text: str,
        component: str,
        status: IncidentStatus,
    ) -> None:
        embedding = self._embed(f"{title}\n{raw_text}")
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO incident_embeddings (
                    incident_id, title, raw_text, component, status, embedding
                ) VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (incident_id) DO UPDATE SET
                    title = EXCLUDED.title,
                    raw_text = EXCLUDED.raw_text,
                    component = EXCLUDED.component,
                    status = EXCLUDED.status,
                    embedding = EXCLUDED.embedding
                """,
                (incident_id, title, raw_text, component, status, embedding),
            )

    def search_similar(
        self,
        query_text: str,
        limit: int = 5,
        only_open: bool = True,
        exclude_incident_id: str | None = None,
        min_similarity: float = 0.45,
    ) -> list[SimilarIncidentMatch]:
        if limit <= 0:
            return []
        if not 0.0 <= min_similarity <= 1.0:
            raise ValueError("min_similarity debe estar entre 0.0 y 1.0.")

        embedding = self._embed(query_text)
        if only_open:
            status_query = """
                SELECT incident_id, title, component, status, raw_text,
                       1 - (embedding <=> %s::vector) AS similarity_score
                FROM incident_embeddings
                WHERE status = ANY(%s)
                  AND 1 - (embedding <=> %s::vector) >= %s
                  AND (%s IS NULL OR incident_id <> %s)
                ORDER BY embedding <=> %s::vector
                LIMIT %s
            """
            status_parameters = (
                embedding,
                list(sorted(OPEN_DUPLICATE_STATUSES)),
                embedding,
                min_similarity,
                exclude_incident_id,
                exclude_incident_id,
                embedding,
                limit,
            )
        else:
            status_query = """
                SELECT
                    incident_id,
                    title,
                    component,
                    status,
                    raw_text,
                    1 - (embedding <=> %s::vector) AS similarity_score
                FROM incident_embeddings
                WHERE 1 - (embedding <=> %s::vector) >= %s
                  AND (%s IS NULL OR incident_id <> %s)
                ORDER BY embedding <=> %s::vector
                LIMIT %s
            """
            status_parameters = (
                embedding,
                min_similarity,
                exclude_incident_id,
                exclude_incident_id,
                embedding,
                limit,
            )

        with self._connection() as connection:
            rows = connection.execute(status_query, status_parameters).fetchall()

        return [
            SimilarIncidentMatch(
                incident_id=str(row["incident_id"]),
                title=str(row["title"]),
                component=str(row["component"]),
                status=cast(IncidentStatus, row["status"]),
                similarity_score=float(row["similarity_score"]),
                snippet=_make_snippet(str(row["raw_text"])),
            )
            for row in rows
        ]

    def detect_open_duplicates(
        self,
        incident_id: str,
        title: str,
        raw_text: str,
        duplicate_group_key: str,
    ) -> DuplicateDetectionResult:
        matches = self.search_similar(
            query_text=f"{title}\n{raw_text}",
            limit=5,
            only_open=True,
            exclude_incident_id=incident_id,
            min_similarity=0.45,
        )
        duplicate_ids = [
            match.incident_id
            for match in matches
            if match.similarity_score >= _DUPLICATE_SIMILARITY_THRESHOLD
        ]
        candidate_ids = [match.incident_id for match in matches]
        if duplicate_ids:
            rationale = (
                f"Se encontraron {len(duplicate_ids)} incidentes abiertos con "
                f"similitud coseno de al menos "
                f"{_DUPLICATE_SIMILARITY_THRESHOLD:.2f}; grupo informado: "
                f"{duplicate_group_key}."
            )
        else:
            rationale = (
                "No se encontraron incidentes abiertos que superen el umbral "
                f"de similitud coseno {_DUPLICATE_SIMILARITY_THRESHOLD:.2f}; "
                f"grupo informado: {duplicate_group_key}."
            )
        return DuplicateDetectionResult(
            is_duplicate=bool(duplicate_ids),
            duplicate_of=duplicate_ids,
            strategy="pgvector_cosine_similarity",
            rationale=rationale,
            candidate_ids=candidate_ids,
        )

    def _embed(self, text: str) -> list[float]:
        vector = self._embeddings.embed_query(redact_sensitive_text(text))
        if len(vector) != _EMBEDDING_DIMENSIONS:
            raise ValueError(
                "El proveedor debe devolver embeddings de "
                f"{_EMBEDDING_DIMENSIONS} dimensiones; recibió {len(vector)}."
            )
        return vector


def _make_snippet(raw_text: str) -> str:
    normalized = " ".join(raw_text.split())
    if len(normalized) <= _SNIPPET_LENGTH:
        return normalized
    return normalized[: _SNIPPET_LENGTH - 1].rstrip() + "…"
