# Bitácora de Evaluación de Agentes (*Graders & Evals*) — Semana 4 (`EVALS_LOG.md`)

**Estudiante(s)**: `Jonathan David Moncaleano Angel`
**Fecha**: 2026-12-09
**Modelos Utilizados (`GEMINI_MODEL` / `GEMINI_JUDGE_MODEL` / `GEMINI_EMBEDDING_MODEL`)**: `gemini-3.5-flash-lite` / `gemini-3.5-flash-lite` /`gemini-embedding-001`
**Servidor MLflow (`MLFLOW_TRACKING_URI`)**: `http://localhost:5000`

## 1. Comparación Cuantitativa: *Baseline* Determinista vs. Agentes LangGraph (MLflow 3)

### 1.1 Deduplicación (`incidentops-dedup-evals` — 8 casos)

| Corrida en MLflow            | `duplicate_decision_exact/mean` | `short_circuit_strategy/mean` | `dedup_rationale_groundedness/mean` | Observaciones Clave por Caso                                                                                                                                                                                                                                                                                                                                                                        |
| :--------------------------- | :-------------------------------: | :-----------------------------: | :-----------------------------------: | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `dedup_heuristic_baseline` |               0.75               |             `nan`             |                   -                   | 6/8 decisiones exactas según el agregado. El reporte no incluye un scorer de groundedness para el baseline; `nan` en estrategia no representa un puntaje numérico.                                                                                                                                                                                                                              |
| `dedup_langgraph_agent`    |               0.875               |              0.75              |                 0.875                 | 7/8 racionales fundamentados: el juez da `yes` en siete casos y `no` en el falso negativo del duplicado de reportes INC-1008/INC-1003. La decisión exacta también falla en ese duplicado. En los dos casos únicos que requieren `semantic_short_circuit`, devuelve `langgraph_semantic_agent`; los otros casos de negativos engañosos y duplicados de pagos se resuelven correctamente. |

### 1.2 Triaje (`incidentops-triage-evals` — 10 casos)

| Corrida en MLflow          | `severity_exact_match/mean` | `team_exact_match/mean` | `domain_contract_and_strategy/mean` | `triage_rationale_quality/mean` | Observaciones Clave por Caso                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| :------------------------- | :---------------------------: | :-----------------------: | :-----------------------------------: | :-------------------------------: | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `triage_rules_baseline`  |              0.7              |            0.8            |                  0.0                  |                 -                 | `TRIAGE-01`, `02`, `04`, `05`, `06` y `07`: severidad/equipo correctos. `03`: equipo Data-DBA frente a Backend-Core; `08` y `09`: severidad P2/P3 frente a P0; `10`: severidad P3 y equipo Backend-Core frente a P1/Platform-SRE. Exactitud: severidad 7/10, equipo 8/10. El scorer de contrato/estrategia marca el baseline como no exitoso del agente; el juez no tiene feedback registrado.                                                                     |
| `triage_langgraph_agent` |              0.6              |            0.9            |                  1.0                  |                0.5                | `TRIAGE-01`, `04`, `05`, `08` y `10`: severidad/equipo correctos. `02`, `03`, `06` y `09`: severidad incorrecta respecto a la etiqueta; `07`: equipo Security-IAM frente a Platform-SRE. Contrato/estrategia correcto en los diez casos. El juez da `yes` en `01`, `04`, `05`, `07` y `10`; da `no` en `02`, `03`, `06`, `08` y `09`, incluyendo casos donde el rationale contradice la severidad esperada o agrega evidencia no presente. |

## 2. Auditoría de Calibración Humano-vs-Juez (`triage_rationale_quality` sobre `triage_langgraph_agent`)

Los veredictos humanos corresponden a la revisión independiente consignada para esta muestra. Los comentarios destacan el fundamento de cada decisión y, cuando existe discrepancia, el aspecto que conviene revisar.

