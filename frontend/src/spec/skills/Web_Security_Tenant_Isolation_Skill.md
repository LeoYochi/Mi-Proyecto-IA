---
name: web-security-tenant-isolation
description: Controles de autenticación, autorización, aislamiento por taller, datos personales y archivos para M01/M02.
version: 1.0.0
type: skill
project: Sistema de gestión de talleres mecánicos
phase: 1
modules: [M01, M02]
stack: [FastAPI, Vue 3, JWT, Argon2id, MySQL 8]
used_by: [orquestador]
language: es
---

# Web_Security_Tenant_Isolation_Skill.md

## Objetivo
Aplicar controles de seguridad de extremo a extremo, con autorización efectiva en el servidor y aislamiento de los datos de cada taller.

## Identidad y contraseñas
- Verificar usuario activo, expiración y firma del access token en cada solicitud protegida; no confiar en el rol declarado por el cliente.
- Mantener access tokens breves y refresh tokens aleatorios, rotatorios, revocables y almacenados como hash cuando así lo establece M01.
- Usar cookie `HttpOnly`, `Secure` en HTTPS y `SameSite` apropiado para refresh; proteger operaciones con cookie mediante CSRF y validación de Origin.
- Aplicar la política central de `config/password-policy.json` en backend y frontend. Validar antes del hash y usar Argon2id a través de la implementación existente.
- No registrar contraseñas, tokens, cookies, códigos de recuperación ni cuerpos sensibles.

## Autorización y alcance
- Centralizar dependencias para identidad, roles y permisos. Denegar por defecto y permitir solo acciones expresamente autorizadas.
- El router SPA puede ocultar o redirigir pantallas, pero FastAPI vuelve a autorizar cada endpoint y cada objeto.
- Derivar taller y actor de la sesión autenticada; no permitir que un identificador recibido por el cliente cambie el alcance.
- Aplicar aislamiento en cada consulta por ID, lista, relación, archivo y acción de estado. No revelar si un registro ajeno existe.
- Proteger operaciones sensibles contra cambios concurrentes y preservar la regla de no desactivar al último administrador activo.

## Validación, errores y auditoría
- Validar forma y límites con Pydantic y validar invariantes de negocio en el backend.
- Normalizar antes de comparar identificadores de negocio (por ejemplo, RFC, VIN y placas) y respaldar unicidad con constraints.
- Devolver códigos HTTP apropiados y mensajes utilizables sin SQL, rutas locales, trazas ni datos de otros talleres.
- Registrar actor, taller, acción, entidad y resultado necesario para auditoría. Registrar rechazos sin guardar secretos ni payloads completos.

## Archivos
- Aplicar allowlist de extensión/tipo, tamaño máximo y comprobación real del contenido; no confiar solo en `Content-Type` del navegador.
- Generar nombres aleatorios en servidor, almacenar fuera de rutas públicas y guardar en BD únicamente la ruta/clave controlada por el servicio.
- Autorizar cada lectura de foto. Evitar traversal, ejecución de archivos y exposición de rutas físicas.
- Reutilizar el servicio de archivos existente y limpiar archivos temporales ante fallo.

## Configuración y revisión
- Guardar secretos solo en `.env` local/secret manager, nunca en Git ni logs. Mantener `.env.example` con valores no funcionales.
- Restringir CORS a orígenes explícitos; no usar wildcard junto con credenciales.
- En producción, TLS, cookies seguras, privilegios mínimos de DB y mensajes de error genéricos.
- Al revisar un cambio, seguir el dato desde la UI hasta DB y de vuelta, comprobando autenticación, autorización, alcance del taller, validación, auditoría y error.

## Checklist
- [ ] El servidor autentica y autoriza cada acción.
- [ ] Todas las lecturas/escrituras respetan el taller autenticado.
- [ ] Secretos y tokens no se exponen ni registran.
- [ ] CSRF, CORS, archivos y auditoría conservan las reglas M01/M02.
- [ ] Errores no filtran información interna o de otro taller.
