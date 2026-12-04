# Taller Mecánico · M01, M02 y M03

Vue 3/Vuetify 3 consume `/api` con Fetch. El backend usa FastAPI, SQLAlchemy 2, PyMySQL, pydantic-settings, Alembic, Argon2id y JWT.

## M03 · Órdenes de trabajo

Aplica la migración `0015_work_orders` con `alembic upgrade head` antes de arrancar la versión actual. Recepción registra entradas en `/ordenes/nueva` para clientes y vehículos activos vinculados en su taller. El backend asigna el folio y el estado Activa. El contador del taller y la orden se guardan en la misma transacción.

En `/ordenes`, Recepción y Administración consultan su propio taller. Técnico ve sus órdenes asignadas. El módulo aplica las concesiones existentes `orders.open` para Recepción y `orders.assigned` para Administración y Técnico. Recepción asigna al técnico desde el detalle de una orden activa.

La API expone `POST /api/orders`, `GET /api/orders` y `GET /api/orders/{order_id}`. El listado admite `page`, `size` y `search` por folio, nombre del cliente o datos del vehículo.

### Corrección, asignación y evidencias

Aplica la migración `0016_work_order_evidence` para habilitar las evidencias. En una orden activa, Recepción puede corregir la fecha, el kilometraje, el motivo y las observaciones, asignar un técnico activo con permiso de consulta de órdenes y gestionar fotografías. Reasignar una orden cambia inmediatamente el alcance de consulta del técnico.

Las imágenes se almacenan en `order-evidence` junto al directorio privado de fotos de talleres, dentro del mismo volumen de cargas de Compose. Cada consulta requiere una sesión autorizada. `PHOTO_MAX_BYTES` define el límite por JPEG o PNG (5 MiB por defecto) y `ORDER_EVIDENCE_REQUEST_MAX_BYTES` limita cada tanda (25 MiB por defecto). Se pueden enviar varias tandas a la misma orden.

### Diagnóstico y cierre

La migración `0017_work_order_resolutions` agrega el registro de cierre y conserva los datos existentes. El técnico asignado confirma el diagnóstico con `POST /api/orders/{order_id}/diagnosis` y la orden pasa a Completada. Administración puede cancelar una orden activa con `POST /api/orders/{order_id}/cancel` y un motivo opcional. Ambas acciones conservan el folio, los datos de recepción y las fotos. Completada y Cancelada son estados finales. El detalle devuelve los datos disponibles del cierre.

### Costos e IVA

La migración `0018_work_order_pricing` agrega el desglose en pesos mexicanos. El técnico asignado puede agregar, cambiar y quitar conceptos en el formulario antes de confirmar el diagnóstico. Envía `concepts` en la misma solicitud, con una descripción y un costo decimal por concepto. La API admite diagnósticos sin costo y limita el tamaño completo de la solicitud a 512 KiB.

MySQL conserva los conceptos y los importes finales en columnas DECIMAL. FastAPI suma los costos, aplica el IVA del 16 % al subtotal, redondea el impuesto a centavos con redondeo al más cercano y empates hacia arriba, y suma el total. El detalle incluye los conceptos y los importes dentro de `pricing` en modo consulta. Las órdenes completadas antes de esta fase tienen `pricing: null`. Un diagnóstico nuevo sin costo registra explícitamente importes de `0.00`.

### Orden definitiva en PDF

Tras aplicar `0019_work_order_documents`, Administración puede emitir un original en carta desde una orden completada con costos definitivos. La emisión usa el nombre del administrador autenticado y el nombre vigente del cliente. Guarda ambos nombres, la fecha, la versión, la huella SHA-256 y los bytes del PDF de forma privada en MySQL. Volver a emitir la misma orden devuelve su original. Recepción puede consultar, descargar e imprimir el PDF ya emitido mediante el visor del navegador.

`POST /api/orders/{order_id}/document` emite y devuelve los datos del original. `GET /api/orders/{order_id}/document` entrega el PDF al visor y admite `?download=true` para descargarlo. Las órdenes históricas sin costos quedan sin documento definitivo. Las órdenes nuevas sin cargo conservan sus importes de `0.00` en el PDF.

### Archivo del PDF firmado

