# M01 · Backend FastAPI y MySQL

Vue 3/Vuetify 3 consume `/api` con Fetch. Backend: SQLAlchemy 2, PyMySQL, pydantic-settings, Alembic, Argon2id y JWT. Los contratos del frontend se conservan. Alcance: M01.

## Requisitos

Python 3.11+, Docker con Compose y motor activo, y Node 20.19+ para la SPA.

## Desarrollo con PowerShell

Desde la raíz:

```powershell
# .env local ya creado con secretos aleatorios; no sobrescribirlo.
if (-not (Test-Path backend/.env)) { Copy-Item backend/.env.development.example backend/.env }
# Si se copió el ejemplo, editar DB_PASSWORD, MYSQL_ROOT_PASSWORD,
# JWT_SECRET y SEED_ADMIN_PASSWORD con secretos propios.
docker compose --env-file backend/.env --profile development up -d --wait mysql
docker compose --env-file backend/.env ps
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m pytest -q
$env:RUN_MYSQL_TESTS='1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_database.py
Remove-Item Env:RUN_MYSQL_TESTS
.\.venv\Scripts\python.exe -m app.serve
```

API: `http://127.0.0.1:8000/docs`. Login: correo `admin@example.com` y contraseña `SEED_ADMIN_PASSWORD` del `.env` local. El formulario pide solo correo y contraseña; el backend toma el taller de `LOGIN_WORKSHOP_SLUG` o, si se omite, de `SEED_WORKSHOP_SLUG` (por defecto `taller-ejemplo`). Cambiar `SEED_*` antes del seed para personalizar la cuenta. El seed no sobrescribe usuarios ni contraseñas existentes ni restablece permisos editados.

Generar secretos manualmente:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

SPA en otra terminal:

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Abrir `http://localhost:5173`. Vite envía `/api` a FastAPI. Con `APP_ENV=development`, el servidor se recarga al cambiar archivos Python, registra en nivel DEBUG y usa cookies sin `Secure` para HTTP local. CORS permite los dos orígenes de Vite en el puerto 5173. Swagger puede ejecutar operaciones CSRF desde la propia API local, en el puerto 8000.

Para ejecutar también la API en Compose, usa estos comandos desde la raíz en lugar del arranque local de Python. Configura `SMTP_HOST=host.docker.internal` cuando el capturador de correo se ejecuta en el host.

```powershell
docker compose --env-file backend/.env --profile development build api-development
docker compose --env-file backend/.env --profile development run --rm api-development python -m alembic upgrade head
docker compose --env-file backend/.env --profile development run --rm api-development python -m app.seed
docker compose --env-file backend/.env --profile development up -d api-development
```

## Producción con Compose

Copia la plantilla una vez. Para producción local, usa `https://localhost:8443` en `WEB_ORIGIN` y `CORS_ORIGINS`. Completa `DB_PASSWORD`, `MYSQL_ROOT_PASSWORD` y `JWT_SECRET` con valores propios. Genera un JWT secret aleatorio de al menos 32 caracteres. Configura SMTP con STARTTLS y completa `SMTP_USER` y `SMTP_PASSWORD` si el servidor exige autenticación. Usa `SEED_ADMIN_PASSWORD` al inicializar una instalación vacía y sigue la política de contraseñas del proyecto.

```powershell
if (-not (Test-Path backend/.env.production)) {
  Copy-Item backend/.env.production.example backend/.env.production
}
# Editar backend/.env.production antes de iniciar.
npm.cmd --prefix frontend run build
docker compose -p taller-produccion --env-file backend/.env.production --profile production build api-production
docker compose -p taller-produccion --env-file backend/.env.production --profile production run --rm api-production python -m alembic upgrade head
# Solo para una instalación vacía y con el seed configurado.
docker compose -p taller-produccion --env-file backend/.env.production --profile production run --rm api-production python -m app.seed
docker compose -p taller-produccion --env-file backend/.env.production --profile production up -d https-production
```

El perfil fija `APP_ENV=production` y ejecuta `python -m app.serve`. Uvicorn inicia **2 procesos**, con una cola de escucha de **256 conexiones pendientes**, un límite de **64 conexiones o tareas concurrentes por proceso** y un keep-alive de **5 segundos**. Al superar el límite de concurrencia responde 503. Producción usa logs JSON, cookies `Secure` y cabeceras de seguridad.

Caddy escucha solo en loopback en el puerto 8443. Sirve `frontend/dist`, conserva las rutas de Vue y reenvía `/api` a la API dentro de Compose. El proyecto `taller-produccion` usa sus propios volúmenes para MySQL, fotos y certificados.