|     Caso     | Severidad / Equipo Obtenidos | Veredicto Humano (`yes`/`no`) | Veredicto Juez LLM (`yes`/`no`) | ¿Acuerdo? | Comentario Crítico / Motivo de Desacuerdo                                                                                                                                                                                                                                                                                                                                          |
| :-----------: | :--------------------------: | :-------------------------------: | :---------------------------------: | :--------: | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `TRIAGE-01` |      P0 / Backend-Core      |                yes                |                 yes                 |    yes    | La salida identifica correctamente la caída generalizada del gateway de pagos y sustenta la severidad P0 y la asignación a Backend-Core con evidencia explícita del reporte.                                                                                                                                                                                                     |
| `TRIAGE-02` |      P3 / Security-IAM      |                no                |                 no                 |    yes    | El rationale reconoce que el bloqueo afecta a una sola persona, sin interrupción sistémica. Sin embargo, la severidad P3 no coincide con la expectativa P2 para un bloqueo individual.                                                                                                                                                                                            |
| `TRIAGE-03` |      P3 / Backend-Core      |                no                |                 no                 |    yes    | La explicación se apoya en la latencia observada y en la ausencia de errores, pero la clasificación P3 subestima el impacto moderado esperado, etiquetado como P2.                                                                                                                                                                                                                |
| `TRIAGE-04` |      P3 / Backend-Core      |                yes                |                 yes                 |    yes    | La justificación corresponde a una solicitud estética sin impacto operativo. La severidad P3 y el equipo Backend-Core son coherentes con el caso y no se añaden causas ajenas al reporte.                                                                                                                                                                                        |
| `TRIAGE-05` |        P1 / Data-DBA        |                yes                |                 yes                 |    yes    | La explicación cita el 94% de uso de conexiones y los timeouts del servicio de facturación. La severidad P1 y el equipo Data-DBA resultan consistentes con esos síntomas.                                                                                                                                                                                                        |
| `TRIAGE-06` |      P1 / Security-IAM      |                no                |                 no                 |    yes    | El rationale reconoce la exposición de datos entre organizaciones por IDOR, pero la salida asigna P1 en lugar de la severidad crítica P0 esperada; existe una discrepancia importante entre evidencia y clasificación.                                                                                                                                                           |
| `TRIAGE-07` |      P3 / Security-IAM      |                no                |                 yes                 |     no     | La explicación fundamenta correctamente P3 por tratarse de un certificado de staging sin impacto productivo. Sin embargo, el equipo Security-IAM no corresponde a la responsabilidad esperada de Platform-SRE; por eso, la justificación no respalda por completo la recomendación de triaje.                                                                                    |
| `TRIAGE-08` |      P0 / Backend-Core      |                yes                |                 no                 |     no     | La severidad y el equipo coinciden con las expectativas, y la referencia a incidentes históricos se considera pertinente para el contexto semántico utilizado por el agente. El juez no consideró esa referencia suficientemente sustentada en el contexto que recibió, por lo que queda una discrepancia sobre qué evidencia debe estar disponible para evaluar el rationale. |
| `TRIAGE-09` |      P1 / Backend-Core      |                no                |                 no                 |    yes    | El texto introduce un error HTTP 502 que no figura en el incidente y, además, asigna P1 frente al P0 esperado. La explicación debe limitarse a los síntomas efectivamente reportados.                                                                                                                                                                                            |
| `TRIAGE-10` |      P1 / Platform-SRE      |                yes                |                 yes                 |    yes    | La justificación utiliza el dato concreto de timeouts en el 35% de las solicitudes y vincula razonablemente el impacto productivo con P1 y Platform-SRE.                                                                                                                                                                                                                           |

### Matriz de Confusión 2x2 y Análisis del Juez

- **TP** (Humano=`yes`, Juez=`yes`): `4` | **TN** (Humano=`no`, Juez=`no`): `4`
- **FP del juez** (Humano=`no`, Juez=`yes`): `1` | **FN del juez** (Humano=`yes`, Juez=`no`): `1`
- **Acuerdo simple (`(TP + TN) / 10`)**: `0.8` *(Kappa de Cohen $\kappa = 0.6$)*
- **Propuesta de mejora concreta a la rúbrica del juez**: Separar explícitamente la evaluación de fundamentación factual de la coincidencia de la clasificación con la etiqueta esperada. Exigir que el juez cite el fragmento de entrada que respalda cada afirmación, marque como no sustentadas las referencias a historial no incluido o a códigos de error ausentes y explique por separado cualquier discrepancia de severidad o equipo. Revisar mensualmente los casos de desacuerdo con una persona evaluadora.

