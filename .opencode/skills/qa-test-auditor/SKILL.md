---
name: qa-test-auditor
description: Diseña pruebas TDD guiadas por contratos y audita suites frente a pruebas engañosas, casos límite y cobertura real de domain/application.
---

# QA Test Auditor

Usa esta skill al diseñar, revisar o ampliar pruebas. Prioriza evidencia de comportamiento observable y contratos sobre detalles internos de implementación.

## Flujo TDD guiado por contrato

1. Lee la especificación, contrato, criterios de aceptación y comportamiento público actual antes de escribir pruebas. Identifica entradas, salidas, errores, invariantes y límites.
2. Antes de tocar la implementación, escribe casos RED para el comportamiento requerido, incluidos casos inválidos, límites y regresiones relevantes. Cada prueba debe fallar por la ausencia o incorrección de ese comportamiento, no por errores de configuración.
3. Ejecuta primero las pruebas nuevas y confirma la causa de cada fallo. Luego implementa el cambio mínimo, verifica GREEN y ejecuta las pruebas relacionadas y la suite completa.
4. No modifiques producción para hacer pasar una prueba cuyo resultado contradiga el contrato. Aclara la ambigüedad o corrige el caso de prueba con evidencia.

## Auditoría contra Reward Hacking

Revisa explícitamente cada prueba nueva o generada y rechaza o corrige estas señales:

1. **Aserciones vacías o triviales:** por ejemplo, `assert res is not None`, comprobar solo que no hubo excepción o verificar únicamente el tipo. Afirma valores, efectos y errores concretos del contrato.
2. **Mocks que reemplazan la lógica bajo prueba:** no simules la función, método o decisión que la prueba pretende validar. Usa dobles solo para fronteras externas (red, reloj, proveedor, base de datos) y comprueba el resultado observable de la lógica real.
3. **Falta de casos límite o inválidos:** incluye, según el contrato, valores vacíos, límites, formatos incorrectos, ausencia de datos, errores de dependencia y estados relevantes. No inventes requisitos fuera del contrato.
4. **Pruebas inmunes a invertir una condición de negocio:** para cada rama crítica, verifica que invertir la condición o el resultado esperado haría fallar una prueba. Añade pares positivos/negativos o pruebas de frontera que discriminen ambos comportamientos.

Registra cualquier señal encontrada con la prueba afectada, el comportamiento que no detectaría y el ajuste recomendado. No cuentes una prueba como evidencia si puede pasar aunque el comportamiento requerido esté roto.

## Cobertura y calidad

- Exige **al menos 80% de cobertura real** tanto en `src/domain/` como en `src/application/`; informa por separado el porcentaje de ambas capas y el comando/herramienta usados.
- Usa cobertura de líneas y, cuando esté disponible, de ramas. Investiga líneas o decisiones de negocio críticas no cubiertas aunque el porcentaje global supere el umbral.
- No infles cobertura con pruebas triviales, mocks de lógica interna, repetición de casos equivalentes ni ejecución de código sin aserciones significativas. La cobertura complementa, nunca sustituye, la auditoría de Reward Hacking.
- Si la herramienta de cobertura no está disponible, informa que el umbral no pudo verificarse; no estimes ni afirmes que se alcanzó.

## Informe

Resume el contrato y alcance revisados, los casos RED/GREEN ejecutados, las señales de pruebas engañosas encontradas, los resultados de cobertura separados para domain y application, y cualquier límite de verificación. Distingue claramente pruebas ejecutadas de recomendaciones pendientes.
