# M02 · Clientes y vehículos: casos completos

## 1. Cambios al modelo MySQL

La relación se conserva en `client_vehicles`; `vehicles` deja de tener `client_id`. Modelos: `backend/app/models.py`.

| Tabla/campo | Tipo | Regla |
|---|---|---|
| client_vehicles.id | INT PK | Identificador de la relación |
| workshop_id | INT FK | Taller, obtenido de la sesión |
| client_id | INT | FK compuesta (taller,cliente) a clients |
| vehicle_id | INT | FK compuesta (taller,vehículo) a vehicles |
| started_at | DATETIME | Inicio, UTC, obligatorio |
| ended_at | DATETIME nullable | Fin; NULL significa vigente |
| created_by | INT FK users, nullable | Autor; NULL para registros históricos migrados sin autor conocido |
| active_vehicle_id | INT generado | vehicle_id si ended_at es NULL; NULL para relaciones cerradas |

En `vehicles`, VIN, placa, marca, modelo y año son obligatorios (`NOT NULL`). La foto conserva su condición opcional (`foto_url NULL`). La revisión Alembic `0006_vehicle_required_fields` bloquea la migración si hay vehículos existentes con marca, modelo o año sin capturar; esos datos deben corregirse antes de aplicar el cambio.

`UNIQUE(active_vehicle_id)` impide dos relaciones vigentes del mismo vehículo. La restricción de fechas exige fin >= inicio. Las FKs compuestas impiden vincular clientes y vehículos de talleres distintos. VIN y placa mantienen unicidad global y normalización de M02.

Cliente conserva status activo/suspendido/inactivo. Vehículo conserva activo/inactivo. Desactivar conserva datos e historial; los vehículos inactivos admiten consulta, pero no actualización ni cambio de propietario.

UC-CV-01/02/03/06/10/11 se conservan, adaptando registro/asociación para insertar la relación histórica en la misma transacción. UC-CV-04 cambia a Administrador exclusivamente. Recepción tampoco puede pasar a inactivo mediante PATCH de status ni modificar el status de un cliente ya inactivo.

## 2. Endpoints nuevos y modificados

A = Administrador; R = Recepcionista; AS = Asesor de servicio; T = Técnico. Los roles Cliente y Sistema no reciben acceso interactivo nuevo. Sistema ejecuta detección y auditoría internamente; no se añade endpoint público para insertar eventos arbitrarios.

| Método | Ruta | Roles | Caso/función |
|---|---|---|---|
| POST | /api/clients/duplicates | A, R; ejecución automática del Sistema | UC-CV-05, coincidencias previas al alta |
| POST | /api/clients | A, R | Alta; si hay coincidencias exige confirm_duplicates=true |
| POST | /api/clients/{id}/desactivar | A | UC-CV-04, Desactivar cliente; sustituye DELETE |
| PATCH | /api/clients/{id}/status | A; R solo activo/suspendido y cliente no inactivo | Control sin vía alternativa para desactivar |
| GET | /api/vehicles | A, R, AS, T | UC-CV-07: búsqueda paginada por VIN/placa/marca/modelo |
| GET | /api/vehicles/{id} | A, R, AS, T | UC-CV-07: detalle |
| PUT | /api/vehicles/{id} | A, R | UC-CV-08: placa, marca, modelo, año y foto; VIN, taller, status y propietario no se modifican |
| POST | /api/vehicles/{id}/desactivar | A | UC-CV-09 |
| POST | /api/vehicles/{id}/owner | A, R | UC-CV-12: cambio de cliente vigente |
| GET | /api/clients/{id}/vehicles | A, R, AS, T | UC-CV-13: vigentes; history=true incluye relaciones anteriores |
| GET | /api/vehicles/{id}/client | A, R, AS, T | UC-CV-14: cliente vigente o null |
| GET | /api/vehicles/{id}/ownership-history | A, R, AS, T | Historial para consulta de relaciones |
| GET | /api/vehicles/{id}/summary | A, R, AS, T | UC-CV-15: ficha consolidada |
| POST | /api/vehicles y /api/clients/{id}/vehicles | A, R | Registro y relación inicial atómicos |

Todas las consultas de entidades filtran el taller autenticado; recursos ajenos responden 404. La comprobación de VIN/placa global devuelve solo un mensaje de duplicado. `GET /api/vehicles?vin=...&plate=...` aplica filtros exactos normalizados; `search` permite búsqueda parcial.

## 3. Casos de uso en ocho etapas

### UC-CV-04 · Desactivar cliente (corregido)
1. **Precondiciones:** Administrador autenticado; cliente de su taller.
2. **Entrada:** ID del cliente.
3. **Validación:** rol Administrador y pertenencia; Recepción queda excluida, también por PATCH de status.
4. **Ejecución:** bloquear el cliente y establecer status inactivo.
5. **Postcondiciones:** datos, vínculos e historial conservados; nuevas asociaciones bloqueadas.
6. **Auditoría:** actor, taller, acción client.deactivated, cliente y fecha.
7. **Respuesta:** 200 con status inactivo.
8. **Manejo de errores:** 401, 403 rol no permitido, 404 cliente ajeno/inexistente; rollback.