## 3. Análisis Arquitectónico y Metodológico

1. **Elección de Plataforma (`ADR-006`)**: Se eligió MLflow 3 autohospedado (`ghcr.io/mlflow/mlflow:v3.18.0`) por su SDK unificado de evaluación GenAI (`mlflow.genai.evaluate()`, `@scorer` y `make_judge`), licencia Apache 2.0 e integración local sencilla: un contenedor con SQLite en el perfil Compose `eval`, junto a `db-eval`. Frente a LangSmith (autohospedaje Enterprise/Kubernetes), Phoenix (Elastic License 2.0 y paquetes fragmentados) y Langfuse (mayor huella de 6–7 contenedores), se ajusta mejor al uso local sin acoplar `src/domain/` ni `src/application/`, sin tocar `db` y sin requerir una cuenta o licencia de plataforma paga. SQLite/artefactos locales tienen límites de concurrencia y escala; las llamadas a Gemini todavía pueden requerir credenciales del proveedor.
2. **Sesgos del *LLM-as-a-Judge***: El juez LLM aporta una evaluación de coherencia y fundamentación que no se obtiene de la coincidencia exacta, pero su veredicto no equivale a verdad de referencia. Puede favorecer explicaciones plausibles o detalladas aunque contradigan la evidencia, heredar sesgos del modelo y variar con el modelo/configuración. Se utilizó `gemini-3.5-flash-lite` como `GEMINI_JUDGE_MODEL`. Como este modelo también puede coincidir con `GEMINI_MODEL`, debe prestarse atención adicional al sesgo de auto-preferencia: el juez podría favorecer salidas del mismo modelo; la comparación con evaluación humana independiente sigue siendo necesaria. En este reporte el juez dio `yes` en 5/10 casos y `no` en 5/10; esos veredictos no sustituyen la auditoría humana mensual ni deben confundirse con verdad de referencia. Spec Kit establece registrar discrepancias y mantener métricas informativas, sin umbral de aprobación.
3. **Orden Causal (`ADR-006` $\rightarrow$ Constitución $\rightarrow$ Spec Kit `006`)**: ADR-006 fija primero la decisión estructural: MLflow autohospedado, evaluación aislada en `evals/` y servicios dedicados bajo perfil `eval`, separado de `src/` y `db`. La Constitución convierte esas fronteras en reglas obligatorias: núcleo puro y determinista, límites hexagonales, prohibición de importar MLflow desde capas de negocio/entrada, pruebas offline y auditoría humana periódica. Spec Kit 006 traduce esas reglas en dataset, scorers, juez parametrizable y dos corridas comparables. `/speckit.clarify` resolvió que las métricas se reportan sin gate de aprobación y que la revisión humana es mensual. `/speckit.analyze` detectó y se corrigió inicialmente la falta de gates constitucionales completos —se consignaron Ruff sobre `src/ evals/ tests/` y `uv run pytest -v`—, la incompatibilidad del constructor baseline (se usa `RuleBasedTriageClassifier(strategy="heuristic")` y solo el adaptador normaliza a `heuristic_baseline`) y la duplicación semántica entre T003 y T006. El plan/tasks resultantes mantienen esas correcciones y declaran `src/` sin cambios.

## 4. Evidencia de Verificación

### 4.1 Análisis Estático (`uv run ruff check src/ evals/ tests/`) y Suite *Offline* (`uv run pytest -v`)

