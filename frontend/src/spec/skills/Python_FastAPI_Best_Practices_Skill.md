---
name: python-fastapi-best-practices
description: Buenas prácticas de Python y FastAPI para los endpoints, servicios, esquemas y tareas del backend del sistema de talleres.
version: 1.1.0
type: skill
project: Sistema de gestión de talleres mecánicos
phase: 1
modules: [M01, M02]
stack: [Python, FastAPI, Pydantic, SQLAlchemy 2, PyMySQL, Alembic]
used_by: [orquestador]
language: es
---

# Python_FastAPI_Best_Practices_Skill.md

## Objetivo
Implementar APIs claras, validadas y seguras que respeten los contratos y la arquitectura real del backend.

## Contexto y estructura actual
- La API es el único acceso del frontend a MySQL; el backend vive en `backend/app/`.
- La aplicación usa módulos por área (`main.py`, `management.py`, `m02.py`), modelos SQLAlchemy compartidos, servicios/casos de uso y dependencias reutilizables.
- Conservar esa estructura. No crear capas, paquetes ni patrones ceremoniales si el cambio cabe con claridad en los módulos existentes.
- Los endpoints usan SQLAlchemy síncrono con PyMySQL. No introducir `async def` con consultas bloqueantes ni mezclar sesiones async.

## API y contratos
- Mantener handlers pequeños: parsear la petición, llamar la regla/caso de uso y devolver un esquema/respuesta explícita.
- Definir esquemas Pydantic de entrada y salida; aplicar validación de formato, longitud, normalización y reglas de dominio en el backend.
- Usar dependencias FastAPI (`Depends`) para sesión, usuario autenticado y controles reutilizables.
- Usar códigos HTTP consistentes: 401 sin identidad válida, 403 sin permiso/alcance, 404 para recursos no visibles, 409 por conflicto de unicidad y 422 para entrada inválida.
- No devolver entidades ORM completas ni detalles internos de excepciones.

## Dominio y concurrencia
- Derivar actor y taller del usuario autenticado. No aceptar `workshop_id` del cliente como fuente de autorización.
- Mantener permisos por rol en backend; la visibilidad de botones en Vue no es control de seguridad.
- Implementar casos de uso con reglas atómicas y transacciones explícitas. Capturar violaciones de constraints y traducirlas a errores de dominio sin perder rollback.
- Conservar auditoría y estados históricos según el dominio; no usar borrado físico donde se requiera historial.
- Mantener validaciones reutilizables en módulos comunes solo cuando evite inconsistencias entre endpoints.

## Configuración y errores
- Leer configuración con `pydantic-settings`; secretos como `SecretStr` y `.env` local nunca se versiona.
- Mantener respuestas de error estables y entendibles; no exponer trazas, SQL, tokens, credenciales ni detalles de otros talleres.
- Registrar información estructurada suficiente para diagnóstico, evitando datos sensibles. Los eventos de negocio van a la tabla de auditoría.
- No usar `except Exception` para ocultar errores; rollback y relanzar errores inesperados al manejador seguro.

## Calidad
- Usar type hints en funciones públicas y módulos nuevos; preferir nombres claros y funciones pequeñas.
- Mantener dependencias inyectadas y sesiones de vida acotada por solicitud.
- No añadir dependencia, arquitectura async o abstracciones sin necesidad y sin compatibilidad con la implementación vigente.
- Consultar la skill MySQL/Alembic para persistencia, la skill de seguridad para identidad/tenant y la skill de pruebas para validación por capas.

## Checklist
- [ ] Validación y serialización explícitas con Pydantic.
- [ ] Identidad, permisos y taller se obtienen del servidor.
- [ ] Escrituras tienen límites transaccionales claros y auditoría adecuada.
- [ ] Errores no filtran detalles internos.
- [ ] El cambio coincide con la estructura síncrona existente.
