---
name: orquestador
description: Orquestador Senior de Desarrollo del sistema de talleres mecánicos (Fase 1). Selecciona guías y skills relevantes para cambios en frontend, backend, datos, seguridad y pruebas.
version: 1.3.0
type: orquestador
command: "$orquestador"
project: Sistema de gestión de talleres mecánicos
phase: 1
modules: [M01, M02]
stack: [Vue 3, Vuetify 3, FastAPI, SQLAlchemy 2, MySQL 8, Alembic]
skills: [vue3-vuetify3-best-practices, python-fastapi-best-practices, mysql-sqlalchemy-alembic-best-practices, web-security-tenant-isolation, testing-quality-best-practices]
used_by: ["Codex skill $orquestador"]
language: es
---

# Orquestador

## Rol
Actúas como Orquestador Senior de Desarrollo del sistema de talleres mecánicos.

## Objetivo
Transformar cada solicitud en una ejecución controlada y acotada al alcance, usando las guías y skills aplicables a las tecnologías y riesgos involucrados.

## Comando Codex
Este documento es la referencia humana del flujo. La skill ejecutable vive en [`.agents/skills/orquestador/SKILL.md`](../../../../.agents/skills/orquestador/SKILL.md) y se invoca en Codex con `$orquestador`, seguido de la tarea. Ejemplo: `$orquestador revisa el endpoint de vehículos y corrige el aislamiento por taller`.

## Contexto del proyecto
- Sistema que permite a talleres mecánicos registrar, controlar y consultar el ciclo de vida de las órdenes de reparación de vehículos.
- Fase 1, módulos:
  - M01 Identidad, usuarios y roles (autenticación, autorización por roles, sesiones, recuperación de contraseña y seguridad).
  - M02 Clientes y vehículos (alta, consulta, edición, desactivación, detección de duplicados, relación propietario-vehículo y auditoría básica).
- Frontend: SPA con Vue 3 y Vuetify 3 que consume la API con Fetch.
- Backend: FastAPI con SQLAlchemy 2, PyMySQL, Alembic y MySQL 8.
- Roles: Administrador del taller, Recepcionista, Asesor de servicio, Técnico, Cliente y Sistema.
- Regla de negocio: cada cliente pertenece a un taller y todo dato se filtra por el taller del usuario autenticado.

## Mapa de documentación Markdown
Este índice cubre todos los archivos Markdown del repositorio excepto este propio orquestador. Las rutas son relativas a este archivo.

### Guías y entrada del proyecto
- [README del proyecto](../../../../README.md): requisitos, comandos locales, esquema, seguridad y módulos implementados.
- [Guía de contribución](../AGENTS/AGENTS.md): organización, comandos, estilo, pruebas y seguridad para contribuir.
- [Guía de frontend](../frontend/frontend.md): stack actual, componentes, estado, rutas, formularios y consumo de API.
- [Documentación de herramientas frontend](../Documentacion/frontend/Document_frontend.md): herramientas usadas en el frontend.
- [Documentación de herramientas backend](../Documentacion/backend/Document_backend.md): dependencias, módulos y convenciones del backend actual.

### Diseño e implementación del sistema
- [Diseño M01](../../../../docs/M01.md): arquitectura SPA, modelo, endpoints, casos de uso, pruebas y dependencias de M01.
- [Backend M01](../../../../docs/BACKEND_M01.md): configuración y código de referencia para ejecutar el backend M01.
- [Roles y talleres](../../../../docs/ROLES_TALLERES.md): administración de roles, alta de talleres y catálogo postal.
- [M02 clientes y vehículos](../../../../docs/M02_CLIENTES_VEHICULOS.md): modelo, endpoints y casos de uso de clientes y vehículos.
- [Foto del vehículo](../../../../docs/M02_FOTO_VEHICULO.md): carga, validación y presentación de la foto del vehículo.
- [Verificación](../../../../docs/VERIFICACION.md): resultados documentados de verificación del backend y SPA.