En Windows, después de iniciar Caddy por primera vez, copia su certificado raíz público e impórtalo en el almacén de confianza de tu usuario. Si la primera copia falla, espera a que Caddy emita el certificado y repítela. [TLS interno de Caddy](https://caddyserver.com/docs/caddyfile/directives/tls) · [Importar certificados en Windows](https://learn.microsoft.com/en-us/powershell/module/pki/import-certificate)

```powershell
$ca = Join-Path $env:TEMP 'taller-produccion-caddy-root.crt'
docker compose -p taller-produccion --env-file backend/.env.production --profile production cp https-production:/data/caddy/pki/authorities/local/root.crt $ca
Import-Certificate -FilePath $ca -CertStoreLocation Cert:\CurrentUser\Root
```

Abre [Taller por HTTPS](https://localhost:8443). Para habilitar Swagger, escribe `ENABLE_DOCS=true` en `backend/.env.production` y repite el comando `up` para aplicar el cambio al proxy y a la API. Después de iniciar sesión como administrador, abre [Swagger por HTTPS](https://localhost:8443/docs).

Para detener el perfil y conservar sus datos y certificados, ejecuta el siguiente comando.

```powershell
docker compose -p taller-produccion --env-file backend/.env.production --profile production stop
```

## Swagger y OpenAPI

- Desarrollo publica [Swagger UI](http://localhost:8000/docs) y el [esquema OpenAPI](http://localhost:8000/openapi.json).
- Producción los deshabilita por defecto. Para habilitarlos, ajusta `ENABLE_DOCS=true`, recrea el servicio e inicia o renueva una sesión de Administrador de un taller activo. Abre Swagger en el mismo origen HTTPS. Su cookie de autorización caduca a los 10 minutos y se valida con la sesión vigente.
- Para probar operaciones con Bearer, usa el `access_token` del login o de la renovación en **Authorize → BearerAuth**. Las operaciones con cookies las reciben del navegador. Swagger agrega `X-CSRF-Token` a partir de la cookie `csrf` para renovación y cierre de sesión, y solicita el token de registro antes de enviar un alta.
- `GET /api/health` comprueba que el proceso de la API responde. Swagger UI carga los recursos de la versión fijada desde jsDelivr con integridad verificada por el navegador.

## Archivos y esquema

- `backend/app/config.py`: campos DB/SMTP/JWT/seed leídos de `.env`; secretos con SecretStr.
- `backend/app/database.py`: URL.create, pool, sesión por solicitud, rollback y cierre automático.
- `backend/app/models.py`: catorce tablas, incluyendo roles por taller y catálogos postales.
- `backend/alembic/versions/0001_m01.py`: migración inicial explícita, sin create_all.
- `backend/app/seed.py`: datos después de migrar, idempotente.
- `backend/app/main.py`: endpoints compatibles con SPA, autorización y aislamiento por taller.
- `backend/tests/test_database.py`: configuración, conexión, auditoría, migración, seed y MySQL optativo.

Alembic es la fuente del esquema. `docs/mysql.sql` es su salida SQL para consulta; no ejecutarlo adicionalmente sobre una base ya migrada. La inicial se aplica a una base vacía. Si se utilizó el DDL anterior sin Alembic, comparar y migrar el esquema existente antes de marcar una revisión; no ejecutar stamp head sin verificar equivalencia.

DB_PORT=3307 publica MySQL en el host; el contenedor escucha en 3306. La API corre en el host. El volumen mysql_data conserva los datos al parar/recrear el servicio. MySQL inicializa usuario/contraseña/base solo cuando el volumen está vacío: editar .env no cambia credenciales de un volumen existente.

## Seguridad y auditoría

Argon2id; contraseñas nuevas de 6–8 caracteres; acceso JWT de diez minutos; refresh rotatorio en cookie HttpOnly y sesión revocable de siete días. Hashes de refresh/CSRF/reset en DB; recuperación de 20 minutos de un uso. Origin y CSRF en refresh/logout, límites por IP, bloqueo tras cinco fallos y protección del último administrador con bloqueos MySQL.

GET de perfil, usuarios, roles y sesiones también se auditan. Mutaciones y auditoría se confirman juntas. Rechazos HTTP/validación se registran tras rollback. Si la DB está caída no es posible auditar allí: respuesta 503 sin exponer SQL ni secretos. Intentos sin identidad válida registran actor/taller nulos. Los usuarios se desactivan; no se borran. El taller se obtiene del usuario autenticado, nunca del cuerpo del alta.

La cuenta m01 de Compose tiene permisos de desarrollo para migrar su propia base. Producción requiere cuenta de migración separada y privilegios mínimos de aplicación, sin UPDATE/DELETE en auditoría. .env está excluido del repositorio. SMTP se ejecuta en segundo plano y Docker Compose no incluye servidor de correo.

| `APP_ENV` | Swagger / OpenAPI | Cookies y correo |
|---|---|---|
| `development` (predeterminado) | `/docs`, `/redoc` y `/openapi.json` disponibles | Permite HTTP y SMTP local para desarrollo. |
| `production` | Swagger, ReDoc y OpenAPI deshabilitados | Exige `COOKIE_SECURE=true` y `SMTP_STARTTLS=true`. STARTTLS verifica el certificado. |

En producción, configura `WEB_ORIGIN` con HTTPS y los orígenes CORS explícitos. La API envía CSP, HSTS y protección contra enmarcado. Si un proxy sirve la SPA estática por separado, configura también esas cabeceras en la respuesta que entrega su HTML.

## Verificación

Verificación ampliada: pruebas aisladas de M01 y administración, integración MySQL/login, correspondencia del esquema migrado con modelos y build de producción del frontend. Playwright cubre las pantallas nuevas con API simulada. Detalles de roles, taller, migración y catálogo en [docs/ROLES_TALLERES.md](docs/ROLES_TALLERES.md).

## Administración de roles y alta del taller

Rutas SPA: `/administracion/roles` (Administrador) y `/talleres/nuevo` (Administrador/Recepcionista). El backend vuelve a autorizar cada acción. La migración `0002_roles_workshops` conserva usuarios y credenciales y agrega roles por taller, domicilios y las tablas de clientes/vehículos. Sus pantallas están implementadas en M02.

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.postal_catalog data/CPdescarga.txt
```

La migración y el catálogo nacional SEPOMEX ya se aplicaron a MySQL local. En otra instalación se debe descargar el TXT oficial y ejecutar el importador. Ver instrucciones y casos de uso en el documento enlazado. Las fotos se guardan bajo `backend/uploads/workshops` por defecto, con nombres UUID y acceso autenticado.

## M02 · Clientes y vehículos

Implementado: `/clientes`, `/clientes/nuevo` y `/clientes/:id/editar` para Administrador/Recepcionista. El taller se asigna desde la sesión; se permite actualizar únicamente los datos del cliente. Desactivar es exclusivo del Administrador, también mediante cambios de status. La asociación de vehículos se realiza desde Actualizar cliente y exige status activo. VIN y placa normalizados son únicos en toda la base.

Migración `0003_m02` aplicada en MySQL local. Modelo, endpoints, casos de uso, validaciones y comandos: [docs/M02_CLIENTES_VEHICULOS.md](docs/M02_CLIENTES_VEHICULOS.md).

### Actualización M02: propietarios y casos completos

La revisión `0004_cv_history` sustituye `vehicles.client_id` por `client_vehicles`, con fechas de inicio/fin y una sola relación vigente. Desactivar cliente o vehículo es exclusivo del Administrador mediante POST `.../desactivar`; Recepción tampoco puede usar PATCH de status para desactivar. Se agregan detección automática de duplicados y consultas/edición de vehículos, cambio de propietario, ficha e historial. A/R/Asesor/Técnico pueden consultar vehículos de su taller; solo A/R modifican o cambian propietario.

Rutas SPA nuevas: `/vehiculos`, `/vehiculos/:id`, `/clientes/:id/vehiculos`. Detalle y casos en ocho etapas: [M02_CLIENTES_VEHICULOS.md](docs/M02_CLIENTES_VEHICULOS.md). Migración aplicada en MySQL local; 38 pruebas backend aprobadas.

### Foto opcional del vehículo

Registro y actualización admiten JPG/PNG con vista previa y el mismo límite de 5 MiB del taller. El campo nullable `vehicles.foto_url` guarda la ruta del archivo privado; el resumen muestra la foto con lectura autenticada. La carga se limita a Administrador/Recepcionista. Servicio de imágenes compartido con talleres en `backend/app/files.py`. Migración `0005_vehicle_photo` aplicada. Detalles: [M02_FOTO_VEHICULO.md](docs/M02_FOTO_VEHICULO.md).


### Política de contraseñas M01

El rango se configura una sola vez en `config/password-policy.json` (6–8 caracteres). Backend Pydantic y frontend importan ese archivo; distribuirlo junto al backend al desplegar. Se valida al crear usuarios, cambiar contraseña en edición, restablecerla y cambiarla en Perfil. Los formularios muestran contador y mensaje; el backend responde 422 ante longitud inválida. Argon2id se conserva. Editar sin nueva contraseña conserva la existente; editarla revoca sesiones.

`.env.example` deja `SEED_ADMIN_PASSWORD` vacío. Configura una contraseña propia antes de crear al administrador inicial. El seed valida antes de crear al administrador y no sobrescribe cuentas existentes. El `.env` local y las credenciales existentes se conservan; las contraseñas anteriores pueden seguir usándose para login y como contraseña actual hasta que se cambien por una válida con la política nueva.
