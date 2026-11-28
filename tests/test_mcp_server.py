"""Unit tests for the primary MCP adapter using in-memory SQLite."""

import asyncio

from src.adapters.inbound.mcp_server import create_mcp_server
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.services import IncidentService
from src.domain.models import SimilarIncidentMatch
from mcp.server.mcpserver.exceptions import ToolError


class FakeSemanticStore:
    def index_incident(self, **kwargs) -> None:
        return None

    def search_similar(self, **kwargs) -> list[SimilarIncidentMatch]:
        return [
            SimilarIncidentMatch(
                incident_id="INC-SEMANTIC-MATCH",
                title="Gateway payment errors",
                component="payments-gateway",
                status="OPEN",
                similarity_score=0.91,
                snippet="Card payments are failing.",
            )
        ]


def test_mcp_tools_delegate_to_incident_service_and_return_json_objects(
    capsys,
) -> None:
    repository = SQLiteIncidentRepository()
    server = create_mcp_server(
        IncidentService(repository, semantic_store=FakeSemanticStore())
    )

    async def invoke_tools():
        tools = await server.list_tools()
        assert {tool.name for tool in tools} == {
            "triage_incident",
            "create_incident",
            "get_active_incidents_summary",
            "search_similar_incidents",
            "evaluate_incident_sla",
            "check_health",
        }
        for tool in tools:
            description = tool.description or ""
            assert len(description.splitlines()) > 3
            assert "Args:" in description
            assert "Returns:" in description
            assert "Errors / Raises:" in description

        triage = await server.call_tool(
            "triage_incident",
            {
                "incident_id": "INC-MCP-TRIAGE",
                "raw_text": "El gateway de pagos devuelve 502 al completar una transacción",
            },
        )
        assert triage.is_error is False
        assert triage.structured_content["incident_id"] == "INC-MCP-TRIAGE"
        assert repository.incident_id_exists("INC-MCP-TRIAGE") is False

        created = await server.call_tool(
            "create_incident",
            {
                "title": "Fallo de pagos",
                "raw_text": "El gateway de pagos devuelve 502 al completar una transacción",
                "incident_id": "INC-MCP-CREATED",
                "created_at": "2026-11-28T10:00:00Z",
            },
        )
        assert created.is_error is False
        assert created.structured_content["incident_id"] == "INC-MCP-CREATED"
        assert created.structured_content["title"] == "Fallo de pagos"
        assert repository.incident_id_exists("INC-MCP-CREATED") is True

        summary = await server.call_tool(
            "get_active_incidents_summary",
            {"component": "payments-gateway", "reference_time": "2026-11-28T11:00:00Z"},
        )
        assert summary.is_error is False
        assert summary.structured_content["total_active"] == 1
        assert summary.structured_content["incidents"][0]["incident_id"] == (
            "INC-MCP-CREATED"
        )

        matches = await server.call_tool(
            "search_similar_incidents",
            {"query": "payment gateway is returning errors", "limit": 2},
        )
        assert matches.is_error is False
        assert (
            matches.structured_content["result"][0]["incident_id"]
            == "INC-SEMANTIC-MATCH"
        )
        assert matches.structured_content["result"][0]["similarity_score"] == 0.91

        sla = await server.call_tool(
            "evaluate_incident_sla",
            {
                "incident_id": "INC-MCP-CREATED",
                "reference_time": "2026-11-28T11:00:00Z",
            },
        )
        assert sla.is_error is False
        assert sla.structured_content["incident_id"] == "INC-MCP-CREATED"

        health = await server.call_tool("check_health", {})
        assert health.is_error is False
        assert health.structured_content == {
            "status": "ok",
            "database": "connected",
        }

    asyncio.run(invoke_tools())
    assert capsys.readouterr().out == ""
    repository.close()


def test_mcp_tool_errors_are_reported_by_mcp_without_stdout(capsys) -> None:
    repository = SQLiteIncidentRepository()
    server = create_mcp_server(IncidentService(repository))

    async def invoke_invalid_triage():
        return await server.call_tool(
            "triage_incident",
            {"incident_id": " ", "raw_text": "texto"},
        )

    try:
        asyncio.run(invoke_invalid_triage())
    except ToolError as exc:
        assert "incident_id" in str(exc)
    else:
        raise AssertionError("Invalid triage input must be reported as a tool error.")
    assert capsys.readouterr().out == ""
    repository.close()
