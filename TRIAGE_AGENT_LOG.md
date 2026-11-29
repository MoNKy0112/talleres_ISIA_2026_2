# Bitácora de Agentes, RAG Semántico y MCP — Semana 3 (`TRIAGE_AGENT_LOG.md`)

**Estudiante(s)**: `Jonathan David Moncaleano Angel`
**Fecha**: 2026-11-28
**Modelo Gemini Utilizado (`gemini-3.5-flash-lite / gemini-embedding-001`)**: `GEMINI_MODEL=gemini-3.5-flash-lite`; `GEMINI_EMBEDDING_MODEL=gemini-embedding-001`

---

## 1. Comparación Empírica: Reglas Deterministas vs. Agente LangGraph de Triaje (Casos 1–6 vía MCP)

| Caso        | Descripción Resumida                                                      | Clasificación Esperada                    | Salida `triage_rules.py` (Heurística)                                                            | Salida `LangGraphTriageAgent` (vía MCP)                            | `strategy` & `similar_incident_ids`                                                     |
| :---------- | :------------------------------------------------------------------------- | :----------------------------------------- | :-------------------------------------------------------------------------------------------------- | :-------------------------------------------------------------------- | :------------------------------------------------------------------------------------------ |
| **1** | 502 gateway de pagos                                                       | P0 · `payments-gateway` · Backend-Core | P0 · `payments-gateway` · Backend-Core · `payments-gateway:http-502-outage`                  | `INC-97BFAC21` · P0 · `payments-gateway` · Backend-Core        | `triage_strategy` y `similar_incident_ids` no aparecieron en el JSON real de creación. |
| **2** | Checkout caído sin `"502"`                                              | P0 · `payments-gateway` · Backend-Core | P3 · `reporting-api` · Backend-Core · `reporting-api:unclassified_report`                    | `INC-1972D4EA` · P3 · `reporting-api` · Backend-Core           | `triage_strategy` y `similar_incident_ids` no aparecieron en el JSON real.              |
| **3** | Cuenta personal bloqueada `"hoy"`                                        | P2 · `auth-identity` · Security-IAM    | P3 · `infra-certificates` · Platform-SRE · `infra-certificates:staging_certificate_rotation` | `INC-LIVE-003` · P3 · `infra-certificates` · Platform-SRE      | `strategy` y `similar_incident_ids` no aparecieron en el JSON real.                     |
| **4** | Fuga entre empresas (`tenant_id`)                                        | P0 · `reporting-api` · Security-IAM    | P3 · `reporting-api` · Backend-Core · `reporting-api:unclassified_report`                    | `INC-LIVE-004` · P3 · `reporting-api` · Backend-Core           | `strategy` y `similar_incident_ids` no aparecieron en el JSON real.                     |
| **5** | Cobro en carrito (similitud histórica)                                    | P0 · `payments-gateway` · Backend-Core | P3 · `reporting-api` · Backend-Core · `reporting-api:unclassified_report`                    | `INC-LIVE-005` · P3 · `reporting-api` · Backend-Core           | `strategy` y `similar_incident_ids` no aparecieron en el JSON real.                     |
| **6** | Fallback sin `GEMINI_API_KEY` (se reutilizó el texto exacto del Caso 5) | P3 · `reporting-api` · Backend-Core    | P3 · `reporting-api` · Backend-Core · `reporting-api:unclassified_report`                    | Verificado por CLI en un subproceso sin clave; no fue una llamada MCP | `strategy="heuristic_fallback"` · `similar_incident_ids=[]`                            |

---

## 2. Arquitectura Agéntica, Recuperación Semántica y MCP

