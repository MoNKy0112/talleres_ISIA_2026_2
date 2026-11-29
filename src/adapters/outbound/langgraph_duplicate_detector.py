"""Duplicate detectors composed from repository, vector search, and Gemini."""

from typing import TypedDict

from typing_extensions import NotRequired

from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from src.application.ports import (
    DuplicateDetectorPort,
    IncidentRepositoryPort,
    IncidentSemanticSearchPort,
)
from src.domain.models import (
    OPEN_DUPLICATE_STATUSES,
    DuplicateDetectionResult,
    SimilarIncidentMatch,
)


class _DuplicateDecision(BaseModel):
    """Structured, adapter-private response expected from the LLM."""

    duplicate_ids: list[str] = Field(
        description="IDs of candidates that represent the same failure or likely root cause."
    )
    rationale: str = Field(
        description="Brief explanation of why selected incidents are duplicates."
    )


class _DuplicateGraphState(TypedDict):
    incident_id: str
    title: str
    raw_text: str
    duplicate_group_key: str
    candidates: list[SimilarIncidentMatch]
    semantic_error: NotRequired[bool]
    result: NotRequired[DuplicateDetectionResult]


class HeuristicDuplicateDetector(DuplicateDetectorPort):
    """Deterministic fallback using the repository's duplicate-group query."""

    def __init__(self, repository: IncidentRepositoryPort) -> None:
        self._repository = repository

    def detect_open_duplicates(
        self,
        incident_id: str,
        title: str,
        raw_text: str,
        duplicate_group_key: str,
    ) -> DuplicateDetectionResult:
        del title, raw_text
        duplicates = self._repository.find_open_duplicates(
            duplicate_group_key=duplicate_group_key,
            open_statuses=OPEN_DUPLICATE_STATUSES,
            exclude_incident_id=incident_id,
        )
        duplicate_ids = [item.incident_id for item in duplicates]
        if duplicate_ids:
            rationale = (
                "Se encontraron incidentes activos con el mismo "
                "duplicate_group_key."
            )
        else:
            rationale = (
                "No se encontraron incidentes activos con el mismo "
                "duplicate_group_key."
            )
        return DuplicateDetectionResult(
            is_duplicate=bool(duplicate_ids),
            duplicate_of=duplicate_ids,
            strategy="heuristic_duplicate_group_key",
            rationale=rationale,
            candidate_ids=duplicate_ids,
        )


