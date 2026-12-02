# Verificación M01 — 7 de octubre de 2026

## Backend MySQL y Alembic

- 12 pruebas aprobadas, 1 omitida, 1 advertencia; suite final: 3.02 segundos.
- Configuración mysql+pymysql verificada: host, puerto, base y charset desde pydantic-settings.
- Alembic upgrade/downgrade verificados en SQLite aislado; metadata y esquema sin diferencias.
- SQL offline generado mediante Alembic con dialecto MySQL, sin acceder a DB.
- Seed probado dos veces: seis roles, un administrador y un evento de creación; sin duplicados.
- Login, revocación, roles, aislamiento, CSRF, recuperación y auditoría de lecturas/rechazos verificados.
- Advertencia no bloqueante: Starlette depreca el cliente httpx de TestClient.
- backend/.env local creado con secretos aleatorios; excluido del repositorio. Credenciales no publicadas.
- MySQL real no ejecutado: Docker/Compose no se encontraron en el equipo.
- Prueba real lista: RUN_MYSQL_TESTS=1 después de MySQL, alembic upgrade head y seed.
- SMTP requiere proveedor configurado; no se añade servicio de correo al Compose.

## SPA conservada

Compilación Vite correcta, 1 E2E público aprobado y 1 E2E autenticado omitido. Capturas desktop/móvil inspeccionadas. No se modificó el frontend en esta entrega backend.

La validación aislada no acredita bloqueos, collation, migración o conectividad en un servidor MySQL real. Los comandos de ejecución están en README.md y la entrega de archivos en docs/BACKEND_M01.md.
