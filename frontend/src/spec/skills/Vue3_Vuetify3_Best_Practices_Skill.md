---
name: vue3-vuetify3-best-practices
description: Buenas prácticas para vistas, navegación, formularios y consumo seguro de API en la SPA de talleres.
version: 1.0.0
type: skill
project: Sistema de gestión de talleres mecánicos
phase: 1
modules: [M01, M02]
stack: [Vue 3, Vue Router 4, Vuetify 3, Vite, JavaScript, Fetch API]
used_by: [orquestador]
language: es
---

# Vue3_Vuetify3_Best_Practices_Skill.md

## Objetivo
Producir pantallas accesibles, consistentes y mantenibles con la SPA existente, respetando su stack y contratos con FastAPI.

## Principios
- Mantener responsabilidad clara por vista y componente; extraer abstracciones solo cuando eviten duplicación o complejidad real.
- Seguir Vue 3 Composition API y `<script setup>` como usa el proyecto.
- Usar Vuetify 3 para los elementos de interfaz e integrar con tema y defaults existentes.
- Mantener JavaScript ES modules. No convertir archivos a TypeScript ni agregar Pinia, Axios u otras dependencias sin requerimiento explícito.
- Evitar estados duplicados; usar estado local o el estado compartido existente en `src/api.js`.

## Rutas y autorización
- Registrar las rutas SPA y metadatos de acceso en `src/router.js`.
- Usar guards únicamente para dirigir la experiencia del usuario. FastAPI debe autenticar y autorizar cada operación protegida.
- No inferir permisos solo por ocultar botones. Ocultar acciones no permitidas mejora la UI; el servidor sigue siendo la autoridad.
- Al recibir 401, 403 o 422, conservar el manejo central del cliente API y presentar un mensaje útil sin filtrar detalles internos.

## Consumo de API y sesión
- Usar `api()` de `src/api.js`; no hacer llamadas Fetch paralelas con reglas distintas ni persistir tokens en `localStorage`.
- Mantener el contrato actual: prefijo `/api`, credenciales incluidas, token de acceso en memoria, refresh en cookie HttpOnly y encabezado CSRF para operaciones que lo requieren.
- Para multipart usar `FormData` y no fijar manualmente su `Content-Type`.
- Modelar estados de carga, éxito, error y ausencia de resultados. Evitar dobles envíos mientras una operación está en curso.

## Formularios y accesibilidad
- Proporcionar reglas client-side claras, pero repetir validaciones de negocio y seguridad en Pydantic/backend.
- Reutilizar `src/passwordPolicy.js`; no replicar límites de contraseña en componentes.
- Usar etiquetas, mensajes asociados al campo, navegación por teclado, foco visible y texto de error comprensible.
- En imágenes, mostrar vista previa cuando corresponda y respetar los tipos, tamaño máximo y permisos definidos por backend.
- Evitar interpolar HTML no confiable. Renderizar contenido como texto y no aceptar URLs de archivo arbitrarias.

## Rendimiento y mantenimiento
- Cargar componentes/rutas de forma diferida cuando sea útil y sin complicar una pantalla pequeña.
- Preferir `computed` para valores derivados; usar `watch` cuando haya un efecto externo concreto.
- No añadir optimizaciones como `v-memo`, `markRaw` o estado global sin medición o necesidad demostrable.
- Seguir nombres PascalCase para vistas/componentes y camelCase para funciones/variables.

## Verificación
- Actualizar pruebas Playwright existentes en `frontend/tests/` cuando el cambio altere el flujo de usuario.
- Comprobar permisos visibles, respuesta a errores del servidor, formularios y navegación.
- Ejecutar `npm run build` cuando se solicite validar o cuando sea parte de la entrega acordada.

## Checklist
- [ ] Vue 3 y Vuetify 3 siguen los patrones del repositorio.
- [ ] El cliente HTTP centralizado y la política de sesión se conservan.
- [ ] Los permisos también se imponen en FastAPI.
- [ ] Formularios accesibles y validación backend autoritativa.
- [ ] Sin dependencias nuevas no solicitadas.
