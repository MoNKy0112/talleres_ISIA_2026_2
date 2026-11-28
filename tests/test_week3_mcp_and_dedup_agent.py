"""Offline integration tests for semantic deduplication and MCP tools."""

import asyncio
import math
import re
from types import SimpleNamespace

from src.adapters.inbound.mcp_server import create_mcp_server
from src.adapters.outbound.langgraph_duplicate_detector import (
    LangGraphDuplicateDetector,
)
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.services import IncidentService
from src.domain.models import SimilarIncidentMatch


_FEATURE_GROUPS = (
    {
        "payment",
        "payments",
        "pago",
        "pagos",
        "cobro",
        "cobros",
        "pasarela",
        "gateway",
        "card",
        "tarjeta",
        "checkout",
        "compra",
        "compras",
    },
    {
        "502",
        "error",
        "errores",
        "fallo",
        "falla",
        "failing",
        "failure",
        "unavailable",
        "incompleta",
        "completar",
        "completar",
    },
    {"redis"},
    {"cache"},
    {"latency", "latencia", "lento", "lenta", "slow"},
    {"memory", "memoria", "pressure", "presion", "eviction", "evictions"},
    {"connection", "connections", "conexiones", "pool", "exhaustion"},
    {"deploy", "deployment", "despliegue"},
    {"customer", "clientes"},
    {"database", "base", "datos"},
)


def _vectorize(text: str) -> list[float]:
    words = set(re.findall(r"[a-z0-9áéíóúüñ]+", text.lower()))
    return [float(bool(words & group)) for group in _FEATURE_GROUPS]


def _cosine(left: list[float], right: list[float]) -> float:
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        return 0.0
    return sum(a * b for a, b in zip(left, right, strict=True)) / (
        left_norm * right_norm
    )


class InMemorySemanticSearch:
    """Tiny offline semantic port double using hand-built cosine features."""

    def __init__(self) -> None:
        self._records: dict[str, tuple[str, str, str, str, list[float]]] = {}
        self.search_calls: list[dict[str, object]] = []

    def index_incident(
        self,
        incident_id: str,
        title: str,
        raw_text: str,
        component: str,
        status: str,
    ) -> None:
        self._records[incident_id] = (
            title,
            raw_text,
            component,
            status,
            _vectorize(f"{title}\n{raw_text}"),
        )

    def search_similar(
        self,
        query_text: str,
        limit: int = 5,
        only_open: bool = True,
        exclude_incident_id: str | None = None,
        min_similarity: float = 0.45,
    ) -> list[SimilarIncidentMatch]:
        self.search_calls.append(
            {
                "query_text": query_text,
                "limit": limit,
                "only_open": only_open,
                "exclude_incident_id": exclude_incident_id,
                "min_similarity": min_similarity,
            }
        )
        query_vector = _vectorize(query_text)
        results: list[SimilarIncidentMatch] = []
        for incident_id, (title, raw_text, component, status, vector) in (
            self._records.items()
        ):
            if incident_id == exclude_incident_id:
                continue
            if only_open and status not in {
                "OPEN",
                "IN_PROGRESS",
                "ESCALATION_REQUIRED",
            }:
                continue
            score = _cosine(query_vector, vector)
            if score >= min_similarity:
                results.append(
                    SimilarIncidentMatch(
                        incident_id=incident_id,
                        title=title,
                        component=component,
                        status=status,  # type: ignore[arg-type]
                        similarity_score=score,
                        snippet=raw_text[:240],
                    )
                )
        return sorted(
            results,
            key=lambda result: result.similarity_score,
            reverse=True,
        )[:limit]


