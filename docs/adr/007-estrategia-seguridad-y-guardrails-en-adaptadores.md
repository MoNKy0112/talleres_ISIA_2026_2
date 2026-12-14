# ADR-007: Estrategia de seguridad y guardrails en adaptadores
- **Estado**: Propuesto
- **Fecha**: 2026-12-14
- **Autor(es)**: MoNKy0112
- **Reemplaza a**: *(Ninguno)*
---
## 1. Contexto y Problema

IncidentOps acepta reportes y contexto histórico que pueden contener texto malicioso o no confiable. Los agentes que procesan ese contenido y las interfaces que exponen capacidades de lectura o escritura requieren controles de seguridad, pero esos controles deben respetar la arquitectura hexagonal existente.

La decisión estructural es dónde ubicar los guardrails de agentes y los controles de las fronteras de entrada, manteniendo `src/domain/` puro y agnóstico de prompts, LLM y protocolos.
---
## 2. Opciones Consideradas

1. **Opción A — Guardrails deterministas y defensa en profundidad en adaptadores (elegida)**:
- *Ventajas*: Ubica los controles junto a las fronteras que conocen el formato y el riesgo: los adaptadores secundarios delimitan y examinan contenido antes de entregarlo a agentes, y los adaptadores primarios aplican controles propios de MCP y HTTP. No incorpora una dependencia de seguridad remota ni filtra detalles de prompts o protocolos al dominio.
- *Desventajas*: Los patrones deterministas requieren mantenimiento y pueden omitir variantes nuevas o marcar texto legítimo. La delimitación estructural reduce ambigüedad, pero no vuelve confiable el contenido ni garantiza por sí sola que un modelo ignore una instrucción maliciosa.
2. **Opción B — Proxy o modelo guardia externo dedicado**:
- *Ventajas*: Un componente especializado, como Llama Guard o NeMo Guardrails desplegado como servicio, puede centralizar políticas de inspección y aplicarlas a varios agentes; también permite evolucionar el mecanismo de detección independientemente de cada agente.
- *Desventajas*: Añade una dependencia remota y otra frontera de confianza, con latencia, disponibilidad, costos y gestión adicional de datos. Sus decisiones también pueden ser probabilísticas y exigir una estrategia de degradación cuando el servicio no esté disponible.
3. **Opción C — Validaciones de prompts y seguridad LLM dentro de `src/domain/`**:
- *Ventajas*: Concentraría reglas en un módulo común y haría que los componentes consumidores compartieran la misma lógica de validación.
- *Desventajas*: Acoplaría el dominio a conceptos de prompts, modelos y formatos de integración; mezclaría seguridad de adaptadores con reglas de negocio y dificultaría mantener el núcleo determinista, reutilizable y agnóstico de tecnologías.
---
## 3. Decisión Arquitectónica

Se adopta la **Opción A**. Los guardrails de contenido para agentes pertenecen a adaptadores secundarios, junto a las integraciones que procesan texto y contexto recuperado. Los controles de autorización, validación y respuesta propios de MCP y HTTP pertenecen a sus adaptadores primarios. `src/domain/` permanece puro y no conoce prompts, LLM ni protocolos.

Esta distribución permite reforzar cada frontera de confianza en el lugar que conoce sus capacidades y entradas, sin convertir el núcleo de negocio en una capa de seguridad específica de proveedores. Los controles deben complementarse: el saneamiento y el etiquetado del contenido no sustituyen la autorización de acciones ni la validación de resultados.

```mermaid
flowchart LR
    subgraph Inbound["Adaptadores primarios · frontera de confianza"]
        FASTAPI["FastAPI / HTTP"]
        MCP["MCP"]
    end

    subgraph Core["Núcleo agnóstico"]
        APP["Application"]
        DOMAIN["Domain puro\nsin prompts, LLM ni protocolos"]
    end

    subgraph Outbound["Adaptadores secundarios · frontera de confianza"]
        GUARDRAILS["agent_guardrails.py"]
        AGENTS["Agentes LangGraph"]
        OBSERVABILITY["observability.py"]
    end

    FASTAPI --> APP
    MCP --> APP
    APP --> DOMAIN
    APP -. "puertos" .-> AGENTS
    AGENTS -. "implementan puertos" .-> APP
    GUARDRAILS --> AGENTS
    AGENTS --> OBSERVABILITY
```
---
## 4. Consecuencias y Trade-offs
- **Positivas**: Las responsabilidades de seguridad quedan junto a sus fronteras de confianza; el dominio conserva su pureza y portabilidad; los guardrails y controles de transporte pueden probarse y evolucionar sin introducir dependencias de seguridad externas en el núcleo.
- **Negativas / Trade-offs**: Se mantiene lógica de defensa en más de un adaptador y se requiere coordinación para evitar políticas inconsistentes. Los patrones deterministas necesitan revisión periódica y no detectan necesariamente toda forma de inyección; el etiquetado estructural tampoco elimina el riesgo residual del comportamiento del modelo.