```text
uv run ruff check src/ evals/ tests/
All checks passed!

uv run pytest -v
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, langsmith-0.16.2
collected 120 items                                                                                                                                 

tests/test_langgraph_duplicate_detector.py::test_empty_semantic_search_short_circuits_without_llm_or_heuristic PASSED                                 [  0%]
tests/test_langgraph_duplicate_detector.py::test_llm_verification_only_returns_candidate_ids PASSED                                                   [  1%]
tests/test_langgraph_duplicate_detector.py::test_semantic_retrieval_error_uses_heuristic_fallback PASSED                                              [  2%]
tests/test_langgraph_duplicate_detector.py::test_llm_error_uses_heuristic_fallback PASSED                                                             [  3%]
tests/test_langgraph_duplicate_detector.py::test_heuristic_detector_uses_repository_duplicate_group_query PASSED                                      [  4%]
tests/test_mcp_server.py::test_mcp_tools_delegate_to_incident_service_and_return_json_objects PASSED                                                  [  5%]
tests/test_mcp_server.py::test_mcp_tool_errors_are_reported_by_mcp_without_stdout PASSED                                                              [  5%]
tests/test_pgvector_semantic_store.py::test_store_rejects_embedding_dimension_mismatch PASSED                                                         [  6%]
tests/test_pgvector_semantic_store.py::test_duplicate_detector_separates_candidates_from_duplicate_decision PASSED                                    [  7%]
tests/test_service_semantic.py::test_create_incident_uses_injected_detector_and_indexes_after_save PASSED                                             [  8%]
tests/test_service_semantic.py::test_index_failure_warns_but_does_not_abort_incident_creation PASSED                                                  [  9%]
tests/test_service_semantic.py::test_search_similar_incidents_rejects_invalid_input[-5] PASSED                                                        [ 10%]
tests/test_service_semantic.py::test_search_similar_incidents_rejects_invalid_input[   -5] PASSED                                                     [ 10%]
tests/test_service_semantic.py::test_search_similar_incidents_rejects_invalid_input[valid query-0] PASSED                                             [ 11%]
tests/test_service_semantic.py::test_search_similar_incidents_rejects_invalid_input[valid query--1] PASSED                                            [ 12%]
tests/test_service_semantic.py::test_search_similar_incidents_requires_configured_store PASSED                                                        [ 13%]
tests/test_service_semantic.py::test_search_similar_incidents_returns_store_matches PASSED                                                            [ 14%]
tests/test_service_semantic.py::test_factory_uses_only_heuristic_for_sqlite PASSED                                                                    [ 15%]
tests/test_service_semantic.py::test_factory_uses_heuristic_for_postgres_without_gemini_key PASSED                                                    [ 15%]
tests/test_service_semantic.py::test_factory_composes_semantic_store_and_langgraph_with_gemini PASSED                                                 [ 16%]
tests/test_spec_001_triage.py::test_critical_payment_outage_is_triaged_over_http PASSED                                                               [ 17%]
tests/test_spec_001_triage.py::test_individual_account_lockout_mentioning_today_is_not_p0 PASSED                                                      [ 18%]
tests/test_spec_001_triage.py::test_empty_or_whitespace_input_returns_422[payload0] PASSED                                                            [ 19%]
tests/test_spec_001_triage.py::test_empty_or_whitespace_input_returns_422[payload1] PASSED                                                            [ 20%]
tests/test_spec_001_triage.py::test_cli_json_matches_http_result PASSED                                                                               [ 20%]
tests/test_spec_001_triage.py::test_cli_rejects_invalid_input_and_exits_with_code_one[args0] PASSED                                                   [ 21%]
tests/test_spec_001_triage.py::test_cli_rejects_invalid_input_and_exits_with_code_one[args1] PASSED                                                   [ 22%]
tests/test_spec_002_summary.py::test_summary_http_includes_only_active_records_and_does_not_mutate_storage PASSED                                     [ 23%]
tests/test_spec_002_summary.py::test_summary_http_filters_component_and_recomputes_totals PASSED                                                      [ 24%]
tests/test_spec_002_summary.py::test_summary_http_returns_valid_empty_summary_for_no_matches PASSED                                                   [ 25%]
tests/test_spec_002_summary.py::test_summary_http_requires_timezone_in_reference_time PASSED                                                          [ 25%]
tests/test_spec_002_summary.py::test_sqlite_repository_implements_port_and_repository_operations PASSED                                               [ 26%]
tests/test_spec_002_summary.py::test_repository_reads_legacy_naive_timestamps_as_utc PASSED                                                           [ 27%]
tests/test_spec_002_summary.py::test_repository_factory_defaults_to_in_memory_and_rejects_unknown_schemes PASSED                                      [ 28%]
tests/test_spec_002_summary.py::test_repository_factory_opens_absolute_sqlite_path PASSED                                                             [ 29%]
tests/test_spec_002_summary.py::test_cli_summary_matches_http_and_keeps_storage_read_only PASSED                                                      [ 30%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_http_creates_initial_incident_without_duplicates PASSED                                                [ 30%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_http_rejects_blank_required_fields_without_persisting[payload0] PASSED                                 [ 31%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_http_rejects_blank_required_fields_without_persisting[payload1] PASSED                                 [ 32%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_http_rejects_blank_required_fields_without_persisting[payload2] PASSED                                 [ 33%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_open_duplicates_include_all_active_states_and_ignore_resolved PASSED                                   [ 34%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_p2_sla_weekend_is_deterministic_and_matches_cli PASSED                                                 [ 35%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_sla_not_found_returns_404_and_cli_exit_one PASSED                                                      [ 35%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_sla_reference_before_created_returns_422_and_cli_exit_one PASSED                                       [ 36%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_cli_create_matches_http_classification_and_duplicate_fields PASSED                                     [ 37%]
tests/test_spec_003_lifecycle_sla.py::test_cli_create_rejects_blank_values_with_exit_one PASSED                                                       [ 38%]
tests/test_spec_003_lifecycle_sla.py::test_domain_sla_normalizes_naive_and_aware_timestamps PASSED                                                    [ 39%]
tests/test_spec_003_lifecycle_sla.py::test_sqlite_preserves_resolved_at_and_rejects_duplicate_ids PASSED                                              [ 40%]
tests/test_spec_004_runtime_health.py::test_health_api_maps_repository_status[repository0-200-expected_body0] PASSED                                  [ 40%]
tests/test_spec_004_runtime_health.py::test_health_api_maps_repository_status[repository1-503-expected_body1] PASSED                                  [ 41%]
tests/test_spec_004_runtime_health.py::test_health_api_maps_repository_status[repository2-503-expected_body2] PASSED                                  [ 42%]
tests/test_spec_004_runtime_health.py::test_health_api_maps_repository_status[None-503-expected_body3] PASSED                                         [ 43%]
tests/test_spec_004_runtime_health.py::test_health_cli_maps_repository_status[repository0-0-{"status": "ok", "database": "connected"}] PASSED         [ 44%]
tests/test_spec_004_runtime_health.py::test_health_cli_maps_repository_status[repository1-1-{"status": "error", "database": "unavailable"}] PASSED    [ 45%]
tests/test_spec_004_runtime_health.py::test_health_cli_maps_repository_status[repository2-1-{"status": "error", "database": "unavailable"}] PASSED    [ 45%]
tests/test_spec_004_runtime_health.py::test_health_cli_maps_repository_status[None-1-{"status": "error", "database": "unavailable"}] PASSED           [ 46%]
tests/test_spec_004_runtime_health.py::test_incident_service_health_is_false_without_repository PASSED                                                [ 47%]
tests/test_spec_004_runtime_health.py::test_factory_selects_sqlite_for_url_and_default PASSED                                                         [ 48%]
tests/test_spec_004_runtime_health.py::test_factory_selects_postgres_for_supported_schemes[postgresql://] PASSED                                      [ 49%]
tests/test_spec_004_runtime_health.py::test_factory_selects_postgres_for_supported_schemes[postgres://] PASSED                                        [ 50%]
tests/test_spec_004_runtime_health.py::test_factory_rejects_unsupported_scheme PASSED                                                                 [ 50%]
tests/test_spec_004_runtime_health.py::test_both_repositories_satisfy_runtime_checkable_port_without_postgres PASSED                                  [ 51%]
tests/test_spec_004_runtime_health.py::test_sqlite_duplicate_query_uses_exact_supplied_statuses PASSED                                                [ 52%]
tests/test_spec_004_runtime_health.py::test_postgres_health_executes_select_one_and_handles_driver_error PASSED                                       [ 53%]
tests/test_spec_004_runtime_health.py::test_postgres_repository_schema_crud_duplicate_and_sla_parity SKIPPED (Set INCIDENTOPS_TEST_POSTGRES_URL t...) [ 54%]
tests/test_spec_004_runtime_health.py::test_container_runtime_files_define_required_image_and_orchestration PASSED                                    [ 55%]
tests/test_spec_005_triage_agent.py::test_paraphrased_global_payment_outage_uses_structured_agent_result PASSED                                       [ 55%]
tests/test_spec_005_triage_agent.py::test_semantic_context_includes_all_statuses_limits_matches_and_redacts_prompt PASSED                             [ 56%]
tests/test_spec_005_triage_agent.py::test_empty_or_failed_semantic_search_does_not_abort_classification[empty-search] PASSED                          [ 57%]
tests/test_spec_005_triage_agent.py::test_empty_or_failed_semantic_search_does_not_abort_classification[search-error] PASSED                          [ 58%]
tests/test_spec_005_triage_agent.py::test_missing_credentials_provider_failure_or_invalid_literals_fall_back[missing-key] PASSED                      [ 59%]
tests/test_spec_005_triage_agent.py::test_missing_credentials_provider_failure_or_invalid_literals_fall_back[provider-timeout] PASSED                 [ 60%]
tests/test_spec_005_triage_agent.py::test_missing_credentials_provider_failure_or_invalid_literals_fall_back[invalid-severity] PASSED                 [ 60%]
tests/test_spec_005_triage_agent.py::test_missing_credentials_provider_failure_or_invalid_literals_fall_back[invalid-team] PASSED                     [ 61%]
tests/test_spec_005_triage_agent.py::test_factory_without_gemini_key_selects_fallback_mode PASSED                                                     [ 62%]
tests/test_spec_005_triage_agent.py::test_blank_inputs_fail_before_classifier_search_or_storage PASSED                                                [ 63%]
tests/test_spec_005_triage_agent.py::test_rest_cli_and_mcp_keep_prior_fields_and_use_channel_strategy_names PASSED                                    [ 64%]
tests/test_week3_mcp_and_dedup_agent.py::test_paraphrased_payment_incidents_are_verified_as_duplicates PASSED                                         [ 65%]
tests/test_week3_mcp_and_dedup_agent.py::test_llm_rejects_high_similarity_redis_false_positive PASSED                                                 [ 65%]
tests/test_week3_mcp_and_dedup_agent.py::test_no_candidates_short_circuits_without_calling_llm PASSED                                                 [ 66%]
tests/test_week3_mcp_and_dedup_agent.py::test_llm_exception_routes_to_heuristic_fallback PASSED                                                       [ 67%]
tests/test_week3_mcp_and_dedup_agent.py::test_mcp_create_and_search_tools_run_against_offline_doubles PASSED                                          [ 68%]
tests/test_week4_dedup_evals.py::test_load_and_seed_canonical_corpus_offline PASSED                                                                   [ 69%]
tests/test_week4_dedup_evals.py::test_load_seed_corpus_uses_the_supplied_sample_path PASSED                                                           [ 70%]
tests/test_week4_dedup_evals.py::test_resolve_eval_database_url_accepts_isolated_eval_database PASSED                                                 [ 70%]
tests/test_week4_dedup_evals.py::test_resolve_eval_database_url_rejects_empty_or_operational_database[] PASSED                                        [ 71%]
tests/test_week4_dedup_evals.py::test_resolve_eval_database_url_rejects_empty_or_operational_database[postgresql://incidentops:secret@localhost:5432/incidentops] PASSED [ 72%]
tests/test_week4_dedup_evals.py::test_resolve_eval_database_url_rejects_database_url_collision PASSED                                                 [ 73%]
tests/test_week4_dedup_evals.py::test_golden_dataset_has_eight_balanced_cases_and_expected_shape PASSED                                               [ 74%]
tests/test_week4_dedup_evals.py::test_duplicate_decision_exact_returns_expected_feedback[outputs0-expectations0-yes] PASSED                           [ 75%]
tests/test_week4_dedup_evals.py::test_duplicate_decision_exact_returns_expected_feedback[outputs1-expectations1-no] PASSED                            [ 75%]
tests/test_week4_dedup_evals.py::test_duplicate_decision_exact_returns_expected_feedback[outputs2-expectations2-no] PASSED                            [ 76%]
tests/test_week4_dedup_evals.py::test_short_circuit_strategy_returns_expected_feedback[outputs0-expectations0-yes] PASSED                             [ 77%]
tests/test_week4_dedup_evals.py::test_short_circuit_strategy_returns_expected_feedback[outputs1-expectations1-yes] PASSED                             [ 78%]
tests/test_week4_dedup_evals.py::test_short_circuit_strategy_returns_expected_feedback[outputs2-expectations2-no] PASSED                              [ 79%]
tests/test_week4_dedup_evals.py::test_short_circuit_strategy_returns_expected_feedback[outputs3-expectations3-no] PASSED                              [ 80%]
tests/test_week4_dedup_evals.py::test_rationale_judge_uses_gemini_model_uri_without_network PASSED                                                    [ 80%]
tests/test_week4_dedup_evals.py::test_render_experiment_markdown_includes_metrics_cases_and_feedback PASSED                                           [ 81%]
tests/test_week4_triage_evals.py::test_resolve_eval_database_url_accepts_dedicated_eval_database PASSED                                               [ 82%]
tests/test_week4_triage_evals.py::test_resolve_eval_database_url_rejects_operational_or_colliding_database[postgresql://user:pass@localhost:5432/incidentops] PASSED [ 83%]
tests/test_week4_triage_evals.py::test_resolve_eval_database_url_rejects_operational_or_colliding_database[postgresql://user:pass@localhost:5433/incidentops_eval] PASSED [ 84%]
tests/test_week4_triage_evals.py::test_bdd_golden_dataset_covers_severities_and_teams PASSED                                                          [ 85%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_shape PASSED                                                                    [ 85%]
tests/test_week4_triage_evals.py::test_bdd_severity_exact_match_accepts_and_rejects[outputs0-expectations0-yes] PASSED                                [ 86%]
tests/test_week4_triage_evals.py::test_bdd_severity_exact_match_accepts_and_rejects[outputs1-expectations1-no] PASSED                                 [ 87%]
tests/test_week4_triage_evals.py::test_bdd_severity_exact_match_accepts_and_rejects[outputs2-expectations2-no] PASSED                                 [ 88%]
tests/test_week4_triage_evals.py::test_bdd_team_exact_match_accepts_and_rejects[outputs0-expectations0-yes] PASSED                                    [ 89%]
tests/test_week4_triage_evals.py::test_bdd_team_exact_match_accepts_and_rejects[outputs1-expectations1-no] PASSED                                     [ 90%]
tests/test_week4_triage_evals.py::test_bdd_team_exact_match_accepts_and_rejects[outputs2-expectations2-no] PASSED                                     [ 90%]
tests/test_week4_triage_evals.py::test_bdd_domain_contract_rejects_invalid_or_fallback_results[outputs0-yes] PASSED                                   [ 91%]
tests/test_week4_triage_evals.py::test_bdd_domain_contract_rejects_invalid_or_fallback_results[outputs1-no] PASSED                                    [ 92%]
tests/test_week4_triage_evals.py::test_bdd_domain_contract_rejects_invalid_or_fallback_results[outputs2-no] PASSED                                    [ 93%]
tests/test_week4_triage_evals.py::test_bdd_domain_contract_rejects_invalid_or_fallback_results[outputs3-no] PASSED                                    [ 94%]
tests/test_week4_triage_evals.py::test_bdd_domain_contract_rejects_invalid_or_fallback_results[outputs4-no] PASSED                                    [ 95%]
tests/test_week4_triage_evals.py::test_rationale_judge_uses_configured_model_offline PASSED                                                           [ 95%]
tests/test_week4_triage_evals.py::test_rationale_judge_defaults_to_flash_without_network PASSED                                                       [ 96%]
tests/test_week4_triage_evals.py::test_bdd_similar_checkout_history_supports_triage PASSED                                                            [ 97%]
tests/test_week4_triage_evals.py::test_bdd_comparison_uses_named_runs_and_eval_database PASSED                                                        [ 98%]
tests/test_week4_triage_evals.py::test_bdd_skip_judge_keeps_deterministic_scorers PASSED                                                              [ 99%]
tests/test_week4_triage_evals.py::test_runner_redacts_model_inputs_and_omits_historical_ids PASSED                                                    [100%]

===================================================================== warnings summary =====================================================================
tests/test_week4_dedup_evals.py::test_duplicate_decision_exact_returns_expected_feedback[outputs0-expectations0-yes]
  P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\mlflow\store\tracking\sqlalchemy_store.py:357: SADeprecationWarning: The ``noload`` loader strategy is deprecated and will be removed in a future release.  This option produces incorrect results by returning ``None`` for related items. (deprecated since: 2.1)
    sqlalchemy.orm.configure_mappers()

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================================================== 119 passed, 1 skipped, 1 warning in 6.57s =========================================================
(incidentops-starter)
```

