---
name: mysql-sqlalchemy-alembic-best-practices
description: Buenas prácticas de esquema, consultas y migraciones para MySQL 8 y SQLAlchemy 2 del sistema de talleres.
version: 1.0.0
type: skill
project: Sistema de gestión de talleres mecánicos
phase: 1
modules: [M01, M02]
stack: [MySQL 8, SQLAlchemy 2, PyMySQL, Alembic, pydantic-settings]
used_by: [orquestador]
language: es
---

# MySQL_SQLAlchemy_Alembic_Best_Practices_Skill.md

## Objetivo
Mantener datos íntegros y consultas seguras, previsibles y migrables en la base MySQL de la aplicación.

## Conexión y sesiones
- Seguir la conexión síncrona SQLAlchemy 2 con PyMySQL ya utilizada; no mezclarla con `AsyncSession` sin una migración técnica explícita.
- Leer conexión y secretos desde `pydantic-settings`; crear la URL con `URL.create` para manejar contraseñas con caracteres reservados.
- Obtener una sesión por solicitud mediante la dependencia central y cerrarla siempre. Hacer commit explícito de las operaciones exitosas y rollback ante errores.
- Mantener `pool_pre_ping` y límites de conexión configurados; no habilitar logging de SQL con valores sensibles en producción.

## Esquema y migraciones
- Declarar modelos con SQLAlchemy 2 (`Mapped`, `mapped_column`) y tipos/constraints coherentes con MySQL 8.
- Gestionar todos los cambios de esquema con Alembic; nunca ejecutar `metadata.create_all()` al arrancar la aplicación.
- Crear migraciones pequeñas, revisables y con `upgrade()`/`downgrade()` consistentes. Revisar SQL generado, orden de claves foráneas, índices, restricciones y compatibilidad con datos existentes.
- Añadir índices para filtros y joins frecuentes; evitar índices redundantes. Aplicar unicidad en base además de comprobar duplicados en la capa de servicio.
- Usar InnoDB y `utf8mb4`. Definir convenciones explícitas de nombres de restricciones para facilitar upgrades y rollbacks.
- No editar migraciones que ya se aplicaron en ambientes compartidos; crear una nueva revisión correctiva.

## Consultas y transacciones
- Consultar solo columnas necesarias y paginar listados. Evitar traer colecciones completas o provocar N+1.
- Usar expresiones SQLAlchemy parametrizadas; no interpolar entrada del usuario en SQL.
- Agrupar escrituras relacionadas en una transacción. Ante unicidad concurrente, tratar el error de constraint como conflicto de dominio.
- Usar bloqueos/aislamiento solo cuando la invariante lo requiera; mantener transacciones breves.
- No borrar registros que deban conservar historia o auditoría; aplicar estados y fechas de cierre según el dominio.

## Aislamiento por taller
- Obtener `workshop_id` de la identidad autenticada, nunca confiar en un taller recibido en el body/query para autorizar.
- Aplicar el filtro de taller a cada lectura y escritura, también en endpoints por ID y consultas de relaciones.
- Para relaciones entre entidades del mismo taller, preferir claves foráneas compuestas o validaciones de dominio respaldadas por constraints.
- Probar explícitamente que un usuario de un taller no lee ni modifica datos de otro.

## Verificación
- Revisar `alembic upgrade head` desde una base limpia y migraciones desde la revisión anterior soportada.
- Contrastar modelos, migraciones y constraints; incorporar pruebas de integración de MySQL cuando el cambio afecte semántica específica del motor.
- Medir consultas costosas con `EXPLAIN` antes de añadir optimizaciones especulativas.

## Checklist
- [ ] Sesiones cerradas y transacciones con commit/rollback explícitos.
- [ ] Toda consulta queda acotada al taller autenticado.
- [ ] Integridad y unicidad protegidas por constraints.
- [ ] Migración revisada, ordenada y compatible con datos existentes.
- [ ] Consultas paginadas e índices justificados.
