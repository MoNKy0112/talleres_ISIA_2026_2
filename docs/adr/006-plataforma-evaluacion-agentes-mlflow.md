# ADR-006: Plataforma autohospedada para evaluación de agentes con MLflow

- **Estado**: Aceptado
- **Fecha**: 2026-12-09
- **Autor(es)**: Equipo IncidentOps
- **Reemplaza a**: *(Ninguno)*

---

## 1. Contexto y Problema

IncidentOps necesita evaluar de forma sistemática y reproducible los agentes
LangGraph en un entorno local coherente con `docker-compose.yml`. La plataforma
de evaluación debe permanecer aislada de las capas de dominio y aplicación:
`src/domain/` y `src/application/` no deben depender de bibliotecas de
evaluación. Además, las evaluaciones no deben alterar la base operacional `db`
ni exigir licencias pagas o cuentas en servicios externos.

La solución debe permitir registrar experimentos y resultados, comparar
clasificadores y usar evaluadores deterministas y jueces LLM sin convertir esas
capacidades en dependencias del runtime operacional.
----------------------------------------------------

## 2. Opciones Consideradas

1. **Opción A — MLflow 3 autohospedado (elegida)**:

- *Ventajas*: Se ejecuta como un contenedor liviano `ghcr.io/mlflow/mlflow:v3.18.0`
  con SQLite, dentro de `profiles: ["eval"]` junto a la base aislada `db-eval`.
  Apache 2.0; no requiere cuenta externa ni licencia paga. Ofrece un SDK unificado
  para `mlflow.genai.evaluate()`, `@scorer` y `make_judge`, incluido el URI
  `gemini:/` para jueces. Encaja con el perfil y la topología locales existentes.
- *Desventajas*: El almacenamiento SQLite y los artefactos locales son adecuados
  para este entorno, pero no proporcionan por sí solos la disponibilidad,
  concurrencia ni operación de un servicio de tracking de producción a escala.
  El uso de un proveedor LLM puede seguir requiriendo credenciales del proveedor.

2. **Opción B — LangSmith**:

- *Ventajas*: Integración nativa con LangChain y herramientas de evaluación como
  `openevals` y `agentevals`; ofrece una experiencia especializada para trazas y
  evaluaciones de agentes.
- *Desventajas*: El plan gratuito está limitado al servicio en la nube y el
  autohospedaje requiere Enterprise de pago sobre Kubernetes. No satisface las
  restricciones de costo y simplicidad del entorno local.

3. **Opción C — Arize Phoenix**:

- *Ventajas*: Puede ejecutarse en un contenedor liviano, se integra con
  OpenTelemetry y permite observar y evaluar aplicaciones de IA localmente.
- *Desventajas*: Usa Elastic License 2.0, que introduce restricciones frente a
  las licencias permisivas buscadas, y su ecosistema de evaluación se distribuye
  entre varios paquetes Python en lugar de un SDK unificado.

4. **Opción D — Langfuse autohospedado**:

- *Ventajas*: Licencia MIT, autohospedable y con una interfaz completa para
  observabilidad y gestión de prompts/evaluaciones.
- *Desventajas*: Su despliegue local requiere aproximadamente 6–7 contenedores,
  incluidos ClickHouse, Redis y MinIO; el consumo de RAM y la complejidad
  operativa son altos para el entorno de desarrollo de este proyecto.

---

## 3. Decisión Arquitectónica

Se adopta **MLflow 3 autohospedado** como plataforma de evaluación. El servicio
`mlflow` usa la imagen `ghcr.io/mlflow/mlflow:v3.18.0`, SQLite y almacenamiento
local de artefactos; tanto este servicio como `db-eval` se habilitan únicamente
mediante el perfil Compose `eval`. Los runners y scorers permanecen en el límite
`evals/`; `src/` no importa ni depende de MLflow. La base `db` y el servicio API
operacional permanecen separados del perfil de evaluación.

```mermaid
flowchart LR
    subgraph App["Aplicación operacional"]
        SRC["src/"]
        DB["db"]
        API["api"]
        API --> SRC
        API --> DB
    end

    subgraph Evaluation["Perfil Docker Compose: eval"]
        EVALS["evals/"]
        EDB["db-eval"]
        MLFLOW["mlflow<br/>SQLite + artefactos locales"]
        EVALS --> EDB
        EVALS --> MLFLOW
    end
```

---

## 4. Consecuencias y Trade-offs

- **Positivas**: La evaluación queda aislada del código de dominio y aplicación,
  así como de la base operacional. La topología local reduce dependencias de
  infraestructura externa y evita licencias pagas. El SDK unificado permite
  registrar evaluaciones deterministas y juicios LLM en una plataforma común.
  El perfil Compose mantiene opcionales los contenedores de evaluación.
- **Negativas / Trade-offs**: SQLite y artefactos locales limitan la concurrencia,
  durabilidad compartida y escalabilidad frente a un backend de tracking
  dedicado. El operador debe gestionar el volumen local y configurar
  credenciales si el juez invoca un modelo externo. La integración con
  proveedores de modelos puede tener costos o requisitos propios, aunque MLflow
  no los imponga.
