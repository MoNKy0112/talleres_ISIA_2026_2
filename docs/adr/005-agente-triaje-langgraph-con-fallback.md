# ADR-005: Triaje agéntico con fallback determinista
- **Estado**: Aceptado
- **Fecha**: 2026-11-28
- **Autor(es)**: Equipo IncidentOps
- **Reemplaza a**: Parcialmente, la restricción de “motor de triaje exclusivamente determinista por reglas” de `docs/constitution.md` (sección 1) y ADR-003; el motor determinista permanece como baseline y fallback automático detrás de un puerto.
---
## 1. Contexto y Problema

Las reglas literales de `triage_rules.py` son predecibles, pero pueden clasificar de forma distinta reportes parafraseados como `INC-3102`, sobrerreaccionar ante palabras aisladas como “hoy” o no reconocer señales de seguridad expresadas como IDOR. El triaje requiere aprovechar el historial de incidentes similares sin perder disponibilidad cuando falten conectividad, cuota del LLM o credenciales.

La decisión es desacoplar la clasificación para que un agente pueda aportar contexto histórico, mientras el clasificador determinista existente siga disponible como mecanismo automático de respaldo en REST, CLI y MCP.
---
## 2. Opciones Consideradas

1. **Opción A — Integrar el LLM directamente en el dominio**:
- *Ventajas*: Mantiene la clasificación en el módulo donde hoy residen las reglas y concentra en un único lugar la lógica de clasificación.
- *Desventajas*: Contamina el dominio puro con `langchain-google-genai`, red y fallos de disponibilidad; no ofrece un fallback determinista nativo sin añadir otra capa de coordinación.
2. **Opción B — Puerto de clasificación con agente outbound y fallback de dominio**:
- *Ventajas*: Protege las fronteras hexagonales, conserva `RuleBasedTriageClassifier` apoyado en `triage_rules.py` como fallback automático y reutiliza `IncidentSemanticSearchPort` para consultar incidentes históricos similares, sin depender de playbooks ni runbooks externos.
- *Desventajas*: Añade coordinación entre `TriageClassifierPort`, el agente LangGraph, la búsqueda semántica y el clasificador determinista; también introduce costos operativos de LLM y embeddings cuando el agente está disponible.
---
## 3. Decisión Arquitectónica

Se adopta la **Opción B**. `TriageClassifierPort` se define en la capa de aplicación para desacoplar la clasificación del caso de uso. `LangGraphTriageAgent` implementa el puerto en adaptadores outbound mediante un `StateGraph`, `ChatGoogleGenerativeAI` y recuperación de incidentes históricos similares a través de `IncidentSemanticSearchPort`. No se incorporan playbooks ni runbooks externos.

`RuleBasedTriageClassifier`, apoyado en `triage_rules.py`, se conserva como baseline y respaldo determinista automático ante falta de credenciales, errores de red, cuotas, timeouts u otras fallas del agente. Los resultados exponen `strategy` y `similar_incident_ids` por REST, CLI y MCP a través del mismo caso de uso compartido.

```mermaid
flowchart LR
    subgraph Inbound["Adaptadores de entrada"]
        REST["REST"]
        CLI["CLI"]
        MCP["MCP"]
    end

    subgraph Application["Aplicación"]
        SERVICE["IncidentService"]
        TRIAGE_PORT["TriageClassifierPort"]
        SEMANTIC_PORT["IncidentSemanticSearchPort"]
    end

    subgraph Domain["Dominio"]
        RULE_CLASSIFIER["RuleBasedTriageClassifier"]
        RULES["triage_rules.py"]
    end

    subgraph Outbound["Adaptadores de salida"]
        LANGGRAPH["LangGraphTriageAgent"]
        VECTOR_STORE["PgVectorIncidentSemanticStore"]
    end

    REST --> SERVICE
    CLI --> SERVICE
    MCP --> SERVICE
    SERVICE --> TRIAGE_PORT
    LANGGRAPH -. "implementa" .-> TRIAGE_PORT
    LANGGRAPH --> SEMANTIC_PORT
    VECTOR_STORE -. "implementa" .-> SEMANTIC_PORT
    LANGGRAPH --> RULE_CLASSIFIER
    RULE_CLASSIFIER --> RULES
```
---
## 4. Consecuencias y Trade-offs
- **Positivas**: Los canales comparten una única clasificación de aplicación; el historial semántico aporta contexto para reportes parafraseados y el motor de reglas mantiene una ruta disponible y determinista ante fallas externas.
- **Negativas / Trade-offs**: Aumentan la complejidad de composición y pruebas del grafo y sus adaptadores; el agente requiere credenciales, conectividad y cuota, y sus resultados pueden variar, por lo que se conserva el fallback como baseline operativo.