### UC-CV-05 · Detectar cliente potencialmente duplicado
1. **Precondiciones:** A/R captura un alta; Sistema ejecuta la comparación dentro de ese taller.
2. **Entrada:** nombre, teléfono y email, si existen.
3. **Validación:** normalizar nombre con NFKC, espacios y casefold; teléfono por dígitos; email sin distinción de mayúsculas; ignorar contactos vacíos.
4. **Ejecución:** buscar coincidencia de cualquiera de los campos, incluyendo clientes no activos; mostrar motivos y opción continuar/cancelar.
5. **Postcondiciones:** no se crea cliente al cancelar; continuar confirma expresamente y el backend vuelve a comparar.
6. **Auditoría:** client.duplicates.checked o client.duplicates.detected, actor solicitante, taller y fecha.
7. **Respuesta:** 200 con matches y can_continue; el alta con coincidencias sin confirmar responde 409 con matches.
8. **Manejo de errores:** 401/403/422; ningún resultado de otro taller; rollback ante fallo de datos.

### UC-CV-07 · Consultar vehículo
1. **Precondiciones:** A/R/AS/T autenticado.
2. **Entrada:** ID, VIN, placa o búsqueda por marca/modelo; página y tamaño.
3. **Validación:** formatos para filtros exactos, paginación y taller.
4. **Ejecución:** consultar exclusivamente vehículos del taller, incluidos inactivos para conservar consulta histórica.
5. **Postcondiciones:** lista o detalle presentado sin cambios.
6. **Auditoría:** vehicles.read o vehicle.read, actor, entidad y fecha.
7. **Respuesta:** 200 con datos y total paginado cuando corresponde.
8. **Manejo de errores:** 401/403, 404 ID ajeno/inexistente, 422 filtros; búsqueda sin coincidencias devuelve lista vacía.

### UC-CV-08 · Actualizar vehículo
1. **Precondiciones:** A/R autenticado; vehículo propio activo.
2. **Entrada:** placa, marca, modelo y año obligatorios; foto opcional; el VIN se muestra en solo lectura.
3. **Validación:** ningún dato técnico puede ser nulo o vacío; normalización de placa y unicidad global excluyendo al propio vehículo; VIN, taller, status y propietario se rechazan como campos ajenos.
4. **Ejecución:** bloquear vehículo y actualizar únicamente datos técnicos/administrativos permitidos, sin modificar el VIN.
5. **Postcondiciones:** datos actualizados, mismo taller y relaciones históricas conservadas.
6. **Auditoría:** vehicle.updated, autor, vehículo y fecha en la transacción.
7. **Respuesta:** 200 con vehículo actualizado.
8. **Manejo de errores:** 403 rol insuficiente/vehículo inactivo, 404, 409 duplicados, 422 formato; rollback.

### UC-CV-09 · Desactivar vehículo
1. **Precondiciones:** Administrador autenticado; vehículo del taller.
2. **Entrada:** ID del vehículo y confirmación de interfaz.
3. **Validación:** autorización exclusiva y pertenencia.
4. **Ejecución:** establecer status inactivo, sin cerrar ni borrar relaciones.
5. **Postcondiciones:** excluido de nuevas operaciones; sigue disponible en consultas e historial.
6. **Auditoría:** vehicle.deactivated, actor, vehículo y fecha.
7. **Respuesta:** 200 con status inactivo.
8. **Manejo de errores:** 401/403, 404 y rollback ante fallo de persistencia.

### UC-CV-12 · Cambiar propietario o cliente relacionado
1. **Precondiciones:** A/R autenticado; vehículo propio activo y cliente destino activo del mismo taller.
2. **Entrada:** ID del vehículo y client_id nuevo; fechas generadas por servidor.
3. **Validación:** pertenencia, status y destino distinto del cliente vigente.
4. **Ejecución:** bloquear cliente destino y vehículo; cerrar relación anterior y crear nueva con el mismo instante UTC, dentro de una transacción.
5. **Postcondiciones:** una sola relación vigente; historial anterior inmutable y conservado.
6. **Auditoría:** vehicle.owner.changed, actor, vehículo/cliente nuevo y fecha.
7. **Respuesta:** 200 con relación vigente.
8. **Manejo de errores:** 403 cliente/vehículo no activo, 404 ajenos, 409 destino ya vigente o conflicto concurrente, 422 entrada; rollback conserva la relación anterior.

### UC-CV-13 · Consultar vehículos de un cliente
1. **Precondiciones:** A/R/AS/T autenticado; cliente del mismo taller.
2. **Entrada:** client_id; history opcional.
3. **Validación:** autorización y taller del cliente y de cada relación/vehículo.
4. **Ejecución:** unir relaciones con vehículos; por defecto ended_at NULL; history=true incluye cerradas.
5. **Postcondiciones:** unidades y fechas presentadas, sin modificaciones.
6. **Auditoría:** client.vehicles.read, actor, cliente y fecha.
7. **Respuesta:** 200 con items de vehículo y relación, incluidos vehículos inactivos para consulta.
8. **Manejo de errores:** 401/403/404; cliente sin relaciones devuelve items vacío.

