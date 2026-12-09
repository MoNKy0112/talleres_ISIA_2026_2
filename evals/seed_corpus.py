"""Prepare the isolated evaluation database and seed its canonical corpus."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import unquote, urlsplit

import psycopg

from src.adapters.outbound.factory import create_repository
from src.adapters.outbound.pgvector_semantic_store import (
    PgVectorIncidentSemanticStore,
)
from src.application.ports import IncidentRepositoryPort, IncidentSemanticSearchPort
from src.domain.models import Incident

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SAMPLE_PATH = PROJECT_ROOT / "data" / "sample_incidents.json"

CANONICAL_IDS = (
    "INC-1001",
    "INC-1002",
    "INC-1003",
    "INC-1004",
    "INC-1005",
    "INC-1007",
    "INC-1009",
    "INC-1010",
)
RESERVED_QUERY_IDS = frozenset({"INC-1006", "INC-1008"})

# Stable evaluation metadata, deliberately independent of model-generated triage.
CANONICAL_METADATA: dict[str, dict[str, str]] = {
    "INC-1001": {
        "title": "Payment gateway returns HTTP 502",
        "component": "payments-gateway",
        "severity": "P0",
        "recommended_team": "Backend-Core",
        "duplicate_group_key": "payments-gateway:http-502-outage",
    },
    "INC-1002": {
        "title": "Customer account is locked",
        "component": "identity-access",
        "severity": "P1",
        "recommended_team": "Security-IAM",
        "duplicate_group_key": "identity-access:account-lockout",
    },
    "INC-1003": {
        "title": "Historical reports dashboard is slow",
        "component": "reporting",
        "severity": "P2",
        "recommended_team": "Data-DBA",
        "duplicate_group_key": "reporting:dashboard-latency",
    },
    "INC-1004": {
        "title": "Request to change CSV export button color",
        "component": "reporting",
        "severity": "P3",
        "recommended_team": "Backend-Core",
        "duplicate_group_key": "reporting:csv-export-ui",
    },
    "INC-1005": {
        "title": "PostgreSQL connection pool near capacity",
        "component": "billing-database",
        "severity": "P1",
        "recommended_team": "Data-DBA",
        "duplicate_group_key": "billing-database:connection-pool-capacity",
    },
    "INC-1007": {
        "title": "Cross-tenant invoice exposure in PDF report",
        "component": "reporting-security",
        "severity": "P0",
        "recommended_team": "Security-IAM",
        "duplicate_group_key": "reporting:cross-tenant-data-exposure",
    },
    "INC-1009": {
        "title": "Monthly Excel export takes 20 seconds",
        "component": "reporting",
        "severity": "P2",
        "recommended_team": "Data-DBA",
        "duplicate_group_key": "reporting:monthly-export-latency",
    },
    "INC-1010": {
        "title": "Staging TLS certificate expires in 14 days",
        "component": "platform-security",
        "severity": "P2",
        "recommended_team": "Platform-SRE",
        "duplicate_group_key": "platform:staging-tls-certificate",
    },
}


def _database_identity(database_url: str) -> tuple[str, str, int | None, str]:
    """Return normalized connection identity, excluding credentials."""
    parsed = urlsplit(database_url)
    database = unquote(parsed.path.lstrip("/"))
    if not parsed.hostname or not database:
        raise ValueError("La URL PostgreSQL debe incluir host y nombre de base.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("La URL PostgreSQL contiene un puerto inválido.") from exc
    scheme = parsed.scheme.lower()
    if scheme == "postgres":
        scheme = "postgresql"
    port = parsed.port
    if port == 5432:
        port = None
    return (
        scheme,
        parsed.hostname.lower(),
        port,
        database,
    )


def _validate_eval_dsn(eval_dsn: str, operational_dsn: str | None = None) -> None:
    if not eval_dsn or not eval_dsn.strip():
        raise ValueError("EVAL_DATABASE_URL debe ser una URL no vacía.")
    parsed = urlsplit(eval_dsn)
    if parsed.scheme.lower() not in {"postgresql", "postgres"}:
        raise ValueError("EVAL_DATABASE_URL debe usar esquema PostgreSQL.")
    identity = _database_identity(eval_dsn)
    database_name = identity[3]
    if database_name.lower() == "incidentops":
        raise ValueError(
            "EVAL_DATABASE_URL no puede apuntar a la base operativa incidentops."
        )
    if not database_name.lower().endswith("_eval"):
        raise ValueError("La base de EVAL_DATABASE_URL debe terminar en '_eval'.")
    if operational_dsn and operational_dsn.strip():
        operational_parsed = urlsplit(operational_dsn)
        if operational_parsed.scheme.lower() in {"postgresql", "postgres"}:
            if identity == _database_identity(operational_dsn):
                raise ValueError(
                    "EVAL_DATABASE_URL no puede coincidir con DATABASE_URL."
                )


def resolve_eval_database_url() -> str:
    """Return the isolated evaluation DSN after explicit safety checks."""
    eval_dsn = os.getenv("EVAL_DATABASE_URL", "")
    _validate_eval_dsn(eval_dsn, os.getenv("DATABASE_URL"))
    return eval_dsn


def reset_eval_tables(eval_dsn: str) -> None:
    """Truncate only known corpus tables in a validated evaluation database."""
    _validate_eval_dsn(eval_dsn, os.getenv("DATABASE_URL"))
    with psycopg.connect(eval_dsn) as connection:
        existing = connection.execute(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_name IN ('incident_embeddings', 'incidents')
            """
        ).fetchall()
        names = {row[0] for row in existing}
        tables = [
            f'"public"."{name}"'
            for name in ("incident_embeddings", "incidents")
            if name in names
        ]
        if tables:
            connection.execute(
                f"TRUNCATE TABLE {', '.join(tables)} "
                "RESTART IDENTITY CASCADE"
            )


