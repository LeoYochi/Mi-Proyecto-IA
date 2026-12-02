# Administración de roles y alta del taller

## 1. Cambios al modelo MySQL

El modelo ejecutable está en `backend/app/models.py`. Se mantienen las tablas de autenticación, sesiones, recuperación y auditoría de M01.

| Tabla | Campos relevantes | Relaciones y restricciones |
|---|---|---|
| roles | id, workshop_id, system_code, name, normalized_name, description nullable, status | FK taller; UNIQUE(taller, nombre normalizado); UNIQUE(taller, código de rol base); status activo/inactivo |
| users | id, workshop_id, name, email, role, password_hash, active | FK taller y rol; UNIQUE(taller,email); UNIQUE(taller,id) para relaciones compuestas |
| workshops | id, name, normalized_name, slug, rfc, email, street_number, colony_id, photo_filename, created_by, registered_by_workshop_id, created_at | RFC, nombre normalizado y email únicos; FK colonia, autor y taller de origen |
| states | id, name | Clave oficial de estado |
| municipalities | id, state_id, code, name | FK estado; UNIQUE(estado,clave municipal) |
| postal_codes | code | PK string de cinco dígitos; conserva ceros iniciales |
| colonies | id, postal_code, municipality_id, source_id, name | FK CP y municipio; UNIQUE(CP,municipio,identificador oficial) |
| clients | id, workshop_id, user_id nullable, name, email nullable, phone nullable, status, created_at | Cada cliente pertenece a un taller; FK compuesta impide vincular un usuario de otro taller |
| vehicles | id, workshop_id, client_id, plate nullable, vin nullable, brand, model, year nullable, status, created_at | FK compuesta cliente/taller; VIN único por taller cuando existe |

Estado y municipio se derivan de la colonia seleccionada, evitando repetir datos contradictorios en el taller. Un CP puede incluir más de un municipio; en ese caso la interfaz permite seleccionar entre los resultados oficiales. Los registros antiguos del taller conservan los nuevos campos opcionales nulos; las altas nuevas exigen todos los datos del formulario.

Los seis roles base se copian por taller. `system_code` conserva la autorización existente aunque se edite el nombre. Un rol personalizado no obtiene permisos de Administrador por llamarse así. No se permite desactivar el rol base Administrador para evitar perder acceso administrativo. Desactivar otros roles revoca las sesiones de sus usuarios e impide su login.

Usuarios utiliza su pantalla existente. Las pantallas de clientes y vehículos permanecen pendientes de definición.

## 2. Endpoints

Todos usan JWT y la dependencia de sesión MySQL existente. Los roles y las fotos se consultan dentro del alcance del taller autenticado; los catálogos postales son comunes. La comprobación global de duplicados de taller no devuelve datos del registro coincidente.

| Método | Ruta | Roles permitidos | Función |
|---|---|---|---|
| GET | /api/roles | Administrador | Catálogo de roles de su taller, incluidos inactivos |
| POST | /api/roles | Administrador | Crear rol: 201 |
| GET | /api/roles/{id} | Administrador | Consultar rol propio |
| PUT | /api/roles/{id} | Administrador | Actualizar nombre, descripción y status |
| DELETE | /api/roles/{id} | Administrador | Desactivar conservando el registro: 200 |
| PUT | /api/roles/{id}/permissions | Administrador | Asignación de permisos M01 existente |
| POST | /api/talleres | Administrador, Recepcionista | Alta mediante multipart/form-data: 201 |
| GET | /api/codigos-postales/{codigo} | Administrador, Recepcionista | Estado, municipios y colonias |
| GET | /api/talleres/{id}/foto | Administrador, Recepcionista | Foto del taller propio o registrado por su taller |

## 3. Casos de uso: ocho etapas

