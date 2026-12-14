# HTTP Security Contract

## Authentication

- Protected scope: all existing incident routes under `/api/v1/incidents*`: triage, summary, create, and per-incident SLA.
- Configuration: `INCIDENTOPS_API_KEY`.
- If unset or empty, preserve the existing open-access behavior.
- If configured, require `X-API-Key`; missing or non-matching value returns HTTP 401.
- Compare credentials with `hmac.compare_digest`; do not return or log either key.
- `GET /health` remains public in all modes.
- Explicit HTTP errors, including existing validation and service errors, retain their original status and response semantics; the generic handler applies only to unexpected exceptions.

## Request field bounds

| Field | Maximum | Over maximum |
|---|---:|---|
| `incident_id` | 64 characters | 422 |
| `title` | 200 characters | 422 |
| `raw_text` | 4000 characters | 422 |

Maximum values are accepted if otherwise valid. Invalid requests must not invoke/persist through the service.

## Unexpected errors

Unexpected exceptions return status 500 and exactly:

```json
{"detail":"Error interno inesperado al procesar la solicitud."}
```

Do not expose stack traces, exception text, credentials, DSNs, or implementation details. Existing expected HTTP errors retain their existing status semantics.

## Runtime and CI contract

- API container runs as non-root `appuser`.
- Compose API service forwards `INCIDENTOPS_API_KEY` and `MLFLOW_TRACING_ENABLED`.
- CI runs `uv run ruff check --select S src/`; no blanket S608 suppression.
