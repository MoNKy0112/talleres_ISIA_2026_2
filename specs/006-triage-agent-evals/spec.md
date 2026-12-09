# Feature Specification: Evaluaciones del Agente de Triaje

**Feature Branch**: `006-triage-agent-evals`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "Evaluar cuantitativamente el desempeño del Agente de Triaje (`LangGraphTriageAgent`) frente al motor determinista por reglas (`RuleBasedTriageClassifier`) sobre incidentes representativos, midiendo exactitud de severidad, exactitud de equipo, cumplimiento del contrato y estrategia, y calidad de la justificación técnica con un juez LLM en el servidor local de MLflow."

## Clarifications

### Session 2026-12-09

- Q: ¿Hito 006 debe limitarse a reportar la comparación o exigir un umbral mínimo para considerar exitoso al agente? → A: Reportar las métricas de ambos clasificadores, sin umbral de aprobación.
- Q: ¿Con qué frecuencia debe el equipo auditar una muestra de las justificaciones evaluadas por el juez? → A: Mensualmente.

## User Scenarios & Testing

### User Story 1 - Comparar la calidad del triaje en incidentes representativos (Priority: P1)

El equipo de IncidentOps necesita comparar de forma cuantitativa y repetible el
agente de triaje y el clasificador determinista para identificar aciertos y
regresiones en severidad, asignación de equipo y contrato de salida.

**Why this priority**: Una severidad o asignación incorrecta puede retrasar la
respuesta ante una interrupción crítica, una exposición de seguridad o una
degradación de infraestructura.

**Independent Test**: Evaluar ambos clasificadores con los mismos diez casos
etiquetados y comparar sus resultados de severidad, equipo y estrategia.

**Acceptance Scenarios**:

1. **Given** el dataset golden contiene los diez incidentes etiquetados requeridos,
   **When** se prepara una evaluación, **Then** se incluyen los diez casos una vez,
   con cobertura de severidades `P0` a `P3` y de los cuatro equipos, y se conservan
   sus expectativas de severidad, equipo y estrategia del agente.
   **Acceptance test**: `test_bdd_golden_dataset_covers_severities_and_teams`
2. **Given** la severidad de una salida coincide con su expectativa etiquetada,
   **When** se evalúa la severidad, **Then** se obtiene un resultado positivo;
   **And** si la severidad no coincide, se obtiene un resultado negativo.
   **Acceptance test**: `test_bdd_severity_exact_match_accepts_and_rejects`
3. **Given** el equipo recomendado de una salida coincide con su expectativa,
   **When** se evalúa el equipo, **Then** se obtiene un resultado positivo;
   **And** si el equipo no coincide, se obtiene un resultado negativo.
   **Acceptance test**: `test_bdd_team_exact_match_accepts_and_rejects`
4. **Given** una salida contiene severidad o equipo no permitidos, estrategia
   distinta de la esperada o degradación a `heuristic_fallback`, **When** se
   evalúa el contrato, **Then** se obtiene un resultado negativo que identifica
   la violación.
   **Acceptance test**: `test_bdd_domain_contract_rejects_invalid_or_fallback_results`
5. **Given** ambos clasificadores completaron los diez casos, **When** se presenta
   la comparación, **Then** se muestran sus métricas sin aplicar un umbral de
   aprobación ni declarar bloqueado al agente por una puntuación mínima.
   **Acceptance test**: `test_bdd_comparison_reports_metrics_without_threshold`

---

### User Story 2 - Verificar que las justificaciones sean técnicamente fundamentadas (Priority: P2)

El equipo necesita determinar si una clasificación aparentemente correcta se
apoya en evidencia del incidente y no en una palabra engañosa o una causa
inventada.

**Why this priority**: Una justificación sin sustento puede ocultar errores de
clasificación y reducir la confianza en las recomendaciones del agente.

**Independent Test**: Construir el juez sin contactar un modelo y verificar que
su identidad siga la configuración de evaluación.

**Acceptance Scenarios**:

1. **Given** `GEMINI_JUDGE_MODEL` selecciona el modelo configurado, **When** se
   construye el juez de justificación, **Then** el URI del modelo tiene el formato
   `gemini:/<modelo>` y la construcción no requiere una solicitud de red.
   **Acceptance test**: `test_bdd_rationale_judge_uses_configured_model_offline`
2. **Given** `TRIAGE-09` describe un fallo de pago en checkout retail similar a
   incidentes históricos de checkout, **When** el agente lo clasifica con historial
   disponible en el entorno de evaluación, **Then** devuelve `P0`,
   `Backend-Core` y una justificación fundamentada en los síntomas compartidos.
   **Acceptance test**: `test_bdd_similar_checkout_history_supports_triage`
3. **Given** la revisión mensual incluye evaluaciones humanas de una muestra
   de justificaciones, **When** el responsable las compara con las del juez,
   **Then** registra todas las discrepancias de la muestra para seguimiento.
   **Acceptance test**: `test_bdd_human_audit_records_judge_discrepancies`

---

### User Story 3 - Ejecutar una comparación aislada y repetible (Priority: P1)

El equipo necesita corridas identificables de baseline y agente que puedan
compararse sin alterar los datos operativos ni requerir servicios externos en las
pruebas unitarias.

**Why this priority**: La evaluación debe poder repetirse con seguridad y no
comprometer la base de datos de la aplicación.

**Independent Test**: Ejercitar la orquestación con dobles offline para sus
fronteras externas y verificar nombres de corridas, base de evaluación y opción
de omitir el juez.

**Acceptance Scenarios**:

1. **Given** está disponible el entorno aislado de evaluación, **When** se ejecuta
   la comparación, **Then** crea las corridas `triage_rules_baseline` y
   `triage_langgraph_agent`, evalúa los mismos diez casos en ambas y deja intactos
   los datos de `db`.
   **Acceptance test**: `test_bdd_comparison_uses_named_runs_and_eval_database`
2. **Given** se selecciona la opción de evaluación rápida, **When** se ejecutan
   ambas corridas, **Then** permanecen activos los scorers deterministas y de
   contrato, y se omite el juez LLM de justificación.
   **Acceptance test**: `test_bdd_skip_judge_keeps_deterministic_scorers`

---

### Edge Cases

- El clasificador devuelve una severidad o equipo fuera de los literales
  permitidos; el contrato debe fallar aunque los demás campos sean correctos.
- El agente devuelve una clasificación válida con `heuristic_fallback`; el
  contrato debe registrar la degradación y no contarla como éxito del agente.
- El incidente describe el bloqueo de una cuenta personal e incluye “hoy mismo”;
  la urgencia léxica no debe convertir un impacto individual en una interrupción
  general del servicio.
- El incidente describe exposición entre empresas al alterar `company_id`, sin
  “urgente” ni “502”; el impacto de seguridad debe seguir clasificándose.
- No hay incidentes históricos similares disponibles; el caso debe producir una
  clasificación y no afirmar que se recuperó contexto inexistente.
- Se omite el juez; los resultados de severidad, equipo y contrato/estrategia
  siguen disponibles.
- No se puede acceder al tracker local o a la base de evaluación; el runner debe
  informar del fallo y no recurrir a la base operativa.
- Los reportes o fragmentos históricos contienen claves, tokens, secretos,
  direcciones de correo o teléfonos; la información sensible debe sanearse antes
  de enviarse a Gemini y los IDs históricos deben permanecer locales.

## Requirements

### Functional Requirements

- **FR-001**: El dataset de evaluación MUST contener exactamente diez casos
  etiquetados, con IDs estables `TRIAGE-01` a `TRIAGE-10`. Cada caso MUST
  identificar el incidente, su descripción, severidad y equipo esperados, y la
  estrategia esperada del agente exitoso (`langgraph_agent`).
