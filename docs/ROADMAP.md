# Roadmap

## H001 — Triaje multi-interfaz
Clasificar y enrutar reportes de forma determinista, sin persistirlos, para su consulta inmediata desde web y terminal.

## H002 — Resumen de incidentes activos
Consultar incidentes activos, incumplimientos de SLA y resultados filtrados por componente desde web y terminal.

## H003 — Ciclo de vida, duplicados y SLA
Registrar incidentes de forma persistente, advertir sobre equivalentes abiertos y auditar su SLA para cualquier instante de referencia.

## H004 — Persistencia relacional y runtime en contenedores
Preparar una ejecución reproducible en contenedores con una base de datos relacional dedicada y una verificación real de conectividad operativa.

## H005 — Triaje agéntico con respaldo determinista
Sustituir las reglas literales de severidad, componente, equipo y correlación por un agente que consulte incidentes similares, con respaldo determinista automático en REST, CLI y MCP.

## H006 — Evaluación Sistemática de Agentes (Graders & Evals)
Disponer de una suite reproducible que compare cuantitativamente clasificadores deterministas heredados y agentes LangGraph mediante métricas exactas y calidad de justificación con LLM-as-a-Judge sobre una plataforma autohospedada en contenedores.

## H007 — Endurecimiento de Seguridad en Adaptadores y Quality Gates
Implementar defensa en profundidad en adaptadores frente a V1–V4 mediante guardrails en agentes, una frontera MCP segura, controles OWASP en FastAPI, un Dockerfile no-root y análisis estático `ruff --select S` en CI, sin comprometer la pureza de `src/domain/`.