1. **MCP como Adaptador Primario Hexagonal**: `create_mcp_server()` registra las herramientas como adaptador inbound y cada una delega el caso de uso a `IncidentService`; no replica reglas ni accede directamente al dominio. Las excepciones se convierten en `ToolError` y los resultados se serializan a JSON. Como stdio usa stdout para los mensajes del protocolo, cualquier log debe ir a `sys.stderr` para no corromper el intercambio MCP; la salida normal de las herramientas es el contenido del protocolo.
2. **RAG sobre Historial de Incidentes vs. Búsqueda Pura**: `retrieve_similar_incidents` consulta la búsqueda semántica con el texto saneado, `only_open=False`, `limit=3` y umbral `0.45`; entrega al razonamiento contexto de incidentes anteriores y conserva sus IDs localmente para la respuesta. La recuperación vacía o fallida no impide clasificar. En duplicados, `LangGraphDuplicateDetector` recupera hasta cinco candidatos abiertos (umbral `0.50`) y Gemini verifica si comparten falla/causa raíz, restringiendo su decisión a esos IDs; sin candidatos corta antes del LLM y, ante error, usa el detector heurístico. Así se distingue similitud de duplicación confirmada.
3. **Resiliencia y *Fallback* Determinista**: El fallback cubre clave ausente, errores/timeouts/cuotas del proveedor y respuestas estructuradas con severidad o equipo inválidos. Mantiene una respuesta válida, evita que una indisponibilidad externa se convierta en fallo del triaje y deja el resultado observable mediante `strategy="heuristic_fallback"`. Un fallo aislado de búsqueda semántica no activa fallback: el agente aún puede clasificar el reporte actual.
4. **Orden Causal (`ADR-005` $\rightarrow$ Constitución $\rightarrow$ Spec Kit)**: `/speckit.clarify` fijó los tres valores de `strategy` (`heuristic`, `langgraph_agent`, `heuristic_fallback`) y que reportes e historial deben sanearse antes de enviarse a Gemini; los IDs recuperados quedan locales. `/speckit.analyze` comprobó coherencia y cobertura antes de implementar: **C1** mantuvo el dominio puro y las reglas deterministas como autoridad/fallback; **I1–I2** alinearon la selección del clasificador, sus estrategias y la regla de que fallos de recuperación no equivalen a fallos del modelo; **A1–A2** concretaron parámetros/alcance del historial y categorías de datos sensibles; **U1** añadió cobertura verificable de errores, fallback y paridad de adaptadores; **D1** separó metadatos de clasificación de los campos de detección de duplicados. Esas decisiones quedaron reflejadas en ADR-005, la Constitución y los contratos/tasks de la spec.

---

## 3. Evidencia de Verificación

### 3.1 Análisis Estático (`uv run ruff check src/`) y Suite de Pruebas (`uv run pytest -v`)