### Crear rol
1. Precondiciones: administrador autenticado con rol activo.
2. Entrada: nombre y descripción opcional.
3. Validación: nombre de 2–80 caracteres normalizado, descripción hasta 500; no duplicado en su taller, incluidos los inactivos.
4. Ejecución: generar ID y guardar rol activo con el taller de la sesión.
5. Postcondiciones: rol disponible para asignación; sin privilegios administrativos implícitos.
6. Auditoría: autor, taller, ID del rol, fecha y acción de creación en la misma transacción.
7. Respuesta: 201 con ID, nombre, descripción y status.
8. Manejo de errores: 401 sesión inválida, 403 rol insuficiente, 409 duplicado, 422 datos inválidos; rollback.

### Consultar roles
1. Precondiciones: administrador autenticado.
2. Entrada: consulta del catálogo o ID de un rol.
3. Validación: autorización y pertenencia al taller.
4. Ejecución: seleccionar exclusivamente roles del taller de la sesión.
5. Postcondiciones: tabla presentada sin modificar registros.
6. Auditoría: lectura del catálogo o del rol.
7. Respuesta: 200 con catálogo o detalle.
8. Manejo de errores: 401, 403 y 404 para rol inexistente o ajeno.

### Actualizar rol
1. Precondiciones: administrador autenticado; rol del propio taller.
2. Entrada: ID, nombre, descripción opcional y status.
3. Validación: duplicados excluyendo el propio ID, valores permitidos y protección del Administrador base.
4. Ejecución: actualizar dentro de una transacción; revocar sesiones si pasa a inactivo.
5. Postcondiciones: datos actualizados conservando el código de autorización base.
6. Auditoría: autor, rol y acción de actualización.
7. Respuesta: 200 con rol actualizado.
8. Manejo de errores: 404 rol ajeno/inexistente, 409 duplicado o desactivación administrativa, 422 formato; rollback.

### Eliminar suavemente rol
1. Precondiciones: administrador autenticado; rol propio distinto del Administrador base.
2. Entrada: ID del rol.
3. Validación: autorización, pertenencia y protección administrativa.
4. Ejecución: cambiar status a inactivo y revocar sesiones asociadas; conservar usuarios y permisos.
5. Postcondiciones: rol visible como inactivo y usuarios sin nuevas sesiones.
6. Auditoría: autor, rol, fecha y acción de desactivación.
7. Respuesta: 200 con status inactivo.
8. Manejo de errores: 401/403, 404 y 409 para Administrador base; rollback.

### Alta del taller
1. Precondiciones: Administrador o Recepcionista autenticado; catálogo postal cargado.
2. Entrada: nombre completo, RFC, email, calle/número, CP, estado, municipio, colonia y foto.
3. Validación: RFC físico/moral y fecha; email; CP de cinco dígitos; relación colonia/CP/municipio/estado; foto real JPG/PNG de hasta 5 MiB; RFC, nombre normalizado y email no registrados.
4. Ejecución: normalizar RFC/email/nombre, generar archivo UUID, verificar y recodificar foto, insertar taller y sus seis roles base; guardar autor y taller de origen.
5. Postcondiciones: taller único y foto disponible. El usuario conserva su taller y su sesión actual.
6. Auditoría: creación con autor, taller de origen, ID del nuevo taller y fecha; commit conjunto de registros.
7. Respuesta: 201 con identificador, datos de domicilio y referencia de foto.
8. Manejo de errores: 403 rol insuficiente, 409 coincidencia, 422 datos/foto/dirección inválidos; rollback y retirar archivo si falla la transacción.

### Consultar CP y completar domicilio
1. Precondiciones: Administrador o Recepcionista autenticado; catálogo importado.
2. Entrada: código postal de cinco dígitos.
3. Validación: formato y existencia en catálogo.
4. Ejecución: consultar colonias unidas a municipio y estado; interfaz ignora respuestas atrasadas de un CP anterior.
5. Postcondiciones: estado/municipio completados si únicos; colonias disponibles para seleccionar.
6. Auditoría: consulta postal con autor y taller.
7. Respuesta: 200 con estado, municipio, listas y colonias.
8. Manejo de errores: 422 formato, 404 CP desconocido, 401/403; no completar dirección con datos anteriores.