Aplica `0020_signed_work_order_documents` para habilitar el archivo. Administración o Recepción pueden cargar un escaneo cuando la orden está completada y su PDF original ya fue emitido. El usuario comprueba visualmente la correspondencia y las dos firmas físicas antes de confirmar. El escaneo se conserva como un registro único, asociado a la versión original, con sus propios bytes en MySQL, fecha, usuario y SHA-256. El estado de la orden sigue siendo Completada.

`POST /api/orders/{order_id}/document/signed` recibe los campos `file` y `confirmed` por multipart. El detalle de la orden devuelve los metadatos archivados. `GET /api/orders/{order_id}/document/signed` sirve el PDF autorizado y admite `?download=true`.

`SIGNED_PDF_MAX_BYTES` admite hasta 30 MiB y tiene un valor predeterminado de 20 MiB. La API permite un margen adicional de 256 KiB para el multipart. En Compose, Caddy reenvía la solicitud sin un límite adicional configurado. Si se ajusta fuera de Compose, el proxy y `max_allowed_packet` de MySQL deben admitir el tamaño configurado, incluyendo el escape del binario. El validador aplica límites de páginas y objetos y rechaza cifrado y contenido activo detectable. La huella identifica los bytes almacenados. La revisión de las firmas físicas corresponde al usuario que archiva.

## Requisitos

Python 3.11+, Docker con Compose y motor activo, y Node 20.19+ para la SPA.

## Inicio de sesión con Google Authenticator

Primero ingresa correo y contraseña. Después, en una pantalla independiente, ingresa el código de seis dígitos de Google Authenticator. Si el correo y la contraseña corresponden a más de un taller, elige uno en esa segunda pantalla. El desafío vence tras tres minutos y la sesión comienza al verificar el código.

1. Instala las dependencias actualizadas y aplica `alembic upgrade head` en desarrollo. Configura `TOTP_ENCRYPTION_KEY` en el archivo privado del entorno. Genera la clave Fernet una vez con `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`, desde el entorno virtual y en una terminal privada. Usa la misma clave para la API y el operador. Respáldala de forma segura. Cambiarla sin un procedimiento de rotación requiere volver a vincular las cuentas.
2. Una vez confirmada la cuenta, el operador verifica la identidad del titular por un canal independiente y ejecuta desde `backend/` con su entorno virtual:

   ```powershell
   python -m app.enroll_authenticator --workshop taller-ejemplo --email admin@example.com
   ```

3. El operador entrega la autorización de 15 minutos al titular por el canal verificado. El titular abre **Vincular o recuperar autenticador**, ingresa la autorización y añade la clave manualmente en Google Authenticator como cuenta basada en el tiempo.
4. El titular confirma con un código vigente y espera el siguiente código para iniciar sesión. Para recuperar acceso se repite el mismo procedimiento. Al confirmar el reemplazo se invalidan el secreto anterior, la autorización y las sesiones de esa cuenta.

El comando de operador requiere acceso a una terminal de confianza y a la configuración de la aplicación. Corre en el mismo entorno de datos que la API. El seed conserva su configuración de contraseña para la creación de cuentas. La cuenta creada por el seed utiliza esa contraseña hasta que se cambie.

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

API en `http://127.0.0.1:8000/docs`. Vincula la cuenta `admin@example.com` antes del primer acceso. Cambia `SEED_*` antes del seed para personalizar la cuenta. El seed conserva usuarios, credenciales y permisos previos. Para la prueba de login con MySQL real, configura `MYSQL_TEST_PASSWORD` y `MYSQL_TEST_TOTP_CODE` en una terminal privada con la contraseña y un código vigente del administrador de prueba.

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

### Demostración académica en el entorno preparado