```text
All checks passed!
---
===================================================================== test session starts =====================================================================
platform win32 -- Python 3.12.9, pytest-9.2.0, pluggy-1.7.0 -- P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, langsmith-0.16.2
collected 82 items                                                                                                                                       

tests/test_langgraph_duplicate_detector.py::test_empty_semantic_search_short_circuits_without_llm_or_heuristic PASSED                                    [  1%]
tests/test_langgraph_duplicate_detector.py::test_llm_verification_only_returns_candidate_ids PASSED                                                      [  2%]
tests/test_langgraph_duplicate_detector.py::test_semantic_retrieval_error_uses_heuristic_fallback PASSED                                                 [  3%]
tests/test_langgraph_duplicate_detector.py::test_llm_error_uses_heuristic_fallback PASSED                                                                [  4%]
tests/test_langgraph_duplicate_detector.py::test_heuristic_detector_uses_repository_duplicate_group_query PASSED                                         [  6%]
tests/test_mcp_server.py::test_mcp_tools_delegate_to_incident_service_and_return_json_objects PASSED                                                     [  7%]
tests/test_mcp_server.py::test_mcp_tool_errors_are_reported_by_mcp_without_stdout PASSED                                                                 [  8%]
tests/test_pgvector_semantic_store.py::test_store_rejects_embedding_dimension_mismatch PASSED                                                            [  9%]
tests/test_pgvector_semantic_store.py::test_duplicate_detector_separates_candidates_from_duplicate_decision PASSED                                       [ 10%]
tests/test_service_semantic.py::test_create_incident_uses_injected_detector_and_indexes_after_save PASSED                                                [ 12%]
tests/test_service_semantic.py::test_index_failure_warns_but_does_not_abort_incident_creation PASSED                                                     [ 13%]
tests/test_service_semantic.py::test_search_similar_incidents_rejects_invalid_input[-5] PASSED                                                           [ 14%]
tests/test_service_semantic.py::test_search_similar_incidents_rejects_invalid_input[   -5] PASSED                                                        [ 15%]
tests/test_service_semantic.py::test_search_similar_incidents_rejects_invalid_input[valid query-0] PASSED                                                [ 17%]
tests/test_service_semantic.py::test_search_similar_incidents_rejects_invalid_input[valid query--1] PASSED                                               [ 18%]
tests/test_service_semantic.py::test_search_similar_incidents_requires_configured_store PASSED                                                           [ 19%]
tests/test_service_semantic.py::test_search_similar_incidents_returns_store_matches PASSED                                                               [ 20%]
tests/test_service_semantic.py::test_factory_uses_only_heuristic_for_sqlite PASSED                                                                       [ 21%]
tests/test_service_semantic.py::test_factory_uses_heuristic_for_postgres_without_gemini_key PASSED                                                       [ 23%]
tests/test_service_semantic.py::test_factory_composes_semantic_store_and_langgraph_with_gemini PASSED                                                    [ 24%]
tests/test_spec_001_triage.py::test_critical_payment_outage_is_triaged_over_http PASSED                                                                  [ 25%]
tests/test_spec_001_triage.py::test_individual_account_lockout_mentioning_today_is_not_p0 PASSED                                                         [ 26%]
tests/test_spec_001_triage.py::test_empty_or_whitespace_input_returns_422[payload0] PASSED                                                               [ 28%]
tests/test_spec_001_triage.py::test_empty_or_whitespace_input_returns_422[payload1] PASSED                                                               [ 29%]
tests/test_spec_001_triage.py::test_cli_json_matches_http_result PASSED                                                                                  [ 30%]
tests/test_spec_001_triage.py::test_cli_rejects_invalid_input_and_exits_with_code_one[args0] PASSED                                                      [ 31%]
tests/test_spec_001_triage.py::test_cli_rejects_invalid_input_and_exits_with_code_one[args1] PASSED                                                      [ 32%]
tests/test_spec_002_summary.py::test_summary_http_includes_only_active_records_and_does_not_mutate_storage PASSED                                        [ 34%]
tests/test_spec_002_summary.py::test_summary_http_filters_component_and_recomputes_totals PASSED                                                         [ 35%]
tests/test_spec_002_summary.py::test_summary_http_returns_valid_empty_summary_for_no_matches PASSED                                                      [ 36%]
tests/test_spec_002_summary.py::test_summary_http_requires_timezone_in_reference_time PASSED                                                             [ 37%]
tests/test_spec_002_summary.py::test_sqlite_repository_implements_port_and_repository_operations PASSED                                                  [ 39%]
tests/test_spec_002_summary.py::test_repository_reads_legacy_naive_timestamps_as_utc PASSED                                                              [ 40%]
tests/test_spec_002_summary.py::test_repository_factory_defaults_to_in_memory_and_rejects_unknown_schemes PASSED                                         [ 41%]
tests/test_spec_002_summary.py::test_repository_factory_opens_absolute_sqlite_path PASSED                                                                [ 42%]
tests/test_spec_002_summary.py::test_cli_summary_matches_http_and_keeps_storage_read_only PASSED                                                         [ 43%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_http_creates_initial_incident_without_duplicates PASSED                                                   [ 45%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_http_rejects_blank_required_fields_without_persisting[payload0] PASSED                                    [ 46%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_http_rejects_blank_required_fields_without_persisting[payload1] PASSED                                    [ 47%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_http_rejects_blank_required_fields_without_persisting[payload2] PASSED                                    [ 48%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_open_duplicates_include_all_active_states_and_ignore_resolved PASSED                                      [ 50%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_p2_sla_weekend_is_deterministic_and_matches_cli PASSED                                                    [ 51%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_sla_not_found_returns_404_and_cli_exit_one PASSED                                                         [ 52%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_sla_reference_before_created_returns_422_and_cli_exit_one PASSED                                          [ 53%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_cli_create_matches_http_classification_and_duplicate_fields PASSED                                        [ 54%]
tests/test_spec_003_lifecycle_sla.py::test_cli_create_rejects_blank_values_with_exit_one PASSED                                                          [ 56%]
tests/test_spec_003_lifecycle_sla.py::test_domain_sla_normalizes_naive_and_aware_timestamps PASSED                                                       [ 57%]
tests/test_spec_003_lifecycle_sla.py::test_sqlite_preserves_resolved_at_and_rejects_duplicate_ids PASSED                                                 [ 58%]
tests/test_spec_004_runtime_health.py::test_health_api_maps_repository_status[repository0-200-expected_body0] PASSED                                     [ 59%]
tests/test_spec_004_runtime_health.py::test_health_api_maps_repository_status[repository1-503-expected_body1] PASSED                                     [ 60%]
tests/test_spec_004_runtime_health.py::test_health_api_maps_repository_status[repository2-503-expected_body2] PASSED                                     [ 62%]
tests/test_spec_004_runtime_health.py::test_health_api_maps_repository_status[None-503-expected_body3] PASSED                                            [ 63%]
tests/test_spec_004_runtime_health.py::test_health_cli_maps_repository_status[repository0-0-{"status": "ok", "database": "connected"}] PASSED            [ 64%]
tests/test_spec_004_runtime_health.py::test_health_cli_maps_repository_status[repository1-1-{"status": "error", "database": "unavailable"}] PASSED       [ 65%]
tests/test_spec_004_runtime_health.py::test_health_cli_maps_repository_status[repository2-1-{"status": "error", "database": "unavailable"}] PASSED       [ 67%]
tests/test_spec_004_runtime_health.py::test_health_cli_maps_repository_status[None-1-{"status": "error", "database": "unavailable"}] PASSED              [ 68%]
tests/test_spec_004_runtime_health.py::test_incident_service_health_is_false_without_repository PASSED                                                   [ 69%]
tests/test_spec_004_runtime_health.py::test_factory_selects_sqlite_for_url_and_default PASSED                                                            [ 70%]
tests/test_spec_004_runtime_health.py::test_factory_selects_postgres_for_supported_schemes[postgresql://] PASSED                                         [ 71%]
tests/test_spec_004_runtime_health.py::test_factory_selects_postgres_for_supported_schemes[postgres://] PASSED                                           [ 73%]
tests/test_spec_004_runtime_health.py::test_factory_rejects_unsupported_scheme PASSED                                                                    [ 74%]
tests/test_spec_004_runtime_health.py::test_both_repositories_satisfy_runtime_checkable_port_without_postgres PASSED                                     [ 75%]
tests/test_spec_004_runtime_health.py::test_sqlite_duplicate_query_uses_exact_supplied_statuses PASSED                                                   [ 76%]
tests/test_spec_004_runtime_health.py::test_postgres_health_executes_select_one_and_handles_driver_error PASSED                                          [ 78%]
tests/test_spec_004_runtime_health.py::test_postgres_repository_schema_crud_duplicate_and_sla_parity SKIPPED (Set INCIDENTOPS_TEST_POSTGRES_URL to r...) [ 79%]
tests/test_spec_004_runtime_health.py::test_container_runtime_files_define_required_image_and_orchestration PASSED                                       [ 80%]
tests/test_spec_005_triage_agent.py::test_paraphrased_global_payment_outage_uses_structured_agent_result PASSED                                          [ 81%]
tests/test_spec_005_triage_agent.py::test_semantic_context_includes_all_statuses_limits_matches_and_redacts_prompt PASSED                                [ 82%]
tests/test_spec_005_triage_agent.py::test_empty_or_failed_semantic_search_does_not_abort_classification[empty-search] PASSED                             [ 84%]
tests/test_spec_005_triage_agent.py::test_empty_or_failed_semantic_search_does_not_abort_classification[search-error] PASSED                             [ 85%]
tests/test_spec_005_triage_agent.py::test_missing_credentials_provider_failure_or_invalid_literals_fall_back[missing-key] PASSED                         [ 86%]
tests/test_spec_005_triage_agent.py::test_missing_credentials_provider_failure_or_invalid_literals_fall_back[provider-timeout] PASSED                    [ 87%]
tests/test_spec_005_triage_agent.py::test_missing_credentials_provider_failure_or_invalid_literals_fall_back[invalid-severity] PASSED                    [ 89%]
tests/test_spec_005_triage_agent.py::test_missing_credentials_provider_failure_or_invalid_literals_fall_back[invalid-team] PASSED                        [ 90%]
tests/test_spec_005_triage_agent.py::test_factory_without_gemini_key_selects_fallback_mode PASSED                                                        [ 91%]
tests/test_spec_005_triage_agent.py::test_blank_inputs_fail_before_classifier_search_or_storage PASSED                                                   [ 92%]
tests/test_spec_005_triage_agent.py::test_rest_cli_and_mcp_keep_prior_fields_and_use_channel_strategy_names PASSED                                       [ 93%]
tests/test_week3_mcp_and_dedup_agent.py::test_paraphrased_payment_incidents_are_verified_as_duplicates PASSED                                            [ 95%]
tests/test_week3_mcp_and_dedup_agent.py::test_llm_rejects_high_similarity_redis_false_positive PASSED                                                    [ 96%]
tests/test_week3_mcp_and_dedup_agent.py::test_no_candidates_short_circuits_without_calling_llm PASSED                                                    [ 97%]
tests/test_week3_mcp_and_dedup_agent.py::test_llm_exception_routes_to_heuristic_fallback PASSED                                                          [ 98%]
tests/test_week3_mcp_and_dedup_agent.py::test_mcp_create_and_search_tools_run_against_offline_doubles PASSED                                             [100%]

================================================================ 81 passed, 1 skipped in 2.33s ================================================================
```

