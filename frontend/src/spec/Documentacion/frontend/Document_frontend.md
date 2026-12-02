---
name: frontend-tooling
description: Herramientas y convenciones técnicas actualmente utilizadas por la SPA.
version: 1.0.0
language: es
---

# Documentación de herramientas frontend

## Herramientas en uso
- Vue 3 y Vue Router 4 para la SPA y navegación cliente.
- Vuetify 3 y Material Design Icons para la interfaz.
- JavaScript ES modules con Composition API y `<script setup>`.
- Vite para desarrollo, proxy de `/api` y build de producción.
- Fetch nativo, centralizado en `frontend/src/api.js`, para consumir FastAPI.
- Playwright para pruebas de extremo a extremo.

## Organización del código
- `frontend/src/views/`: pantallas de identidad, administración, clientes y vehículos.
- `frontend/src/router.js`: rutas, títulos y guards de navegación.
- `frontend/src/api.js`: sesión en memoria, renovación, CSRF y errores de API.
- `frontend/src/main.js`: montaje Vue, componentes/directivas Vuetify y tema.
- `frontend/src/passwordPolicy.js`: lector de la política compartida desde `config/password-policy.json`.
- `frontend/tests/`: escenarios Playwright por funcionalidad.

## Convenciones
- Usar componentes Vuetify y mantener el tema definido en `main.js`.
- Mantener el estado de autenticación en el cliente existente; no guardar tokens en `localStorage`.
- Mostrar errores, carga, resultados vacíos y confirmaciones con mensajes claros y accesibles.
- Los guards de Vue mejoran la navegación; el backend debe repetir autenticación y autorización.
- TypeScript y Pinia no están instalados actualmente; no asumirlos en nuevos cambios sin alcance de migración.
- Para reglas completas, consultar `frontend.md` y la skill Vue 3/Vuetify 3.