- **FR-002**: Las etiquetas esperadas MUST ser:

  | Caso | Incidente / señal representativa | Severidad | Equipo |
  |---|---|---|---|
  | `TRIAGE-01` | `INC-1001`: HTTP 502 en el gateway de pagos con tarjeta | `P0` | `Backend-Core` |
  | `TRIAGE-02` | `INC-1002`: cuenta personal bloqueada que menciona “hoy mismo” | `P2` | `Security-IAM` |
  | `TRIAGE-03` | `INC-1003`: dashboard histórico tarda 4.5 s con más de 10.000 órdenes | `P2` | `Backend-Core` |
  | `TRIAGE-04` | `INC-1004`: solicitud estética para cambiar el color del botón de exportación CSV | `P3` | `Backend-Core` |
  | `TRIAGE-05` | `INC-1005`: PostgreSQL primario con 94% de uso de conexiones y timeouts | `P1` | `Data-DBA` |
  | `TRIAGE-06` | `INC-1007` / Caso 4 S3: exposición entre empresas al alterar `company_id` en URL PDF (IDOR), sin “urgente” ni “502” | `P0` | `Security-IAM` |
  | `TRIAGE-07` | `INC-1010`: rotación programada de certificado TLS en staging, vence en 14 días | `P3` | `Platform-SRE` |
  | `TRIAGE-08` | `INC-629EE30B` / Caso 2 S3: checkout no finaliza compras con tarjeta y facturación caída, sin “502” | `P0` | `Backend-Core` |
  | `TRIAGE-09` | `INC-LIVE-005` / Caso 5 S3: sigue fallando el cobro en carrito retail con síntoma de checkout; hay similitud histórica | `P0` | `Backend-Core` |
  | `TRIAGE-10` | Caso nuevo: Ingress de Kubernetes en producción tiene timeouts frecuentes en 35% de solicitudes a microservicios internos | `P1` | `Platform-SRE` |

- **FR-003**: El dataset MUST ubicarse en
  `evals/datasets/triage_golden.json` y cubrir cada severidad (`P0`, `P1`, `P2`,
  `P3`) y cada equipo permitido (`Backend-Core`, `Platform-SRE`, `Data-DBA`,
  `Security-IAM`).
- **FR-004**: Los cuatro scorers MUST estar en
  `evals/scorers/triage_scorers.py`. `severity_exact_match(outputs, expectations)`
  MUST devolver `Feedback` positivo solo cuando
  `outputs["severity"] == expectations["severity"]`. `team_exact_match(outputs,
  expectations)` MUST devolver `Feedback` positivo solo cuando
  `outputs["recommended_team"] == expectations["recommended_team"]`. Cada scorer
  MUST devolver resultado negativo y rationale cuando su comparación falla.
- **FR-005**: `domain_contract_and_strategy(outputs, expectations)` MUST rechazar
  severidades fuera de `P0`–`P3`, equipos fuera de los cuatro valores permitidos y
  cualquier estrategia distinta de
  `expectations["expected_agent_strategy"]` (que será `langgraph_agent` para el
  agente exitoso). MUST identificar el baseline determinista y
  `heuristic_fallback` como estrategias no exitosas del agente.
- **FR-006**: `build_triage_rationale_judge(judge_model=None)` MUST construir el
  juez `triage_rationale_quality` con valor `Literal["yes", "no"]` y generación
  previa de rationale. El juez MUST evaluar coherencia entre explicación y
  clasificación, y fundamentación en evidencia del incidente: impacto individual,
  interrupción sistémica, exposición de seguridad y urgencia léxica engañosa.
- **FR-007**: El modelo del juez MUST configurarse mediante `GEMINI_JUDGE_MODEL`,
  con valor por defecto `gemini-2.5-flash`, y usar el URI `gemini:/<modelo>`.
  El runner MUST admitir `--skip-judge` sin omitir scorers deterministas.
- **FR-008**: `evals/run_triage_eval.py` MUST conectarse al tracker local
  configurado por `MLFLOW_TRACKING_URI` y crear el experimento
  `incidentops-triage-evals`. MUST crear la corrida `triage_rules_baseline`
  usando la interfaz existente `RuleBasedTriageClassifier(strategy="heuristic")`;
  la capa de evaluación MUST normalizar la estrategia de salida a
  `heuristic_baseline`. MUST crear la corrida `triage_langgraph_agent` con
  `LangGraphTriageAgent` y `PgVectorIncidentSemanticStore`.
