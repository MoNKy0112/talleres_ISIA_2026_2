"""Offline BDD acceptance tests for the LangGraph triage agent."""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from src.adapters.inbound.api.app import create_app
from src.adapters.inbound.cli import app as cli_app
from src.adapters.inbound.mcp_server import create_mcp_server
from src.adapters.outbound.factory import create_incident_service
from src.adapters.outbound.langgraph_triage_agent import (
    LangGraphTriageAgent,
    RuleBasedTriageClassifier,
)
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.services import IncidentService
from src.domain.models import SimilarIncidentMatch


class InMemorySemanticSearch:
    """In-memory semantic-port fake that records the requested search contract."""

    def __init__(
        self,
        matches: list[SimilarIncidentMatch] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.matches = matches or []
        self.error = error
        self.calls: list[dict[str, object]] = []

    def search_similar(self, **kwargs) -> list[SimilarIncidentMatch]:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.matches

    def index_incident(self, **_kwargs) -> None:
        return None


class FakeStructuredLLM:
    """Deterministic fake implementing the structured-output call surface."""

    def __init__(
        self,
        *,
        severity: str = "P0",
        team: str = "Backend-Core",
        error: Exception | None = None,
    ) -> None:
        self.severity = severity
        self.team = team
        self.error = error
        self.messages: object | None = None

    def with_structured_output(self, _schema):
        return self

    def invoke(self, messages):
        self.messages = messages
        if self.error is not None:
            raise self.error
        return SimpleNamespace(
            severity=self.severity,
            component="payments-gateway",
            rationale="El reporte indica una interrupción global de pagos.",
            recommended_team=self.team,
            duplicate_group_key="payments-gateway:payment-outage",
        )


def _match(incident_id: str, snippet: str = "Historic payment outage"):
    return SimilarIncidentMatch(
        incident_id=incident_id,
        title="Payment outage",
        component="payments-gateway",
        status="RESOLVED",
        similarity_score=0.91,
        snippet=snippet,
    )


def _agent(
    *,
    search: InMemorySemanticSearch | None = None,
    llm: FakeStructuredLLM | None = None,
    api_key: str | None = "offline-test-key",
) -> LangGraphTriageAgent:
    return LangGraphTriageAgent(
        semantic_search=search,
        llm=llm,
        api_key=api_key,
    )


def test_paraphrased_global_payment_outage_uses_structured_agent_result() -> None:
    """Given a paraphrase, When triaged, Then the fake agent returns the P0 result."""
    llm = FakeStructuredLLM()
    result = _agent(llm=llm).classify(
        "INC-AGENT-P0",
        "Checkout no longer accepts card payments from any merchant.",
    )

    assert result.severity == "P0"
    assert result.component == "payments-gateway"
    assert result.recommended_team == "Backend-Core"
    assert result.strategy == "langgraph_agent"
    assert result.similar_incident_ids == ()
    assert llm.messages is not None


def test_semantic_context_includes_all_statuses_limits_matches_and_redacts_prompt() -> None:
    """Given similar history and secrets, Then use three IDs and sanitize LLM input."""
    search = InMemorySemanticSearch(
        matches=[
            _match("INC-HIST-1", "Prior report for person@example.com"),
            _match("INC-HIST-2"),
            _match("INC-HIST-3"),
            _match("INC-HIST-4"),
        ]
    )
    llm = FakeStructuredLLM()
    report = (
        "API_KEY=api-secret-value password=hunter2 "
        "Contact person@example.com: checkout payments are down."
    )

    result = _agent(search=search, llm=llm).classify("INC-CURRENT", report)

    assert result.similar_incident_ids == (
        "INC-HIST-1",
        "INC-HIST-2",
        "INC-HIST-3",
    )
    assert search.calls[0]["only_open"] is False
    assert search.calls[0]["limit"] == 3
    assert search.calls[0]["min_similarity"] == 0.45
    assert "api-secret-value" not in str(search.calls[0]["query_text"])
    assert "person@example.com" not in str(search.calls[0]["query_text"])
    prompt = str(llm.messages)
    assert "[REDACTED]" in prompt
    assert "api-secret-value" not in prompt
    assert "hunter2" not in prompt
    assert "person@example.com" not in prompt
    assert "INC-HIST-1" not in prompt


@pytest.mark.parametrize(
    "search",
    [
        InMemorySemanticSearch(),
        InMemorySemanticSearch(error=RuntimeError("semantic store unavailable")),
    ],
    ids=["empty-search", "search-error"],
)
def test_empty_or_failed_semantic_search_does_not_abort_classification(search) -> None:
    """Given no search matches or a search error, Then report-only triage succeeds."""
    result = _agent(search=search, llm=FakeStructuredLLM()).classify(
        "INC-NO-HISTORY",
        "Checkout is slow when one customer submits a payment.",
    )

    assert result.strategy == "langgraph_agent"
    assert result.similar_incident_ids == ()
    assert result.severity == "P0"


@pytest.mark.parametrize(
    ("api_key", "llm"),
    [
        (None, None),
        ("offline-test-key", FakeStructuredLLM(error=TimeoutError("timeout"))),
        ("offline-test-key", FakeStructuredLLM(severity="P9")),
        ("offline-test-key", FakeStructuredLLM(team="Unknown-Team")),
    ],
    ids=["missing-key", "provider-timeout", "invalid-severity", "invalid-team"],
)
def test_missing_credentials_provider_failure_or_invalid_literals_fall_back(
    api_key, llm
) -> None:
    """Given an unavailable or invalid model result, Then deterministic fallback wins."""
    result = _agent(llm=llm, api_key=api_key).classify(
        "INC-FALLBACK",
        "A cosmetic button color request.",
    )

    assert result.strategy == "heuristic_fallback"
    assert result.severity == "P3"
    assert result.recommended_team == "Backend-Core"


def test_factory_without_gemini_key_selects_fallback_mode(monkeypatch) -> None:
    """Given no key, When the factory composes the service, Then it labels fallback."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    service = create_incident_service("sqlite:///:memory:")
    try:
        assert service.triage_incident("INC-FACTORY", "A cosmetic button issue").strategy == (
            "heuristic_fallback"
        )
    finally:
        service._repository.close()


def test_blank_inputs_fail_before_classifier_search_or_storage(monkeypatch) -> None:
    """Given whitespace input, Then each inbound adapter rejects it before use."""
    repository = SQLiteIncidentRepository()
    search = InMemorySemanticSearch()
    classifier = RuleBasedTriageClassifier("heuristic_fallback")
    service = IncidentService(
        repository,
        semantic_store=search,
        triage_classifier=classifier,
    )

    async def invoke_mcp():
        server = create_mcp_server(service)
        return await server.call_tool(
            "triage_incident",
            {"incident_id": "INC-BLANK", "raw_text": "   "},
        )

    with TestClient(create_app(service)) as client:
        response = client.post(
            "/api/v1/incidents/triage",
            json={"incident_id": "INC-BLANK", "raw_text": "   "},
        )
    assert response.status_code == 422

    import src.adapters.inbound.cli as cli_module

    monkeypatch.setattr(cli_module, "create_incident_service", lambda: service)
    cli_result = CliRunner().invoke(
        cli_app,
        ["triage", "--incident-id", "INC-BLANK", "--raw-text", "   "],
    )
    assert cli_result.exit_code == 1

    try:
        asyncio.run(invoke_mcp())
    except Exception:
        pass
    else:
        pytest.fail("MCP must report whitespace-only report as a controlled tool error.")
    assert search.calls == []
    assert repository.incident_id_exists("INC-BLANK") is False
    repository.close()


def test_rest_cli_and_mcp_keep_prior_fields_and_use_channel_strategy_names(
    monkeypatch,
) -> None:
    """Given valid reports, Then all adapters serialize their agreed additive fields."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    repository = SQLiteIncidentRepository()
    service = IncidentService(
        repository,
        triage_classifier=RuleBasedTriageClassifier("heuristic_fallback"),
    )
    with TestClient(create_app(service)) as client:
        rest_triage = client.post(
            "/api/v1/incidents/triage",
            json={"incident_id": "INC-REST", "raw_text": "A dashboard is slow."},
        ).json()
        rest_create = client.post(
            "/api/v1/incidents",
            json={
                "incident_id": "INC-REST-CREATE",
                "title": "Dashboard slowdown",
                "raw_text": "A dashboard is slow.",
            },
        ).json()

    import src.adapters.inbound.cli as cli_module

    monkeypatch.setattr(cli_module, "create_incident_service", lambda: service)
    runner = CliRunner()
    cli_triage = runner.invoke(
        cli_app,
        [
            "triage",
            "--incident-id",
            "INC-CLI",
            "--raw-text",
            "A dashboard is slow.",
        ],
    )
    cli_create = runner.invoke(
        cli_app,
        [
            "create",
            "--incident-id",
            "INC-CLI-CREATE",
            "--title",
            "Dashboard slowdown",
            "--raw-text",
            "A dashboard is slow.",
        ],
    )

    async def invoke_mcp_tools():
        server = create_mcp_server(service)
        triage = await server.call_tool(
            "triage_incident",
            {"incident_id": "INC-MCP", "raw_text": "A dashboard is slow."},
        )
        created = await server.call_tool(
            "create_incident",
            {
                "incident_id": "INC-MCP-CREATE",
                "title": "Dashboard slowdown",
                "raw_text": "A dashboard is slow.",
            },
        )
        return triage.structured_content, created.structured_content

    mcp_triage, mcp_create = asyncio.run(invoke_mcp_tools())
    cli_triage_json = __import__("json").loads(cli_triage.stdout)
    cli_create_json = __import__("json").loads(cli_create.stdout)

    assert cli_triage.exit_code == 0
    assert cli_create.exit_code == 0
    for triage in (rest_triage, cli_triage_json, mcp_triage):
        assert triage["strategy"] == "heuristic_fallback"
        assert triage["similar_incident_ids"] == []
        assert "consistency_ratio" in triage
    for created in (rest_create, cli_create_json, mcp_create):
        assert created["triage_strategy"] == "heuristic_fallback"
        assert created["similar_incident_ids"] == []
        assert "is_duplicate" in created
        assert "duplicate_of" in created
        assert "strategy" not in created
    repository.close()