class LangGraphDuplicateDetector(DuplicateDetectorPort):
    """Retrieve semantic candidates, verify with Gemini, and fall back safely."""

    def __init__(
        self,
        semantic_store: IncidentSemanticSearchPort,
        heuristic_detector: DuplicateDetectorPort,
        *,
        llm: object | None = None,
        model_name: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self._semantic_store = semantic_store
        self._heuristic_detector = heuristic_detector
        self._llm = llm
        self._model_name = model_name
        self._api_key = api_key
        graph = StateGraph(_DuplicateGraphState)
        graph.add_node("retrieve_candidates", self.retrieve_candidates)
        graph.add_node("verify_duplicates", self.verify_duplicates)
        graph.add_node("fallback_heuristic", self.fallback_heuristic)
        graph.add_edge(START, "retrieve_candidates")
        graph.add_conditional_edges(
            "retrieve_candidates",
            self.route_after_retrieval,
            {
                "verify_duplicates": "verify_duplicates",
                "fallback_heuristic": "fallback_heuristic",
                END: END,
            },
        )
        graph.add_edge("verify_duplicates", END)
        graph.add_edge("fallback_heuristic", END)
        self._graph = graph.compile()

    def detect_open_duplicates(
        self,
        incident_id: str,
        title: str,
        raw_text: str,
        duplicate_group_key: str,
    ) -> DuplicateDetectionResult:
        state = self._graph.invoke(
            {
                "incident_id": incident_id,
                "title": title,
                "raw_text": raw_text,
                "duplicate_group_key": duplicate_group_key,
                "candidates": [],
            }
        )
        result = state.get("result")
        if result is None:
            raise RuntimeError("El grafo de detección no produjo un resultado.")
        return result

    def retrieve_candidates(
        self, state: _DuplicateGraphState
    ) -> dict[str, object]:
        try:
            candidates = self._semantic_store.search_similar(
                query_text=f"{state['title']}\n{state['raw_text']}",
                limit=5,
                only_open=True,
                exclude_incident_id=state["incident_id"],
                min_similarity=0.50,
            )
            if not candidates:
                return {
                    "candidates": [],
                    "result": DuplicateDetectionResult(
                        is_duplicate=False,
                        duplicate_of=[],
                        strategy="semantic_short_circuit",
                        rationale=(
                            "La búsqueda semántica no encontró candidatos; "
                            "se omitió la verificación con LLM."
                        ),
                        candidate_ids=[],
                    ),
                }
            return {"candidates": candidates}
        except Exception:
            return {"candidates": [], "semantic_error": True}

    @staticmethod
    def route_after_retrieval(state: _DuplicateGraphState) -> str:
        if state.get("semantic_error"):
            return "fallback_heuristic"
        if not state.get("candidates"):
            return END
        return "verify_duplicates"

    def verify_duplicates(
        self, state: _DuplicateGraphState
    ) -> dict[str, DuplicateDetectionResult]:
        try:
            if not self._api_key:
                raise RuntimeError("GEMINI_API_KEY no está configurada.")
            structured_llm = self._structured_llm()
            candidates = [
                {
                    "incident_id": item.incident_id,
                    "title": item.title,
                    "component": item.component,
                    "status": item.status,
                    "similarity_score": item.similarity_score,
                    "snippet": item.snippet,
                }
                for item in state["candidates"]
            ]
            decision = structured_llm.invoke(
                [
                    (
                        "system",
                        "Decide si cada candidato describe la misma falla o una "
                        "causa raíz probablemente compartida con el incidente nuevo. "
                        "No marques incidentes como duplicados solo por compartir "
                        "componente o categoría. Devuelve únicamente IDs presentes "
                        "en los candidatos y explica brevemente la decisión.",
                    ),
                    (
                        "human",
                        f"Incidente nuevo:\nTítulo: {state['title']}\n"
                        f"Reporte: {state['raw_text']}\n"
                        f"duplicate_group_key: {state['duplicate_group_key']}\n\n"
                        f"Candidatos:\n{candidates}",
                    ),
                ]
            )
            allowed_ids = {item.incident_id for item in state["candidates"]}
            duplicate_ids = [
                incident_id
                for incident_id in decision.duplicate_ids
                if incident_id in allowed_ids
            ]
            return {
                "result": DuplicateDetectionResult(
                    is_duplicate=bool(duplicate_ids),
                    duplicate_of=duplicate_ids,
                    strategy="langgraph_llm_verification",
                    rationale=decision.rationale,
                    candidate_ids=[item.incident_id for item in state["candidates"]],
                )
            }
        except Exception:
            fallback = self._heuristic_detector.detect_open_duplicates(
                incident_id=state["incident_id"],
                title=state["title"],
                raw_text=state["raw_text"],
                duplicate_group_key=state["duplicate_group_key"],
            )
            return {
                "result": DuplicateDetectionResult(
                    is_duplicate=fallback.is_duplicate,
                    duplicate_of=fallback.duplicate_of,
                    strategy="heuristic_fallback",
                    rationale=(
                        "Falló la verificación semántica con LLM; "
                        f"{fallback.rationale}"
                    ),
                    candidate_ids=[
                        item.incident_id for item in state["candidates"]
                    ],
                )
            }

    def fallback_heuristic(
        self, state: _DuplicateGraphState
    ) -> dict[str, DuplicateDetectionResult]:
        fallback = self._heuristic_detector.detect_open_duplicates(
            incident_id=state["incident_id"],
            title=state["title"],
            raw_text=state["raw_text"],
            duplicate_group_key=state["duplicate_group_key"],
        )
        return {
            "result": DuplicateDetectionResult(
                is_duplicate=fallback.is_duplicate,
                duplicate_of=fallback.duplicate_of,
                strategy="heuristic_fallback",
                rationale=(
                    "No fue posible recuperar candidatos semánticos; "
                    f"{fallback.rationale}"
                ),
                candidate_ids=fallback.candidate_ids,
            )
        }

    def _structured_llm(self):
        if self._llm is None:
            llm = ChatGoogleGenerativeAI(
                model=self._model_name or "gemini-2.5-flash",
                google_api_key=self._api_key,
                temperature=0,
                timeout=30,
            )
            self._llm = llm.with_structured_output(_DuplicateDecision)
        return self._llm
