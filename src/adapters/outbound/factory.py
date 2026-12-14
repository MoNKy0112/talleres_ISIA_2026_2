"""Composition boundary for choosing the configured persistence adapter."""

import os

from src.adapters.outbound.langgraph_duplicate_detector import (
    HeuristicDuplicateDetector,
    LangGraphDuplicateDetector,
)
from src.adapters.outbound.langgraph_triage_agent import (
    LangGraphTriageAgent,
    RuleBasedTriageClassifier,
)
from src.adapters.outbound.observability import configure_mlflow_tracing
from src.adapters.outbound.postgres_repository import PostgresIncidentRepository
from src.adapters.outbound.pgvector_semantic_store import PgVectorIncidentSemanticStore
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.ports import IncidentRepositoryPort
from src.application.services import IncidentService


def create_repository(database_url: str | None = None) -> IncidentRepositoryPort:
    """Build the configured repository; default to in-memory SQLite."""
    url = database_url if database_url is not None else os.getenv(
        "DATABASE_URL", "sqlite:///:memory:"
    )
    if url.startswith(("postgresql://", "postgres://")):
        return PostgresIncidentRepository(url)
    if not url.startswith("sqlite:///"):
        raise ValueError(f"Unsupported DATABASE_URL scheme: {url!r}")

    database_path = url[len("sqlite:///") :]
    if not database_path:
        raise ValueError("SQLite DATABASE_URL must include a database path.")
    if database_path.startswith("//"):
        database_path = database_path[1:]
    return SQLiteIncidentRepository(database_path)


def create_incident_service(database_url: str | None = None) -> IncidentService:
    """Compose repositories and optional semantic capabilities for the service."""
    configure_mlflow_tracing()
    url = database_url if database_url is not None else os.getenv(
        "DATABASE_URL", "sqlite:///:memory:"
    )
    repository = create_repository(url)
    heuristic_detector = HeuristicDuplicateDetector(repository)
    api_key = os.getenv("GEMINI_API_KEY")
    semantic_store = None
    duplicate_detector = heuristic_detector

    if url.startswith(("postgresql://", "postgres://")) and api_key:
        semantic_store = PgVectorIncidentSemanticStore(url)
        duplicate_detector = LangGraphDuplicateDetector(
            semantic_store,
            heuristic_detector,
            model_name=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            api_key=api_key,
        )

    if api_key:
        triage_classifier = LangGraphTriageAgent(
            semantic_search=semantic_store,
            model_name=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            api_key=api_key,
        )
    else:
        triage_classifier = RuleBasedTriageClassifier(
            strategy="heuristic_fallback"
        )

    return IncidentService(
        repository,
        semantic_store=semantic_store,
        duplicate_detector=duplicate_detector,
        triage_classifier=triage_classifier,
    )