### 4.2 Corridas de evaluación en MLflow

```text
uv run --env-file .env python -m evals.run_dedup_eval
2026/12/09 18:49:03 INFO mlflow.models.evaluation.utils.trace: Auto tracing is temporarily enabled during the model evaluation for computing some metrics and debugging. To disable tracing, call `mlflow.autolog(disable=True)`.
2026/12/09 18:49:03 INFO mlflow.genai.utils.data_validation: Testing model prediction with the first sample in the dataset. To disable this check, set the MLFLOW_GENAI_EVAL_SKIP_TRACE_VALIDATION environment variable to True.

✨ Evaluation completed.

Metrics and evaluation results are logged to the MLflow run:
  Run name: dedup_heuristic_baseline
  Run ID: 8bf5bea0a79a4f45b7e4146681bfec00
View the evaluation results at http://localhost:5000/#/experiments/1/evaluation-runs?selectedRunUuid=8bf5bea0a79a4f45b7e4146681bfec00

2026/12/09 18:49:13 INFO mlflow.genai.utils.data_validation: Testing model prediction with the first sample in the dataset. To disable this check, set the MLFLOW_GENAI_EVAL_SKIP_TRACE_VALIDATION environment variable to True.
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(

✨ Evaluation completed.

Metrics and evaluation results are logged to the MLflow run:
  Run name: dedup_langgraph_agent
  Run ID: 8c71a3d5308d4d76b0b2bf83b3b96782
View the evaluation results at http://localhost:5000/#/experiments/1/evaluation-runs?selectedRunUuid=8c71a3d5308d4d76b0b2bf83b3b96782


Resumen comparativo de métricas

dedup_heuristic_baseline
  duplicate_decision_exact/mean: 0.75

dedup_langgraph_agent
  duplicate_decision_exact/mean: 0.875
  short_circuit_strategy/mean: 0.75
  dedup_rationale_groundedness/mean: 0.875
(incidentops-starter) 
---
uv run --env-file .env python -m evals.run_triage_eval
2026/12/09 18:49:33 INFO mlflow.models.evaluation.utils.trace: Auto tracing is temporarily enabled during the model evaluation for computing some metrics and debugging. To disable tracing, call `mlflow.autolog(disable=True)`.
2026/12/09 18:49:33 INFO mlflow.genai.utils.data_validation: Testing model prediction with the first sample in the dataset. To disable this check, set the MLFLOW_GENAI_EVAL_SKIP_TRACE_VALIDATION environment variable to True.

✨ Evaluation completed.

Metrics and evaluation results are logged to the MLflow run:
  Run name: triage_rules_baseline
  Run ID: 97498d62fbb5476b9c785bb12979497f
View the evaluation results at http://localhost:5000/#/experiments/2/evaluation-runs?selectedRunUuid=97498d62fbb5476b9c785bb12979497f

2026/12/09 18:49:45 INFO mlflow.genai.utils.data_validation: Testing model prediction with the first sample in the dataset. To disable this check, set the MLFLOW_GENAI_EVAL_SKIP_TRACE_VALIDATION environment variable to True.
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(
P:\Universidad\Maestria\2026_2\ISIA\tallere_1\starter-project\.venv\Lib\site-packages\langchain_google_genai\chat_models.py:4109: UserWarning: Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored.
  request = self._build_request_config(

✨ Evaluation completed.

Metrics and evaluation results are logged to the MLflow run:
  Run name: triage_langgraph_agent
  Run ID: 6831755262774438a1d5a3ef807fbc73
View the evaluation results at http://localhost:5000/#/experiments/2/evaluation-runs?selectedRunUuid=6831755262774438a1d5a3ef807fbc73


Resumen comparativo de métricas (informativo; sin umbral)

triage_rules_baseline
  domain_contract_and_strategy/mean: 0.0
  severity_exact_match/mean: 0.7
  team_exact_match/mean: 0.8

triage_langgraph_agent
  domain_contract_and_strategy/mean: 1.0
  severity_exact_match/mean: 0.6
  team_exact_match/mean: 0.9
(incidentops-starter)
```