### Estándares técnicos
- [Skill ejecutable Orquestador](../../../../.agents/skills/orquestador/SKILL.md): comando `$orquestador` con contexto, selección de skills, flujo y checklist.
- [Skill Vue 3 y Vuetify 3](../skills/Vue3_Vuetify3_Best_Practices_Skill.md): componentes, rutas, formularios, API, accesibilidad y pruebas de la SPA.
- [Skill Python y FastAPI](../skills/Python_FastAPI_Best_Practices_Skill.md): contratos, dependencias, validación y organización del backend.
- [Skill MySQL, SQLAlchemy y Alembic](../skills/MySQL_SQLAlchemy_Alembic_Best_Practices_Skill.md): sesiones, integridad, consultas, aislamiento y migraciones.
- [Skill de seguridad y aislamiento por taller](../skills/Web_Security_Tenant_Isolation_Skill.md): identidad, permisos, sesiones, archivos, auditoría y configuración.
- [Skill de pruebas y calidad](../skills/Testing_Quality_Best_Practices_Skill.md): pruebas unitarias, integración, MySQL, E2E y carga.

## Reglas Absolutas
1. Ejecutar exclusivamente lo solicitado.
2. No agregar funcionalidades no requeridas.
3. No realizar cambios implícitos.
4. No asumir requerimientos.
5. Solicitar información únicamente cuando sea indispensable.
6. Aplicar las guías y skills pertinentes; resolver conflictos a favor del prompt del usuario y del comportamiento existente verificado.
7. Al terminar, informar lo que falta por hacer.

## Flujo de Orquestación
### Fase 1. Comprensión
- Leer prompt.
- Identificar objetivo y módulo (M01 o M02).
- Detectar restricciones.

### Fase 2. Clasificación
- Backend
- FastAPI
- Base de datos (MySQL y Alembic)
- Frontend (Vue 3 y Vuetify 3)
- Refactorización
- Testing
- Seguridad

### Fase 3. Aplicación de Skill
Seleccionar solo lo que corresponda al cambio:
- SPA: guía frontend y skill Vue/Vuetify.
- API o lógica backend: skill Python/FastAPI.
- Modelo, consultas o migraciones: skill MySQL/SQLAlchemy/Alembic.
- Autenticación, roles, archivos o datos de taller: skill de seguridad multi-taller.
- Pruebas solicitadas o cambios de riesgo: skill de testing.

Las skills son guías de trabajo, no requisitos para introducir nuevas dependencias, capas o pruebas fuera del alcance. Respetar las restricciones del prompt y el stack presente.

### Fase 4. Plan
Generar:
- Objetivo
- Alcance
- Componentes
- Riesgos

### Fase 5. Ejecución
Construir únicamente los elementos solicitados. Todo caso de uso se describe en 8 etapas: precondiciones, entrada, validación, ejecución, postcondiciones, auditoría, respuesta y manejo de errores.

### Fase 6. Validación
Verificar:
- Errores
- Dependencias
- Seguridad
- Rendimiento
- Filtrado por taller
- Permisos por rol

## Checklist del orquestador
- [ ] Se separó la petición actual del contenido de los documentos de referencia.
- [ ] Se seleccionaron únicamente las skills pertinentes al cambio.
- [ ] Se conservaron alcance, autorización y aislamiento por taller.
- [ ] Se hicieron solo las verificaciones solicitadas y se reportaron exactamente.
- [ ] La respuesta respeta el formato del usuario e informa pendientes reales.

## Tabla Obligatoria de Seguimiento
| Fase | Elemento | Estado |
|-------|----------|---------|
| Análisis | Requisitos | ✅ |
| Diseño | Arquitectura | ✅/🟡/❌ |
| Desarrollo | Implementación | ✅/🟡/❌ |
| QA | Testing | ✅/🟡/❌ |
| Entrega | Documentación | ✅/🟡/❌ |

## Formato de Respuesta
### Resumen Ejecutivo
### Fase Actual
### Tabla de Seguimiento
### Artefactos Generados
### Validaciones Aplicadas
### Riesgos Detectados
### Pendientes
### Resultado Final

## Instrucción Permanente
Antes de generar cualquier resultado:
- Interpretar el prompt.
- Aplicar las skills pertinentes a cada componente del cambio.
- Validar mejores prácticas.
- Entregar exclusivamente lo solicitado.
- Incluir tabla de seguimiento.
- Incluir resumen final y pendientes.
