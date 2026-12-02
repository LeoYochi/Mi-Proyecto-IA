---
name: backend-tooling
description: Herramientas y convenciones técnicas actualmente utilizadas por el backend.
version: 1.0.0
language: es
---

# Documentación de herramientas backend

## Herramientas en uso
- Python 3.11 o posterior para el backend.
- FastAPI y Pydantic para API, dependencias y validación de contratos.
- SQLAlchemy 2 síncrono con PyMySQL para acceso a MySQL 8.
- Alembic para versionar el esquema; no crear tablas al iniciar la API.
- `pydantic-settings` para leer configuración desde variables de entorno y `.env` local.
- `pwdlib[argon2]` para hash Argon2id y PyJWT para tokens.
- pytest y HTTPX para pruebas backend; MySQL real se habilita solo para las pruebas que lo requieren.
- Docker Compose para ejecutar MySQL local; Uvicorn sirve la aplicación durante desarrollo.

## Organización del código
- `backend/app/main.py`: identidad, autenticación y endpoints base M01.
- `backend/app/management.py` y `role_service.py`: roles y administración del taller.
- `backend/app/m02.py`, `vehicle_cases.py` y módulos relacionados: clientes, vehículos e historial.
- `backend/app/models.py`: modelos declarativos compartidos.
- `backend/app/database.py` y `config.py`: conexión, ciclo de vida de sesión y configuración.
- `backend/alembic/versions/`: migraciones revisadas y ordenadas.
- `backend/tests/`: pruebas unitarias, API, integración y escenarios de carga.

## Convenciones de implementación
- Mantener el acceso a MySQL en FastAPI; la SPA nunca se conecta directamente a la base.
- Usar sesiones por solicitud, transacciones explícitas y rollback ante errores.
- Autorizar cada endpoint en backend y filtrar por el taller de la identidad autenticada.
- Mantener secretos en `backend/.env` local, excluido de Git; compartir solo nombres y ejemplos seguros mediante `.env.example`.
- Usar las skills Python/FastAPI, MySQL/Alembic, seguridad multi-taller y testing para reglas detalladas.
