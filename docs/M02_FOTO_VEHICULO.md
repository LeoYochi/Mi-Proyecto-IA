# M02 · Foto opcional del vehículo

## 1. Cambio al modelo MySQL

`vehicles.foto_url VARCHAR(255) NULL` conserva únicamente una ruta relativa, por ejemplo `vehicles/9f4a...png`. No se almacena el archivo en MySQL. La foto sigue siendo opcional; las reglas de datos obligatorios del vehículo aplican a VIN, placa, marca, modelo y año. Las respuestas exponen una URL protegida `/api/vehicles/{id}/photo` para evitar publicar archivos directamente.

## 2. Endpoints nuevos o modificados

| Método | Ruta | Roles | Cambio |
|---|---|---|---|
| POST | /api/vehicles | Administrador, Recepcionista | JSON sin foto o multipart/form-data con photo opcional y datos del vehículo/cliente |
| POST | /api/clients/{id}/vehicles | Administrador, Recepcionista | Registro/asociación con foto opcional |
| PUT | /api/vehicles/{id} | Administrador, Recepcionista | Reemplaza foto si se adjunta; conserva la anterior si se omite |
| GET | /api/vehicles/{id}/photo | Administrador, Recepcionista, Asesor, Técnico | Entrega autenticada y filtrada por taller |
| GET | /api/vehicles/{id}/summary | Administrador, Recepcionista, Asesor, Técnico | Incluye vehicle.foto_url para UC-CV-15 |

Se conservan las reglas de cliente activo, vehículo activo para actualización y aislamiento por taller. Cada lectura/escritura mantiene la auditoría M02. No se incorpora endpoint para borrar fotos.

## 3. Componentes Vuetify 3

- `ClientForm.vue`, `/clientes/:id/editar`: apartado de foto al Registrar y asociar vehículo.
- `VehicleDetail.vue`, `/vehiculos/:id`: selección opcional para reemplazo y foto guardada en el resumen.
- `VehiclePhotoInput.vue`: control compartido VFileInput con VImg para vista previa y limpieza de ObjectURL.
- `vehiclePhoto.js`: FormData cuando existe archivo; JSON cuando se omite; lectura autenticada del archivo como blob.

## 4. Validaciones y almacenamiento

Se reutilizan `verified_photo` y `write_photo` de `backend/app/files.py` tanto para taller como para vehículo:

- JPG/JPEG o PNG, comprobando extensión, MIME y contenido real.
- Mismo límite configurable que taller: `settings.photo_max_bytes`, por defecto 5 MiB (5242880 bytes).
- Imagen válida, máximo 20 millones de píxeles y recodificación sin metadatos.
- Nombre UUID, escritura exclusiva y almacenamiento privado en `backend/uploads/vehicles/` por defecto.
- Archivo opcional. En actualización, omitirlo conserva la foto actual.
- Foto inválida devuelve 422 sin guardar cambios. Fallo de transacción revierte datos y retira el archivo nuevo. Reemplazo confirmado retira el archivo anterior.
- La lectura requiere sesión, rol de consulta y taller correspondiente; no se envía el JWT en la URL de la imagen.

## 5. Migración Alembic

`backend/alembic/versions/0005_vehicle_photo.py`:

```python
from alembic import op
import sqlalchemy as sa
revision = '0005_vehicle_photo'
down_revision = '0004_cv_history'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('vehicles', sa.Column('foto_url', sa.String(255), nullable=True))

def downgrade():
    op.drop_column('vehicles', 'foto_url')
```

Aplicada en MySQL local. Para otra instalación, desde backend:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Verificación: 41 pruebas backend aprobadas con MySQL habilitado, build frontend aprobado y dos pruebas nuevas de navegador con API simulada aprobadas. No quedan funciones pendientes dentro de este alcance.
