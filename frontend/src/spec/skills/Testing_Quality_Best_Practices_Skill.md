---
name: testing-quality-best-practices
description: Estrategia de pruebas de backend, MySQL, SPA y carga para cambios del sistema de talleres.
version: 1.0.0
type: skill
project: Sistema de gestión de talleres mecánicos
phase: 1
modules: [M01, M02]
stack: [pytest, httpx, Playwright, MySQL 8, Locust]
used_by: [orquestador]
language: es
---

# Testing_Quality_Best_Practices_Skill.md

## Objetivo
Elegir pruebas proporcionales al riesgo para comprobar reglas de negocio, integración con MySQL y flujos visibles de la SPA.

## Tipos y ubicación
- **Unitarias:** funciones puras y reglas de validación; backend en `backend/tests/test_*.py`.
- **API/integración:** endpoints, autorización, persistencia y transacciones con `pytest`/`httpx`; usar base aislada o fixtures controladas.
- **MySQL real:** reservar para comportamientos del motor, migraciones, constraints y conexión. Habilitar explícitamente con `RUN_MYSQL_TESTS=1` y una base de pruebas.
- **E2E:** flujos de usuario en `frontend/tests/*.spec.js` con Playwright; simular API si se prueba exclusivamente la interacción UI.
- **Carga:** escenarios Locust en `backend/tests/locustfile.py`; ejecutarlos contra un ambiente desechable y datos representativos.

## Casos importantes del dominio
- Probar permisos por rol en backend y que el aislamiento entre talleres se mantiene también en peticiones por ID.
- Cubrir límites de contraseña (5, 6, 8 y 9 caracteres) contra la política compartida.
- Probar VIN/RFC/placa normalizados, duplicados concurrentes, estado de cliente, relaciones históricas y archivos inválidos/excesivos.
- Probar migración desde esquema anterior y desde una base vacía cuando se cambie el modelo.
- Verificar respuestas 401/403/409/422 y que errores no revelen SQL, secretos o existencia de datos ajenos.
- En E2E, comprobar carga, error y estado vacío además del camino exitoso.

## Aislamiento y confiabilidad
- Cada prueba debe preparar y limpiar sus propios datos, no depender del orden ni del seed compartido.
- No ejecutar pruebas de carga contra datos de desarrollo/producción ni incluir credenciales reales en fixtures.
- Evitar asserts solo de implementación; verificar contratos, efectos persistidos y permisos.
- No declarar umbrales de cobertura obligatorios hasta que exista una política y reporte configurados en el proyecto.
- No añadir o ejecutar pruebas fuera del alcance solicitado; cuando se solicite validación, reportar comandos y resultados reales.

## Comandos del proyecto
Desde `backend/`:
```powershell
.\.venv\Scripts\python.exe -m pytest -q
$env:RUN_MYSQL_TESTS='1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_database.py
```

Desde `frontend/`:
```powershell
npm run test:e2e
npm run build
```

Para carga, instalar Locust en el entorno apropiado y ejecutar el `locustfile.py` contra una API de prueba; los parámetros dependen del escenario y ambiente.

## Checklist
- [ ] Las pruebas corresponden al riesgo y capa modificada.
- [ ] Los datos y servicios externos están aislados.
- [ ] Se cubren permisos, tenant y errores negativos relevantes.
- [ ] Los resultados reportados fueron ejecutados, no inferidos.