class _Repository(Protocol):
    def save_incident(self, incident: Incident) -> None: ...


class _SemanticStore(Protocol):
    def index_incident(
        self,
        incident_id: str,
        title: str,
        raw_text: str,
        component: str,
        status: str,
    ) -> None: ...


def seed_eval_corpus(
    repository: IncidentRepositoryPort | _Repository,
    semantic_store: IncidentSemanticSearchPort | _SemanticStore | None = None,
    sample_path: str | Path = DEFAULT_SAMPLE_PATH,
) -> list[str]:
    """Persist and optionally semantically index the eight canonical incidents."""
    incidents = load_seed_corpus(sample_path)
    indexed_ids: list[str] = []
    for incident in incidents:
        repository.save_incident(incident)
        if semantic_store is not None:
            semantic_store.index_incident(
                incident.incident_id,
                incident.title,
                incident.raw_text or "",
                incident.component,
                incident.status,
            )
        indexed_ids.append(incident.incident_id)
    return indexed_ids


def load_seed_corpus(
    sample_path: str | Path = DEFAULT_SAMPLE_PATH,
) -> list[Incident]:
    """Load and validate the canonical incidents without accessing a database."""
    path = Path(sample_path)
    with path.open(encoding="utf-8") as sample_file:
        sample_records = json.load(sample_file)
    if not isinstance(sample_records, list):
        raise ValueError("El archivo de incidentes debe contener una lista JSON.")

    records_by_id: dict[str, dict[str, object]] = {}
    for record in sample_records:
        if not isinstance(record, dict):
            continue
        incident_id = record.get("id")
        if isinstance(incident_id, str):
            if incident_id in records_by_id:
                raise ValueError(f"ID de incidente duplicado en muestra: {incident_id}")
            records_by_id[incident_id] = record

    # Select from the source corpus by excluding only the two reserved query
    # records, then verify the resulting corpus matches the canonical contract.
    selected_ids = set(records_by_id) - RESERVED_QUERY_IDS
    expected_ids = set(CANONICAL_IDS)
    if selected_ids != expected_ids:
        missing = sorted(expected_ids - selected_ids)
        unexpected = sorted(selected_ids - expected_ids)
        raise ValueError(
            "La muestra debe contener exactamente el corpus canónico después "
            f"de excluir {sorted(RESERVED_QUERY_IDS)}; "
            f"faltantes={missing}, inesperados={unexpected}."
        )
    if set(CANONICAL_METADATA) != expected_ids:
        raise ValueError("Los metadatos no coinciden con los IDs canónicos.")

    incidents: list[Incident] = []
    for incident_id in CANONICAL_IDS:
        record = records_by_id[incident_id]
        raw_text = record.get("raw_text")
        created_at = record.get("created_at")
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise ValueError(f"El incidente {incident_id} no tiene raw_text válido.")
        if not isinstance(created_at, str):
            raise ValueError(f"El incidente {incident_id} no tiene created_at válido.")

        metadata = CANONICAL_METADATA[incident_id]
        incident = Incident(
            incident_id=incident_id,
            title=metadata["title"],
            component=metadata["component"],
            severity=metadata["severity"],  # type: ignore[arg-type]
            recommended_team=metadata["recommended_team"],  # type: ignore[arg-type]
            duplicate_group_key=metadata["duplicate_group_key"],
            status="OPEN",
            created_at=datetime.fromisoformat(created_at),
            raw_text=raw_text,
        )
        incidents.append(incident)

    return incidents


def prepare_eval_environment() -> list[str]:
    """Reset, compose and seed the isolated evaluation environment."""
    eval_dsn = resolve_eval_database_url()
    reset_eval_tables(eval_dsn)
    repository = create_repository(eval_dsn)
    semantic_store = PgVectorIncidentSemanticStore(dsn=eval_dsn)
    return seed_eval_corpus(repository, semantic_store)


def main() -> None:
    """Validate required environment and print the indexed corpus IDs."""
    if not os.getenv("GEMINI_API_KEY", "").strip():
        raise SystemExit("GEMINI_API_KEY es obligatoria para indexar embeddings.")
    resolve_eval_database_url()
    incident_ids = prepare_eval_environment()
    print("Incidentes indexados en db-eval:")
    for incident_id in incident_ids:
        print(incident_id)


if __name__ == "__main__":
    main()