class DeterministicLLM:
    """Fake structured LLM with a configured decision or an injected failure."""

    def __init__(
        self,
        duplicate_ids: list[str] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.duplicate_ids = duplicate_ids or []
        self.error = error
        self.calls = 0

    def invoke(self, _messages):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return SimpleNamespace(
            duplicate_ids=self.duplicate_ids,
            rationale="Decisión determinista del doble offline.",
        )


class HeuristicFallback:
    def __init__(self, duplicate_ids: list[str] | None = None) -> None:
        self.duplicate_ids = duplicate_ids or []
        self.calls = 0

    def detect_open_duplicates(self, **_kwargs):
        self.calls += 1
        return SimpleNamespace(
            is_duplicate=bool(self.duplicate_ids),
            duplicate_of=self.duplicate_ids,
            strategy="heuristic_duplicate_group_key",
            rationale="Resultado heurístico de prueba.",
            candidate_ids=self.duplicate_ids,
        )


def _new_detector(
    semantic_store: InMemorySemanticSearch,
    llm: DeterministicLLM,
    heuristic: HeuristicFallback | None = None,
) -> LangGraphDuplicateDetector:
    return LangGraphDuplicateDetector(
        semantic_store,
        heuristic or HeuristicFallback(),
        llm=llm,
        api_key="offline-test-key",
    )


def test_paraphrased_payment_incidents_are_verified_as_duplicates() -> None:
    semantic_store = InMemorySemanticSearch()
    semantic_store.index_incident(
        "INC-3101",
        "Error 502 en pasarela de pagos",
        "URGENTE: El gateway de pagos devuelve HTTP 502 Bad Gateway en cobros con tarjeta.",
        "payments-gateway",
        "OPEN",
    )
    llm = DeterministicLLM(["INC-3101"])
    detector = _new_detector(semantic_store, llm)

    result = detector.detect_open_duplicates(
        incident_id="INC-3102",
        title="Fallo al finalizar compra en checkout",
        raw_text=(
            "Los clientes reportan que no pueden completar compras con tarjeta "
            "en la tienda web desde hace 10 minutos."
        ),
        duplicate_group_key="payments-gateway:http-502-outage",
    )

    assert result.is_duplicate is True
    assert result.duplicate_of == ["INC-3101"]
    assert result.strategy == "langgraph_llm_verification"
    assert llm.calls == 1
    assert semantic_store.search_calls[0]["min_similarity"] == 0.50


def test_llm_rejects_high_similarity_redis_false_positive() -> None:
    semantic_store = InMemorySemanticSearch()
    candidate_title = "Redis cache latency"
    candidate_text = (
        "Redis cache latency follows memory pressure and key evictions."
    )
    query_title = "Redis cache latency"
    query_text = (
        "Redis cache latency is caused by connection pool exhaustion after "
        "a deployment."
    )
    semantic_store.index_incident(
        "INC-REDIS-MEMORY",
        candidate_title,
        candidate_text,
        "redis",
        "OPEN",
    )
    assert (
        _cosine(
            _vectorize(f"{query_title}\n{query_text}"),
            _vectorize(f"{candidate_title}\n{candidate_text}"),
        )
        > 0.50
    )
    llm = DeterministicLLM([])
    detector = _new_detector(semantic_store, llm)

    result = detector.detect_open_duplicates(
        incident_id="INC-REDIS-CONNECTIONS",
        title=query_title,
        raw_text=query_text,
        duplicate_group_key="redis:cache-latency",
    )

    assert result.candidate_ids == ["INC-REDIS-MEMORY"]
    assert result.is_duplicate is False
    assert result.duplicate_of == []
    assert result.strategy == "langgraph_llm_verification"
    assert llm.calls == 1


def test_no_candidates_short_circuits_without_calling_llm() -> None:
    llm = DeterministicLLM(["SHOULD-NOT-BE-USED"])
    detector = _new_detector(InMemorySemanticSearch(), llm)

    result = detector.detect_open_duplicates(
        "INC-NO-MATCH",
        "Unrelated service",
        "A customer cannot load a report.",
        "reporting:load-failure",
    )

    assert result.is_duplicate is False
    assert result.strategy == "semantic_short_circuit"
    assert llm.calls == 0


def test_llm_exception_routes_to_heuristic_fallback() -> None:
    semantic_store = InMemorySemanticSearch()
    semantic_store.index_incident(
        "INC-3101",
        "Error 502 en pasarela de pagos",
        "Gateway payments fail with error 502 on card transactions.",
        "payments-gateway",
        "OPEN",
    )
    heuristic = HeuristicFallback(["INC-HEURISTIC"])
    llm = DeterministicLLM(error=TimeoutError("offline Gemini timeout"))
    detector = _new_detector(semantic_store, llm, heuristic)

    result = detector.detect_open_duplicates(
        "INC-3102",
        "Fallo al finalizar compra en checkout",
        "Clients cannot complete purchases with card in the web store.",
        "payments-gateway:http-502-outage",
    )

    assert result.is_duplicate is True
    assert result.duplicate_of == ["INC-HEURISTIC"]
    assert result.strategy == "heuristic_fallback"
    assert llm.calls == 1
    assert heuristic.calls == 1


def test_mcp_create_and_search_tools_run_against_offline_doubles() -> None:
    repository = SQLiteIncidentRepository()
    semantic_store = InMemorySemanticSearch()
    service = IncidentService(repository, semantic_store=semantic_store)
    mcp = create_mcp_server(service)

    async def invoke_tools():
        created = await mcp.call_tool(
            "create_incident",
            {
                "incident_id": "INC-MCP-WEEK3",
                "title": "Error 502 en pasarela de pagos",
                "raw_text": (
                    "El gateway de pagos devuelve HTTP 502 en cobros con tarjeta."
                ),
            },
        )
        assert created.is_error is False
        assert created.structured_content["incident_id"] == "INC-MCP-WEEK3"

        matches = await mcp.call_tool(
            "search_similar_incidents",
            {
                "query": "Fallo en checkout: clientes no pueden pagar con tarjeta",
                "limit": 5,
                "only_open": True,
            },
        )
        assert matches.is_error is False
        results = matches.structured_content["result"]
        assert results[0]["incident_id"] == "INC-MCP-WEEK3"
        assert {
            "incident_id",
            "title",
            "component",
            "status",
            "similarity_score",
            "snippet",
        } <= results[0].keys()

    try:
        asyncio.run(invoke_tools())
    finally:
        repository.close()