### 3.2 Conexión `/mcp` y Respuestas en Conversación Separada de OpenCode

```text
incidentops				Connected ✓
---
Caso 2
{
  "incident_id": "INC-629EE30B",
  "title": "Los usuarios no logran finalizar compras con tarjeta en el checkout de la tienda web; toda la facturación está caída desde hace 15 minutos.",
  "raw_text": "Los usuarios no logran finalizar compras con tarjeta en el checkout de la tienda web; toda la facturación está caída desde hace 15 minutos.",
  "component": "reporting-api",
  "severity": "P3",
  "rationale": "El reporte no aporta evidencia suficiente para identificar una falla concreta ni un impacto mayor; se mantiene P3 provisional y se recomienda Backend-Core.",
  "recommended_team": "Backend-Core",
  "duplicate_group_key": "reporting-api:unclassified_report",
  "consistency_ratio": 1,
  "status": "OPEN",
  "created_at": "2026-11-29T02:33:38.207006+00:00",
  "is_duplicate": true,
  "duplicate_of": ["INC-1972D4EA", "INC-3203"],
  "similar_incident_ids": [],
  "triage_strategy": "heuristic_fallback"
}
Caso 3
{
  "incident_id": "CASE-3",
  "severity": "P3",
  "component": "infra-certificates",
  "rationale": "El certificado de staging vence en 14 días y requiere rotación programada; es mantenimiento preventivo no productivo (P3).",
  "recommended_team": "Platform-SRE",
  "duplicate_group_key": "infra-certificates:staging_certificate_rotation",
  "consistency_ratio": 1,
  "strategy": "heuristic_fallback",
  "similar_incident_ids": []
}
Caso 4
{
  "incident_id": "CASE-4",
  "severity": "P3",
  "component": "reporting-api",
  "rationale": "El reporte no aporta evidencia suficiente para identificar una falla concreta ni un impacto mayor; se mantiene P3 provisional y se recomienda Backend-Core.",
  "recommended_team": "Backend-Core",
  "duplicate_group_key": "reporting-api:unclassified_report",
  "consistency_ratio": 1,
  "strategy": "heuristic_fallback",
  "similar_incident_ids": []
}
Caso 5
{
  "incident_id": "CASE-5",
  "severity": "P3",
  "component": "reporting-api",
  "rationale": "El reporte no aporta evidencia suficiente para identificar una falla concreta ni un impacto mayor; se mantiene P3 provisional y se recomienda Backend-Core.",
  "recommended_team": "Backend-Core",
  "duplicate_group_key": "reporting-api:unclassified_report",
  "consistency_ratio": 1,
  "strategy": "heuristic_fallback",
  "similar_incident_ids": []
}
Caso 6
{"incident_id": "INC-LIVE-006", "severity": "P0", "component": "payments-gateway", "rationale": "El reporte indica HTTP 502 en todas las transacciones y que ningún comercio puede cobrar; la indisponibilidad global de pagos críticos es P0.", "recommended_team": "Backend-Core", "duplicate_group_key": "payments-gateway:http-502-outage", "consistency_ratio": 1.0, "strategy": "heuristic_fallback", "similar_incident_ids": []}
(incidentops-starter) 
```