- **Comprobar servicios.** Desde la raíz, ejecuta `docker compose --env-file backend/.env --profile development ps`. Si el contenedor de desarrollo existente está detenido, inicia ese contenedor con `docker start taller-mecanico-mysql-1`. Si la instalación es nueva, usa el comando Compose de la sección anterior. Desde `backend/`, ejecuta `.\.venv\Scripts\python.exe -m alembic current` y verifica `0021_login_challenges`. Respalda la base objetivo antes de aplicar migraciones pendientes.
- **Abrir la aplicación.** Usa `http://localhost:5173`, `http://127.0.0.1:8000/api/health` y `http://127.0.0.1:8000/docs`. Si los servidores están detenidos, inicia FastAPI desde `backend/` con `.\.venv\Scripts\python.exe -m app.serve` y Vite desde `frontend/` con `npm.cmd run dev`.
- **Vincular las cuentas.** El taller local `demo-entrega` tiene RFC `DME261203F09` y las cuentas sintéticas `admin.entrega@example.com`, `recepcion.entrega@example.com` `tecnico.entrega@example.com` y `bloqueo.entrega@example.com`. Si el teléfono ya tiene el autenticador de la cuenta, úsalo para iniciar sesión. Desde `backend/`, emite una autorización con `.\.venv\Scripts\python.exe -m app.enroll_authenticator --workshop demo-entrega --email admin.entrega@example.com`. Repite con los otros correos. Entrega cada autorización al titular de la prueba por el canal de confianza. En el navegador, abre **Vincular o recuperar autenticador**. Copia la clave manualmente en Google Authenticator, elige **Basada en el tiempo**, confirma el primer código y espera el siguiente para iniciar sesión.
- **Demostrar el bloqueo.** Usa una cuenta sintética adicional, independiente de las tres cuentas de la demostración, con autenticador vinculado. Completa el paso de correo y contraseña. Envía cinco códigos de seis dígitos incorrectos y después uno vigente. El acceso se rechaza durante el bloqueo. La prueba automatizada simula los 15 minutos. Si usas el teléfono, deja el desbloqueo para después y continúa con las cuentas del flujo principal.
- **Recorrer la primera orden.** Recepción crea o selecciona un cliente y vehículo, registra la orden, corrige la recepción, adjunta dos fotos y asigna al técnico. El técnico registra el diagnóstico y agrega Balatas por $300, Discos de freno por $800 y Mano de obra por $500. Al confirmar, comprueba **Completada**, subtotal **$1,600.00**, IVA **$256.00** y total **$1,856.00 MXN**. Administración genera el original y lo abre en el visor. Para la demostración física, imprime, firma en ambas líneas, digitaliza como PDF y cárgalo desde la misma orden después de revisar ambas firmas.
- **Cancelar la segunda orden.** Recepción registra otra orden y verifica que tenga un folio distinto. Administración abre el detalle, selecciona **Cancelar orden**, confirma y comprueba que el folio y las evidencias se conservan.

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

El servidor verifica la contraseña con Argon2 y luego consume un código TOTP válido antes de emitir el JWT de diez minutos. Ambos pasos comparten el límite por IP y el contador de fallos de la cuenta. El refresh rotatorio usa cookie HttpOnly y una sesión revocable. MySQL conserva hashes de refresh y CSRF, y secretos TOTP cifrados con Fernet. La confirmación y el login consumen el intervalo TOTP aceptado. Se conservan Origin y CSRF en refresh/logout y la protección del último administrador.

### Límites de autenticación

| Variable | Predeterminado | Efecto |
|---|---:|---|
| `AUTH_MAX_FAILURES` | 5 | Fallos consecutivos por cuenta del taller antes de iniciar el bloqueo. |
| `AUTH_LOCK_MINUTES` | 15 | Duración del bloqueo. El primer intento al vencer abre un contador nuevo. |
| `AUTH_IP_MAX_REQUESTS` | 30 | Solicitudes por IP y ventana. Login tiene un cupo y la configuración y confirmación del autenticador comparten otro. |
| `AUTH_IP_WINDOW_MINUTES` | 15 | Ventana de los cupos por IP. |

El bloqueo persiste en MySQL y se aplica al login aunque el código sea correcto. Reemplazar el autenticador conserva el bloqueo vigente. Un acceso exitoso reinicia los fallos. El servidor responde `401` con el mismo mensaje para una cuenta bloqueada y para credenciales inválidas. Cuando se agota un cupo por IP devuelve `429` y `Retry-After` en segundos.

La API usa la dirección que entrega Uvicorn. Detrás de un proxy, configura `FORWARDED_ALLOW_IPS` con las direcciones de tus proxies de confianza para distinguir las IP de origen. Cuando Uvicorn no confía en el proxy, todas las solicitudes de esa conexión comparten su IP. Conserva el acceso directo al backend restringido y evita confiar en direcciones arbitrarias.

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
