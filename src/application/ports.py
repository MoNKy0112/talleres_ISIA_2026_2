"""Puertos secundarios que la aplicación necesita de la persistencia."""

from typing import Protocol, runtime_checkable

from src.domain.models import (
    DuplicateDetectionResult,
    Incident,
    IncidentStatus,
    SimilarIncidentMatch,
    TriageResult,
)


@runtime_checkable
class TriageClassifierPort(Protocol):
    """Contrato para clasificadores sustituibles de reportes de incidentes."""

    def classify(self, incident_id: str, raw_text: str) -> TriageResult:
        """Clasifica un reporte sin decidir la política de uso de persistencia."""


@runtime_checkable
class IncidentRepositoryPort(Protocol):
    """Contrato estructural para almacenar y consultar incidentes."""

    def save_incident(self, incident: Incident) -> None:
        """Persiste un incidente."""

    def get_incident(self, incident_id: str) -> Incident | None:
        """Obtiene un incidente o devuelve None cuando el ID no existe."""

    def incident_id_exists(self, incident_id: str) -> bool:
        """Indica si el identificador ya está persistido."""

    def find_open_duplicates(
        self,
        duplicate_group_key: str,
        open_statuses: frozenset[IncidentStatus],
        exclude_incident_id: str,
    ) -> list[Incident]:
        """Consulta coincidencias usando la política de estados suministrada."""

    def list_active_incidents(
        self, component_filter: str | None = None
    ) -> list[Incident]:
        """Lista incidentes OPEN o IN_PROGRESS, opcionalmente por componente."""

    def check_health(self) -> bool:
        """Indica si el repositorio puede atender consultas."""


@runtime_checkable
class IncidentSemanticSearchPort(Protocol):
    """Contrato para indexar incidentes y buscar reportes semánticamente similares."""

    def index_incident(
        self,
        incident_id: str,
        title: str,
        raw_text: str,
        component: str,
        status: IncidentStatus,
    ) -> None:
        """Crea o actualiza el embedding y sus metadatos persistidos."""

    def search_similar(
        self,
        query_text: str,
        limit: int = 5,
        only_open: bool = True,
        exclude_incident_id: str | None = None,
        min_similarity: float = 0.45,
    ) -> list[SimilarIncidentMatch]:
        """Devuelve coincidencias ordenadas por similitud coseno descendente."""


@runtime_checkable
class DuplicateDetectorPort(Protocol):
    """Contrato para detectar duplicados entre incidentes todavía abiertos."""

    def detect_open_duplicates(
        self,
        incident_id: str,
        title: str,
        raw_text: str,
        duplicate_group_key: str,
    ) -> DuplicateDetectionResult:
        """Evalúa si el reporte coincide con incidentes abiertos indexados."""