## 4. Componentes Vuetify 3

| Archivo | Ruta SPA | Componentes y función |
|---|---|---|
| frontend/src/views/RoleManagementView.vue | /administracion/roles | VDataTable con ID/nombre/descripción/status; VDialog y VForm para crear/editar; VTextField, VTextarea, VSelect; diálogo de desactivación |
| frontend/src/views/WorkshopCreateView.vue | /talleres/nuevo | VForm, VRow/VCol, VTextField para identificación/domicilio; VSelect para catálogos; VFileInput y VImg para foto; VAlert para resultado |

El router aplica guardas por rol y el backend vuelve a autorizar cada solicitud. Fetch nativo se mantiene porque cubre JSON, cookies y FormData sin incorporar otra dependencia; el navegador define el boundary multipart.

## 5. Validaciones

```python
# Persona moral: prefijo de tres caracteres; física: cuatro.
RFC = r'^[A-ZÑ&]{3,4}[0-9]{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])[A-Z0-9]{3}$'
CP = r'^[0-9]{5}$'
```

RFC: trim, mayúsculas, expresión regular y fecha calendario válida. La validación de formato no acredita inscripción ante SAT.
Email: Pydantic EmailStr y minúsculas antes de persistir; el frontend verifica formato básico.
Nombres: Unicode NFKC, espacios extremos eliminados, espacios internos consecutivos reducidos a uno y casefold para comparación; índices únicos de MySQL respaldan la validación ante concurrencia.
Foto: extensión jpg/jpeg/png, MIME y formato real coincidentes; límite 5 MiB y 20 millones de píxeles; Pillow verifica, orienta y recodifica sin metadatos; archivo UUID, fuera del frontend y servido con autorización.
Domicilio: IDs deben pertenecer al mismo CP/municipio/estado. CP es string, no entero.

## 6. Alembic y ejecución

Migración entregada: `backend/alembic/versions/0002_roles_workshops.py`, posterior a `0001_m01`. Conserva usuarios, hashes y asignaciones existentes; adapta roles y permisos por taller. Crea catálogos, clientes y vehículos y amplía talleres. El downgrade rechaza roles personalizados que no pueden representarse en el catálogo global anterior.

Desde la raíz, en PowerShell:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
# Para otra instalación: descargar TXT nacional del catálogo oficial SEPOMEX.
.\.venv\Scripts\python.exe -m app.postal_catalog data/CPdescarga.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

En la instalación actual la migración y la importación ya están aplicadas. El TXT se descargó del portal oficial de Correos de México: https://www.correosdemexico.gob.mx/SSLServicios/ConsultaCP/CodigoPostal_Exportar.aspx . El importador es idempotente respecto a IDs existentes. Se importaron 32 estados, 2478 municipios, 31874 CP y 159340 asentamientos. Datos locales y fotos están excluidos de control de versiones; deben conservarse para desplegar otra instalación.

## 7. Ejemplo de respuesta postal

Consulta real del catálogo importado; los IDs internos pueden variar entre instalaciones:

```json
{
  "codigo_postal": "42800",
  "estado": {"id": "13", "nombre": "Hidalgo"},
  "municipio": {"id": 493, "nombre": "Tula de Allende", "estado_id": "13"},
  "estados": [{"id": "13", "nombre": "Hidalgo"}],
  "municipios": [{"id": 493, "nombre": "Tula de Allende", "estado_id": "13"}],
  "colonias": [
    {"id": 58665, "nombre": "Centro", "municipio_id": 493, "estado_id": "13"},
    {"id": 58666, "nombre": "Las Palmas", "municipio_id": 493, "estado_id": "13"}
  ]
}
```

Verificación: pytest aislado; integración MySQL/login; Alembic sin diferencias respecto a modelos; build frontend; Playwright de ambas pantallas con API simulada. Las pantallas de clientes y vehículos siguen pendientes por solicitud.