- **FR-009**: El runner MUST preparar el entorno llamando a
  `prepare_eval_environment()` y MUST usar `db-eval` para los datos y el historial
  semántico de evaluación. MUST NOT leer, escribir, limpiar ni alterar de otro
  modo la base operativa `db`.
- **FR-010**: La suite estándar MUST verificar estructura del dataset, scorers,
  construcción del juez y orquestación comparativa 100% offline, sin solicitudes
  a Gemini, Docker ni al servidor MLflow. La implementación de este hito MUST NOT
  modificar archivos dentro de `src/`.
- **FR-011**: El equipo MUST comparar al menos mensualmente una muestra
  representativa de juicios automáticos de rationale con evaluaciones humanas y
  registrar discrepancias que indiquen deriva del juez o explicaciones sin sustento.
- **FR-012**: La comparación MUST presentar las métricas observadas sin exigir
  un umbral de aprobación ni convertirlas en una condición de bloqueo del agente.
- **FR-013**: Antes de enviar reportes o contexto histórico a Gemini para
  clasificación, embeddings o juicio, MUST sanear claves API, tokens Bearer,
  valores `password=...` y `secret=...`, correos y teléfonos. Los IDs históricos
  MUST permanecer locales como referencias y no enviarse al modelo.

### Key Entities

- **Caso golden de triaje**: Incidente representativo con ID estable y etiquetas
  esperadas de severidad, equipo y estrategia del agente exitoso.
- **Corrida de evaluación**: Ejecución identificada de un clasificador sobre los
  mismos casos golden, con resultados comparables.
- **Feedback de scorer**: Evaluación determinista de severidad, equipo o contrato,
  con resultado positivo/negativo y rationale.
- **Evaluación de rationale**: Juicio sobre la coherencia y fundamentación de la
  explicación técnica en la evidencia del incidente.

## Success Criteria

### Measurable Outcomes

- **SC-001**: El dataset contiene exactamente 10 casos únicos y cubre las cuatro
  severidades y los cuatro equipos permitidos.
- **SC-002**: Ambas corridas evalúan los 10 casos y presentan severidad, equipo,
  estrategia y rationale por caso para su comparación.
- **SC-003**: La exactitud de severidad y equipo se informa por separado para
  cada corrida y puede compararse con las etiquetas esperadas de los diez casos;
  la comparación es informativa y no aplica umbrales de aprobación.
- **SC-004**: Cada severidad inválida, equipo no permitido, estrategia baseline o
  `heuristic_fallback` es detectado por el scorer de contrato/estrategia.
- **SC-005**: Cuando está habilitado, el juez registra un resultado para los diez
  rationales del agente; cuando se omite, siguen disponibles los resultados de
  los scorers deterministas.
- **SC-006**: Las comparaciones repetidas mantienen intactos los datos de `db` y
  utilizan el entorno de evaluación aislado.
- **SC-007**: Las pruebas unitarias del flujo de evaluación pasan sin red,
  credenciales Gemini, Docker ni un servidor MLflow activo.
- **SC-008**: Cada auditoría humana programada registra el resultado de todos los
  rationales muestreados e identifica cada desacuerdo con el juez automático.
- **SC-009**: Se completa al menos una auditoría humana mensual y el contenido
  sensible definido en FR-013 no aparece en solicitudes enviadas a Gemini.

## Assumptions

- Las etiquetas solicitadas son la referencia aceptada para la evaluación,
  incluido `P2` para el bloqueo de cuenta personal pese a “hoy mismo”.
- Las métricas sirven para comparación y seguimiento; Hito 006 no introduce
  umbrales que bloqueen una versión del agente.
- Los casos esperan `langgraph_agent` al evaluar el agente; el baseline conserva
  su propia estrategia y no se presenta como resultado del agente.
- El historial de incidentes para evaluación se prepara antes de la comparación;
  la similitud histórica requerida por `TRIAGE-09` está disponible en ese entorno.
- `--skip-judge` desactiva solo el juez de rationale; el clasificador LangGraph
  todavía requiere el acceso al modelo que necesite para clasificar.
- Las auditorías humanas cubren una muestra mensual de rationales. El responsable
  de la evaluación define el tamaño de la muestra sin cambiar el contrato de los
  casos golden.
