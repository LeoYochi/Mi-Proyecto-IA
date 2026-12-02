---
name: frontend-vue-vuetify-guide
description: Convenciones de implementación para la SPA Vue 3 y Vuetify 3 del sistema de talleres.
version: 1.1.0
type: development-guide
project: Sistema de gestión de talleres mecánicos
phase: 1
stack: [Vue 3, Vue Router 4, Vuetify 3, Vite, JavaScript, Fetch API]
language: es
---

# Guía de desarrollo frontend

## Contexto
- La SPA está en `frontend/`; las vistas están en `frontend/src/views/` y las rutas en `frontend/src/router.js`.
- La aplicación usa Vue 3 Composition API con `<script setup>`, JavaScript ES modules y Vuetify 3.
- La API se consume con Fetch mediante `frontend/src/api.js`; Vite reenvía `/api` al backend local.
- La política de contraseña compartida está en `config/password-policy.json` y se importa desde `frontend/src/passwordPolicy.js`.

## Componentes y presentación
- Usa componentes Vuetify 3 para controles, formularios, navegación, tablas, diálogos y mensajes.
- Mantén las vistas enfocadas en la interacción de una pantalla; extrae lógica reutilizable a módulos o composables cuando exista repetición real.
- Usa PascalCase para componentes Vue y camelCase para variables y funciones. Conserva la indentación de dos espacios y el estilo de comillas del archivo que se edita.
- Mantén textos visibles en español, etiquetas asociadas a controles, foco visible y estados de carga, vacío y error.
- Reutiliza el tema, los defaults y los componentes ya registrados en `frontend/src/main.js`.
- No añadas Pinia, TypeScript u otra dependencia por preferencia: el proyecto no los usa actualmente. Propón la migración solo si el alcance la requiere.

## Estado, rutas y API
- Mantén estado local cerca de la vista. Usa el estado compartido de `api.js` para autenticación; evita duplicar fuentes de verdad.
- Declara rutas y metadatos de acceso en `router.js`. El guard de Vue mejora la navegación, pero nunca reemplaza autorización del backend.
- Para operaciones HTTP usa `api()` de `api.js`; conserva `credentials`, CSRF, renovación de sesión, encabezado de autorización y manejo de errores existentes.
- No guardes tokens de sesión en `localStorage` ni construyas URLs de API diferentes a `/api` sin cambiar el proxy y la configuración del backend.
- Valida en formularios para orientar al usuario y muestra errores de servidor; la validación del frontend no sustituye a Pydantic.
- Usa `FormData` para cargas de archivos y deja que Fetch establezca el `Content-Type` multipart.

## Pruebas y cambios
- Las pruebas de interfaz están en `frontend/tests/*.spec.js` y usan Playwright.
- Añade o actualiza pruebas cuando el alcance pida verificar comportamiento; prioriza navegación por rol, errores de API, formularios y regresiones visibles.
- Comprueba rutas relativas de imports, navegación y build de Vite al validar cambios frontend.
- No introduzcas estilos o controles ajenos a Vuetify para una interfaz que debe mantener el sistema visual actual.