### UC-CV-14 · Consultar cliente de un vehículo
1. **Precondiciones:** A/R/AS/T autenticado; vehículo del propio taller.
2. **Entrada:** vehicle_id.
3. **Validación:** autorización y pertenencia del vehículo/relación/cliente.
4. **Ejecución:** resolver exclusivamente la relación sin fecha de fin.
5. **Postcondiciones:** cliente vigente identificado; propietario anterior no se presenta como vigente.
6. **Auditoría:** vehicle.client.read, actor, vehículo y fecha.
7. **Respuesta:** 200 con client y relationship; ambos null cuando no hay relación vigente.
8. **Manejo de errores:** 401/403 y 404 vehículo ajeno/inexistente.

### UC-CV-15 · Consultar resumen del vehículo
1. **Precondiciones:** A/R/AS/T autenticado.
2. **Entrada:** ID del vehículo.
3. **Validación:** autorización y alcance de taller.
4. **Ejecución:** consolidar datos técnicos/administrativos, status, relación y cliente vigentes.
5. **Postcondiciones:** ficha disponible para futuras órdenes; sin crear órdenes ni otros módulos.
6. **Auditoría:** vehicle.summary.read, actor, entidad y fecha.
7. **Respuesta:** 200 con vehicle, current_client, current_relationship y available_for_new_operations; este último exige vehículo y cliente activos.
8. **Manejo de errores:** 401/403/404; ausencia de relación se representa con null y disponibilidad false.

### UC-CV-16 · Registrar auditoría
1. **Precondiciones:** una operación M02 se ejecuta o rechaza; Sistema invoca el mecanismo M01 existente.
2. **Entrada:** actor iniciador, taller, operación, entidad/referencia y fecha UTC generada por servidor.
3. **Validación:** usar identidad de sesión, nunca actor o taller enviados en el cuerpo.
4. **Ejecución:** insertar audit_events; éxitos se confirman con la operación y rechazos HTTP se registran después del rollback.
5. **Postcondiciones:** lecturas, cambios y rechazos trazables; acción y target identifican la entidad.
6. **Auditoría:** el evento es el registro final; no auditar la escritura del propio evento de forma recursiva.
7. **Respuesta:** interna, sin endpoint de escritura pública; se mantiene la respuesta del caso original.
8. **Manejo de errores:** fallo en auditoría transaccional impide confirmar la mutación; sin DB disponible no puede persistirse el rechazo y se usa el manejo de indisponibilidad M01.

## 4. Componentes Vuetify 3

| Componente | Ruta | Función |
|---|---|---|
| ClientsView.vue | /clientes | Tabla; Desactivar visible solo para Administrador |
| ClientForm.vue | /clientes/nuevo | Preconsulta automática y VDialog de duplicados con continuar/cancelar |
| ClientForm.vue | /clientes/:id/editar | Conserva actualización/asociación; selector sin inactivo para Recepción; enlaces a vehículos |
| VehiclesView.vue | /vehiculos | VForm de búsqueda y VDataTable paginada para A/R/AS/T |
| VehicleDetail.vue | /vehiculos/:id | Resumen, propietario vigente, edición A/R, cambio de propietario A/R, Desactivar solo A e historial con VDataTable |
| ClientVehiclesView.vue | /clientes/:id/vehiculos | Unidades vigentes; VSwitch para incluir relaciones históricas |

Guardas de Vue Router y navegación por rol acompañan la autorización obligatoria del backend. Fetch sigue centralizado en api.js. VIN/placa mantienen las reglas M02. Para cambiar propietario se buscan clientes activos del taller; el backend vuelve a comprobar status y pertenencia.

## 5. Migración Alembic

Archivo: `backend/alembic/versions/0004_cv_history.py`. Revisión anterior: `0003_m02`.

1. Crear clave única (workshop_id,id) de vehículos para FK compuesta.
2. Crear client_vehicles e índices y restricciones.
3. Copiar cada propietario anterior con inicio=vehicles.created_at, fin=NULL y autor desconocido=NULL.
4. Retirar FK y columna client_id de vehicles.
5. El downgrade rechaza pérdida de historial y vehículos sin relación vigente.

```sql
-- Vigencia; nunca elegir propietario por MAX(id).
SELECT * FROM client_vehicles
WHERE workshop_id = :taller AND vehicle_id = :vehiculo
  AND ended_at IS NULL;
```

```json
{"client_id": 2}
```

Ese cuerpo se envía por POST a `/api/vehicles/1/owner`. Respuesta ilustrativa:

```json
{"id":2,"workshop_id":1,"client_id":2,"vehicle_id":1,"started_at":"2026-10-28T18:00:00","ended_at":null,"created_by":1}
```

Desde backend para otra instalación:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Aplicada y comprobada en MySQL local: sin diferencias entre modelos y esquema. Verificación: 38 pruebas de backend aprobadas con MySQL habilitado; build de frontend aprobado; cinco pruebas de navegador M02 con API simulada aprobadas. Se comprobó migración de propietario previo, unicidad de vigente, conservación de historial, restricciones de roles y rutas de Desactivar.
