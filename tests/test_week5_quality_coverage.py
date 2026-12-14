"""Contract-focused offline edge cases for domain rules and application services."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.services import (
    IncidentNotFoundError,
    IncidentService,
    ValidationError,
)
from src.domain.models import Incident, SimilarIncidentMatch
from src.domain.sla_calculator import evaluate_sla_status
from src.domain.triage_rules import classify_incident_report


def _incident(
    severity: str,
    created_at: datetime,
    *,
    status: str = "OPEN",
    resolved_at: datetime | None = None,
) -> Incident:
    return Incident(
        incident_id=f"INC-{severity}",
        title=f"Incident {severity}",
        component="test-component",
        severity=severity,  # type: ignore[arg-type]
        status=status,  # type: ignore[arg-type]
        created_at=created_at,
        resolved_at=resolved_at,
    )


@pytest.mark.parametrize(
    ("severity", "created_at", "reference_time", "expected_elapsed"),
    [
        # P2 cuenta solo una hora el viernes y una el lunes.
        ("P2", datetime(2026, 11, 6, 17), datetime(2026, 11, 9, 9), 120),
        # P0 cuenta las 64 horas naturales del mismo intervalo.
        ("P0", datetime(2026, 11, 6, 17), datetime(2026, 11, 9, 9), 3840),
        # Antes de apertura no cuenta; el intervalo empieza a las 08:00.
        ("P2", datetime(2026, 11, 9, 7), datetime(2026, 11, 9, 9), 60),
        # Después del cierre no cuenta; el siguiente día hábil empieza a las 08:00.
        ("P2", datetime(2026, 11, 6, 19), datetime(2026, 11, 9, 9), 60),
        # Fin exclusivo de jornada: 08:00–18:00 son 600 minutos.
        ("P3", datetime(2026, 11, 9, 8), datetime(2026, 11, 9, 18), 600),
    ],
)
def test_sla_distinguishes_business_hours_from_continuous_time(
    severity, created_at, reference_time, expected_elapsed
):
    result = evaluate_sla_status(
        _incident(severity, created_at),
        reference_time,
    )

    assert result.elapsed_minutes == expected_elapsed
    assert result.allowed_minutes == {"P0": 60, "P2": 480, "P3": 1440}[severity]


def test_sla_escalation_and_breach_boundaries_are_distinct():
    start = datetime(2026, 11, 9, 8)
    before_escalation = evaluate_sla_status(
        _incident("P2", start),
        datetime(2026, 11, 9, 13, 59),
    )
    at_escalation = evaluate_sla_status(
        _incident("P2", start),
        datetime(2026, 11, 9, 14),
    )
    at_deadline = evaluate_sla_status(
        _incident("P2", start),
        datetime(2026, 11, 9, 16),
    )
    after_deadline = evaluate_sla_status(
        _incident("P2", start),
        datetime(2026, 11, 9, 16, 1),
    )

    assert before_escalation.elapsed_minutes == 359
    assert before_escalation.requires_escalation is False
    assert at_escalation.elapsed_minutes == 360
    assert at_escalation.requires_escalation is True
    assert at_deadline.is_breached is False
    assert at_deadline.remaining_minutes == 0
    assert after_deadline.is_breached is True
    assert after_deadline.exceeded_minutes == 1


def test_sla_normalizes_offsets_and_rejects_reference_before_creation():
    incident = _incident(
        "P0",
        datetime(2026, 11, 9, 10, tzinfo=timezone.utc),
    )
    same_instant = evaluate_sla_status(
        incident,
        datetime.fromisoformat("2026-11-09T12:00:00+02:00"),
    )

    assert same_instant.elapsed_minutes == 0
    with pytest.raises(ValueError, match="anterior a la creación"):
        evaluate_sla_status(incident, datetime(2026, 11, 9, 9, tzinfo=timezone.utc))


@pytest.mark.parametrize(
    ("raw_text", "severity", "component", "team", "group_key"),
    [
        (
            "Cambiar company_id permite ver facturas pertenecientes a otra empresa.",
            "P0",
            "reporting-api",
            "Security-IAM",
            "reporting-api:cross_tenant_invoice_exposure",
        ),
        (
            "PostgreSQL llegó a 94% del pool de conexiones y hay timeouts.",
            "P1",
            "database-cluster",
            "Data-DBA",
            "database-cluster:connection_pool_saturation",
        ),
        (
            "La pasarela de pagos devuelve 502 y ningún comercio puede cobrar.",
            "P0",
            "payments-gateway",
            "Backend-Core",
            "payments-gateway:http-502-outage",
        ),
        (
            "El gateway de pagos devuelve 502 en algunas compras con tarjeta.",
            "P2",
            "payments-gateway",
            "Backend-Core",
            "payments-gateway:http-502-outage",
        ),
        (
            "Una cuenta quedó bloqueada y no puede ingresar.",
            "P2",
            "auth-identity",
            "Security-IAM",
            "auth-identity:individual_account_lockout",
        ),
        (
            "El dashboard de reportes históricos tarda 4.5 segundos.",
            "P2",
            "reporting-dashboard",
            "Data-DBA",
            "reporting-dashboard:large_order_query_latency",
        ),
        (
            "El listado de planes para clientes corporativos tarda más de 3 segundos.",
            "P2",
            "customer-directory",
            "Data-DBA",
            "customer-directory:large_customer_list_latency",
        ),
        (
            "La exportación mensual a Excel tarda 20 segundos, pero termina.",
            "P2",
            "report-export",
            "Data-DBA",
            "report-export:slow_excel_export",
        ),
        (
            "Solicito cambiar el color del botón del monitor.",
            "P3",
            "frontend-ui",
            "Backend-Core",
            "frontend-ui:export_button_color",
        ),
        (
            "El certificado TLS de staging requiere rotación programada.",
            "P3",
            "infra-certificates",
            "Platform-SRE",
            "infra-certificates:staging_certificate_rotation",
        ),
        (
            "La pantalla de bienvenida tiene un texto confuso.",
            "P3",
            "reporting-api",
            "Backend-Core",
            "reporting-api:unclassified_report",
        ),
    ],
)
def test_triage_classification_routes_match_contract(
    raw_text, severity, component, team, group_key
):
    result = classify_incident_report("INC-TRIAGE-EDGE", raw_text)

    assert result.incident_id == "INC-TRIAGE-EDGE"
    assert result.severity == severity
    assert result.component == component
    assert result.recommended_team == team
    assert result.duplicate_group_key == group_key
    assert result.rationale.strip()


@pytest.mark.parametrize(
    ("incident_id", "raw_text", "message"),
    [
        (" ", "texto", "incident_id"),
        ("INC-1", "", "raw_text"),
        ("INC-1", " \t ", "raw_text"),
    ],
)
def test_triage_rejects_blank_required_values(incident_id, raw_text, message):
    with pytest.raises(ValidationError, match=message):
        IncidentService().triage_incident(incident_id, raw_text)


@pytest.mark.parametrize(
    ("title", "raw_text", "incident_id", "status", "message"),
    [
        (" ", "reporte", "INC-1", "OPEN", "title"),
        ("Título", " ", "INC-1", "OPEN", "raw_text"),
        ("Título", "reporte", " ", "OPEN", "incident_id"),
        ("Título", "reporte", "INC-1", "UNKNOWN", "status"),
    ],
)
def test_create_incident_rejects_invalid_fields(
    title, raw_text, incident_id, status, message
):
    repository = SQLiteIncidentRepository()
    try:
        with pytest.raises(ValidationError, match=message):
            IncidentService(repository).create_incident(
                title=title,
                raw_text=raw_text,
                incident_id=incident_id,
                status=status,  # type: ignore[arg-type]
            )
        assert repository.incident_id_exists("INC-1") is False
    finally:
        repository.close()


def test_create_incident_reports_duplicate_identifier_without_overwriting():
    repository = SQLiteIncidentRepository()
    service = IncidentService(repository)
    try:
        created = service.create_incident(
            title="Primer reporte",
            raw_text="El gateway de pagos devuelve error 502 con tarjeta.",
            incident_id="INC-EXISTING",
        )

        assert created.incident_id == "INC-EXISTING"
        with pytest.raises(ValidationError, match="ya existe"):
            service.create_incident(
                title="Segundo reporte",
                raw_text="Otro reporte.",
                incident_id="INC-EXISTING",
            )
        assert repository.get_incident("INC-EXISTING").title == "Primer reporte"
    finally:
        repository.close()


def test_create_incident_without_repository_uses_current_missing_port_error():
    # Current service contract represents missing repository configuration as
    # ValidationError; RepositoryNotConfiguredError is not defined in services.py.
    with pytest.raises(ValidationError, match="repositorio.*no está configurado"):
        IncidentService().create_incident(title="Título", raw_text="Reporte")


def test_create_incident_marks_existing_active_incident_as_duplicate():
    repository = SQLiteIncidentRepository()
    service = IncidentService(repository)
    text = "La pasarela de pagos devuelve error 502 al cobrar con tarjeta."
    try:
        first = service.create_incident(
            title="Error de pagos",
            raw_text=text,
            incident_id="INC-DUP-FIRST",
        )
        second = service.create_incident(
            title="Sigue fallando el cobro",
            raw_text=text,
            incident_id="INC-DUP-SECOND",
        )

        assert first.is_duplicate is False
        assert first.duplicate_of == []
        assert second.is_duplicate is True
        assert second.duplicate_of == ["INC-DUP-FIRST"]
        assert repository.incident_id_exists("INC-DUP-SECOND") is True
    finally:
        repository.close()


class _SearchStore:
    def __init__(self, matches=None, error: Exception | None = None):
        self.matches = matches or []
        self.error = error
        self.call: dict[str, object] | None = None

    def search_similar(self, **kwargs):
        self.call = kwargs
        if self.error is not None:
            raise self.error
        return self.matches


def test_search_similar_incidents_validates_query_and_limit_types():
    service = IncidentService(_SearchStore())
    invalid_arguments = [
        ("", 5),
        ("   ", 5),
        ("query", 0),
        ("query", -1),
        ("query", 1.5),
        (None, 5),
    ]

    for query, limit in invalid_arguments:
        with pytest.raises(ValidationError):
            service.search_similar_incidents(query, limit=limit)  # type: ignore[arg-type]


def test_search_similar_incidents_requires_store_and_wraps_store_errors():
    with pytest.raises(ValidationError, match="store.*no está configurado"):
        IncidentService().search_similar_incidents("database issue")

    service = IncidentService(semantic_store=_SearchStore(error=OSError("offline fake")))
    with pytest.raises(RuntimeError, match="offline fake") as raised:
        service.search_similar_incidents("database issue")
    assert isinstance(raised.value.__cause__, OSError)


def test_search_similar_incidents_forwards_filters_and_returns_matches():
    match = SimilarIncidentMatch(
        incident_id="INC-MATCH",
        title="PostgreSQL connection saturation",
        component="database-cluster",
        status="OPEN",
        similarity_score=0.87,
        snippet="El pool de conexiones está al límite.",
    )
    store = _SearchStore(matches=[match])

    results = IncidentService(semantic_store=store).search_similar_incidents(
        "pool de conexiones",
        limit=2,
        only_open=False,
    )

    assert results == [match]
    assert store.call == {
        "query_text": "pool de conexiones",
        "limit": 2,
        "only_open": False,
    }


def test_sla_service_distinguishes_missing_repository_from_missing_incident():
    with pytest.raises(ValidationError, match="repositorio.*no está configurado"):
        IncidentService().evaluate_incident_sla("INC-ABSENT")

    repository = SQLiteIncidentRepository()
    try:
        with pytest.raises(IncidentNotFoundError, match="INC-ABSENT"):
            IncidentService(repository).evaluate_incident_sla("INC-ABSENT")
    finally:
        repository.close()
