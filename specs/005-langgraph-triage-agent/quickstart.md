# Quickstart: Validate LangGraph Triage Agent

## Prerequisites

- Python >=3.10 and `uv`.
- Run commands from the repository root.
- No live Gemini credentials, network, PostgreSQL, or Docker are required for acceptance validation.

## Offline validation

1. Install locked project and development dependencies:

   ```powershell
   uv sync
   ```

2. Run the feature acceptance tests:

   ```powershell
   uv run pytest tests/test_spec_005_triage_agent.py -q
   ```

   Expected: five BDD scenarios pass using a deterministic semantic-search fake and fake structured LLM; MCP direct-tool parity is included.

3. Run the full offline suite:

   ```powershell
   uv run pytest -v
   ```

4. Verify import boundaries and lint:

   ```powershell
   uv run ruff check src/
   ```

## Acceptance outcomes

- Paraphrased total payment outage receives the agreed P0 classification with agent strategy.
- Similar history is retrieved with `only_open=False`, `limit=3`, and `min_similarity=0.45`; empty/failing retrieval does not abort.
- Missing credentials, provider timeout/error, and invalid severity/team route to a valid deterministic fallback.
- Blank values are rejected before classifier/search/storage across REST, CLI, and MCP.
- Existing response fields remain; direct triage and creation expose the new metadata, including `triage_strategy` on creation.
- See [data-model.md](data-model.md), [triage-classifier.md](contracts/triage-classifier.md), and [inbound-responses.md](contracts/inbound-responses.md) for exact contracts.
