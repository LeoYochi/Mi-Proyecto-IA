"""Metadatos de las operaciones y ejemplos ficticios de OpenAPI."""
from fastapi.responses import FileResponse

from . import api_responses as out
from .security import ACCESS_ROLES, ROLES

AUTH, USERS, ROLES_TAG, SHOP, CLIENT, VEHICLE, POSTAL, HEALTH = (
    'Autenticación', 'Usuarios', 'Roles', 'Talleres', 'Clientes', 'Vehículos', 'Códigos postales', 'Salud',
)
TAGS = [
    {'name': name, 'description': description}
    for name, description in (
        (AUTH, 'Identidad, registro, recuperación y sesiones.'),
        (USERS, 'Cuentas del taller autenticado.'),
        (ROLES_TAG, 'Roles y permisos del taller autenticado.'),
        (SHOP, 'Administración de talleres y sus fotos.'),
        (CLIENT, 'Fichas de clientes del taller.'),
        (VEHICLE, 'Vehículos, propietarios y consultas.'),
        ('Órdenes', 'Recepción y consulta de órdenes del taller.'),
        (POSTAL, 'Catálogo local de domicilios en México.'),
        (HEALTH, 'Estado del proceso de la API.'),
    )
]
HUMAN = 'Cualquier rol humano con sesión válida'
PUBLIC = 'Público'
ERRORS = {
    400: ('Solicitud rechazada', {'detail': 'Enlace inválido o vencido'}),
    413: ('La solicitud supera el límite', {'detail': 'El cuerpo de la solicitud supera el límite'}),
    401: ('Identidad inválida o vencida', {'detail': 'Sesión inválida o vencida'}),
    403: ('Acceso denegado', {'detail': 'Tu rol no permite realizar esta acción'}),
    404: ('Recurso inexistente o fuera del alcance', {'detail': 'Recurso no encontrado'}),
    409: ('Conflicto con el estado o los datos existentes', {'detail': 'El registro ya existe'}),
    422: ('Datos inválidos', {'detail': [{'loc': ['body', 'email'], 'type': 'value_error', 'msg': 'Correo inválido'}]}),
    429: ('Límite de intentos alcanzado', {'detail': 'Demasiados intentos. Intenta más tarde.'}),
    503: ('Servicio no disponible', {'detail': 'Servicio de datos temporalmente no disponible. Intenta de nuevo.'}),
}

ERROR_EXAMPLES = {
    ('login', 401): {'detail': 'Credenciales inválidas o cuenta no disponible'},
    ('refresh', 403): {'detail': 'CSRF inválido'},
    ('logout', 403): {'detail': 'CSRF inválido'},
    ('edit_user', 409): {'detail': 'Debe existir al menos un administrador activo'},
    ('set_permissions', 409): {'detail': 'Los permisos del administrador son fijos'},
    ('register_workshop', 409): {'detail': 'Hay un registro pendiente con ese dato: RFC'},
    ('register_workshop', 422): {'detail': {'message': 'Revisa los datos del registro', 'fields': {'email': 'Valor inválido'}}},
    ('register_client', 422): {'detail': {'message': 'No fue posible crear la cuenta. Revisa tus datos e intenta de nuevo.',
                                         'fields': {'email': 'Valor inválido'}}},
    ('new_client', 409): {'detail': {'code': 'potential_duplicates',
                                    'message': 'Existen clientes potencialmente duplicados. Confirma para continuar.',
                                    'matches': [{'id': 1, 'workshop_id': 1, 'name': 'Ana Ejemplo', 'email': 'ana@example.com',
                                                 'phone': '5551234567', 'status': 'activo',
                                                 'created_at': '2025-01-01T12:00:00', 'reasons': ['email']}],
                                    'matches_truncated': False}},
}
CLIENT_EXAMPLE = {'name': 'Ana Ejemplo', 'email': 'ana@example.com', 'phone': '5551234567'}
PASSWORD = {'password': 'Ficticia', 'password_confirmation': 'Ficticia'}
TOKEN = 'valor-ficticio-no-utilizable'
WORKSHOP = {'name': 'Taller Ejemplo', 'rfc': 'XAXX010101000', 'email': 'taller@example.com',
            'street_number': 'Calle Ejemplo 123', 'postal_code': '42800', 'state_id': '13',
            'municipality_id': 1, 'colony_id': 1}
VEHICLE_FIELDS = {'plate': 'ABC123', 'brand': 'Honda', 'model': 'Civic', 'version': 'Base',
                  'year': 2020, 'color': 'Azul', 'mileage': 12500}
VEHICLE_EXAMPLE = {**VEHICLE_FIELDS, 'vin': '1HGCM82633A004352'}
WORKSHOP_EDIT = {key: value for key, value in WORKSHOP.items() if key != 'rfc'}
ROLE_EXAMPLE = {'name': 'Recepción matutina', 'description': 'Atención de clientes', 'status': 'activo'}
USER_EXAMPLE = {'name': 'Ana Ejemplo', 'email': 'ana@example.com', 'role': 'receptionist', 'active': True}

# Etiqueta, resumen, alcance, respuesta, errores adicionales y ejemplo de entrada.
OPERATIONS = {
    'archive_signed_order': ('Órdenes', 'Archivar el PDF firmado físicamente', 'Administrador y Recepcionista con permiso efectivo',
                             out.SignedOrderDocumentView, (404, 409, 413, 422), {'file': 'escaneo.pdf', 'confirmed': True}),
    'read_signed_order': ('Órdenes', 'Visualizar o descargar el PDF firmado archivado',
                          'Administrador y Recepcionista con permiso efectivo', out.OrderPDFResponse, (404, 422), None),
    'issue_order_document': ('Órdenes', 'Emitir o recuperar el original PDF definitivo', 'Administrador con orders.assigned',
                             out.OrderDocumentView, (404, 409, 422), {}),
    'read_order_document': ('Órdenes', 'Visualizar o descargar el PDF definitivo', 'Administrador y Recepcionista con permiso efectivo',
                            out.OrderPDFResponse, (404, 422), None),
    'diagnose_work_order': ('Órdenes', 'Guardar diagnóstico y costos definitivos en MXN y completar la orden',
                            'Técnico activo asignado con orders.assigned', out.WorkOrderDetail, (404, 409, 413, 422),
                            {'description': 'Desgaste en las pastillas delanteras',
                             'concepts': [{'description': 'Balatas', 'cost': '300.00'}]}),
    'cancel_work_order': ('Órdenes', 'Cancelar una orden activa', 'Administrador con orders.assigned',
                          out.WorkOrderDetail, (404, 409, 422), {'reason': 'El cliente retiró el vehículo'}),
    'update_order_intake': ('Órdenes', 'Corregir los datos de recepción', 'Recepcionista con orders.open',
                            out.WorkOrderDetail, (404, 409, 422),
                            {'intake_at': '2025-01-01T12:00:00Z', 'intake_mileage': 12500, 'reason': 'Ruido al frenar', 'observations': ''}),
    'list_order_mechanics': ('Órdenes', 'Consultar técnicos disponibles', 'Recepcionista con orders.open',
                             out.Items[out.OrderMechanic], (), None),
    'assign_order_mechanic': ('Órdenes', 'Asignar o reasignar un mecánico', 'Recepcionista con orders.open',
                              out.WorkOrderDetail, (404, 409, 422), {'mechanic_id': 1}),
    'upload_order_evidence': ('Órdenes', 'Cargar evidencias JPG o PNG', 'Recepcionista con orders.open',
                              out.Items[out.OrderEvidence], (404, 409, 413, 422), {'photos': ['imagen.jpg', 'imagen.png']}),
    'list_order_evidence': ('Órdenes', 'Consultar la galería autorizada', 'Administrador, Recepcionista y Técnico asignado',
                            out.Page[out.OrderEvidence], (404, 422), None),
    'read_order_evidence': ('Órdenes', 'Consultar una imagen privada', 'Administrador, Recepcionista y Técnico asignado',
                            FileResponse, (404, 422), None),
    'delete_order_evidence': ('Órdenes', 'Eliminar evidencia de una orden activa', 'Recepcionista con orders.open',
                              None, (404, 409, 422), None),
    'create_work_order': ('Órdenes', 'Registrar la recepción de un vehículo', 'Recepcionista con orders.open',
                          out.WorkOrderDetail, (404, 409, 422),
                          {'client_id': 1, 'vehicle_id': 1, 'intake_at': '2025-01-01T12:00:00Z',
                           'intake_mileage': 12500, 'reason': 'Ruido al frenar', 'observations': ''}),
    'list_work_orders': ('Órdenes', 'Buscar y listar las órdenes autorizadas',
                         'Administrador, Recepcionista y Técnico asignado con permiso efectivo',
                         out.Page[out.WorkOrderSummary], (422,), None),
    'read_work_order': ('Órdenes', 'Consultar una orden autorizada',
                        'Administrador, Recepcionista y Técnico asignado con permiso efectivo',
                        out.WorkOrderDetail, (404, 422), None),
    'health': (HEALTH, 'Consultar salud', PUBLIC, out.Health, (), None),
    'registration_csrf': (AUTH, 'Obtener protección CSRF para registro', PUBLIC, out.RegistrationCsrf, (), None),
    'registration_postal': (POSTAL, 'Consultar código postal durante el registro', PUBLIC, out.PostalCatalog, (404, 422, 429), None),
    'register_workshop': (SHOP, 'Reservar alta pública de taller hasta confirmar el correo', PUBLIC, out.Message, (403, 409, 422, 429),
                          {**WORKSHOP, **PASSWORD, 'account_name': 'Ana Ejemplo', 'account_email': 'ana@example.com'}),
    'register_client': (AUTH, 'Solicitar verificación para una ficha existente', PUBLIC, out.Message, (400, 403, 422, 429),
                        {'name': 'Ana Ejemplo', 'email': 'ana@example.com', 'workshop_rfc': WORKSHOP['rfc'], **PASSWORD}),
    'confirm_workshop_email': (AUTH, 'Confirmar correo y activar el taller', PUBLIC, out.Confirmation, (400, 409, 422, 429), {'token': TOKEN, **PASSWORD}),
    'confirm_client_email': (AUTH, 'Confirmar correo y vincular la ficha de cliente', PUBLIC, out.Confirmation, (400, 422, 429), {'token': TOKEN, **PASSWORD}),
    'login': (AUTH, 'Validar contraseña y emitir un desafío provisional', PUBLIC, out.LoginChallengeResult, (401, 422, 429),
              {'email': 'ana@example.com', 'password': 'Ficticia'}),
    'verify_login': (AUTH, 'Validar el desafío con TOTP y abrir sesión', PUBLIC, out.LoginResult, (401, 422, 429),
                     {'challenge': 'A' * 43, 'code': '012345'}),
    'cancel_login': (AUTH, 'Invalidar un desafío de inicio de sesión', PUBLIC, None, (422,),
                     {'challenge': 'A' * 43}),
    'totp_setup': (AUTH, 'Obtener clave de configuración con autorización de operador', PUBLIC,
                   out.AuthenticatorSetup, (401, 422, 429), {'token': 'A' * 43}),
    'totp_confirm': (AUTH, 'Confirmar el autenticador con un código TOTP', PUBLIC,
                     None, (401, 422, 429), {'token': 'A' * 43, 'code': '012345'}),
    'refresh': (AUTH, 'Renovar la sesión y rotar las cookies', HUMAN, out.LoginResult, (), None),
    'logout': (AUTH, 'Cerrar la sesión actual', HUMAN, None, (), None),
    'me': (AUTH, 'Consultar perfil y permisos propios', HUMAN, out.Profile, (), None),
    'change_password': (AUTH, 'Cambiar contraseña y revocar sesiones propias', HUMAN, None, (400, 422), {'current_password': 'Anterior', 'password': 'Ficticia'}),
    'sessions': (AUTH, 'Listar sesiones propias', HUMAN, list[out.SessionView], (), None),
    'close_session': (AUTH, 'Revocar una sesión propia', HUMAN, None, (404, 422), None),
    'users': (USERS, 'Listar y buscar usuarios', 'users.read', out.CountedItems[out.UserView], (422,), None),
    'get_user': (USERS, 'Consultar un usuario por identificador', 'users.read', out.UserView, (404, 422), None),
    'create_user': (USERS, 'Crear un usuario del taller', 'users.write', out.UserView, (409, 422), {**USER_EXAMPLE, 'password': 'Ficticia'}),
    'edit_user': (USERS, 'Actualizar un usuario y preservar el último administrador', 'users.write', out.UserView, (404, 409, 422), USER_EXAMPLE),
    'roles': (ROLES_TAG, 'Listar roles y catálogo de permisos', 'roles.manage', out.RoleCatalog, (), None),
    'set_permissions': (ROLES_TAG, 'Actualizar los permisos de un rol', 'roles.manage', out.Message, (409, 422), {'permissions': ['clients.read']}),
    'create_role': (ROLES_TAG, 'Crear un rol personalizado', 'roles.manage', out.RoleView, (409, 422),
                    {key: value for key, value in ROLE_EXAMPLE.items() if key != 'status'}),
    'read_role': (ROLES_TAG, 'Consultar un rol', 'roles.manage', out.RoleView, (404,), None),
    'update_role': (ROLES_TAG, 'Actualizar un rol', 'roles.manage', out.RoleView, (404, 409, 422), ROLE_EXAMPLE),
    'delete_role': (ROLES_TAG, 'Desactivar un rol', 'roles.manage', out.RoleView, (404, 409), None),
    'postal_lookup': (POSTAL, 'Consultar estados, municipios y colonias por código postal', 'workshops.read', out.PostalCatalog, (404, 422), None),
    'create_workshop': (SHOP, 'Dar de alta un taller desde administración', 'workshops.write', out.WorkshopView, (409, 422), WORKSHOP),
    'list_workshops': (SHOP, 'Listar talleres administrables', 'workshops.read', out.Items[out.WorkshopView], (), None),
    'read_workshop': (SHOP, 'Consultar un taller administrable', 'workshops.read', out.WorkshopView, (404, 422), None),
    'update_workshop': (SHOP, 'Actualizar domicilio o foto de un taller', 'workshops.write', out.WorkshopView, (404, 409, 422), WORKSHOP_EDIT),
    'deactivate_workshop': (SHOP, 'Desactivar un taller y revocar sus sesiones', 'workshops.write', out.WorkshopView, (404, 422), None),
    'reactivate_workshop': (SHOP, 'Reactivar un taller administrable', 'workshops.reactivate', out.WorkshopView, (404, 422), None),
    'workshop_photo': (SHOP, 'Descargar la foto autorizada de un taller', 'workshops.read', FileResponse, (404, 422), None),
    'list_clients': (CLIENT, 'Listar y buscar clientes', 'clients.read', out.Page[out.ClientView], (422, 429), None),
    'new_client': (CLIENT, 'Crear una ficha y confirmar duplicados si corresponde', 'clients.write', out.ClientView, (409, 422, 429), {**CLIENT_EXAMPLE, 'confirm_duplicates': False}),
    'read_client': (CLIENT, 'Consultar la ficha y sus vehículos actuales', 'clients.read', out.ClientDetail, (404, 422, 429), None),
    'update_client': (CLIENT, 'Actualizar los datos de contacto del cliente', 'clients.write', out.ClientView, (404, 422), CLIENT_EXAMPLE),
    'change_status': (CLIENT, 'Cambiar el estado de un cliente', 'clients.write', out.ClientView, (404, 422), {'status': 'suspendido'}),
    'deactivate_client': (CLIENT, 'Desactivar una ficha de cliente', 'clients.deactivate', out.ClientView, (404, 422), None),
    'detect_duplicates': (CLIENT, 'Buscar fichas potencialmente duplicadas', 'clients.write', out.Duplicates, (422, 429), CLIENT_EXAMPLE),
    'register_vehicle': (VEHICLE, 'Registrar un vehículo y su propietario', 'vehicles.write', out.VehicleView, (404, 409, 422), {**VEHICLE_EXAMPLE, 'client_id': 1}),
    'associate_vehicle': (VEHICLE, 'Registrar un vehículo para un cliente indicado', 'vehicles.write', out.VehicleView, (404, 409, 422), VEHICLE_EXAMPLE),
    'own_vehicles': (VEHICLE, 'Listar los vehículos propios como Cliente', 'vehicles.own', out.Page[out.OwnVehicle], (422, 429), None),
    'find_vehicles': (VEHICLE, 'Buscar vehículos por VIN, placa, marca o modelo', 'vehicles.read', out.Page[out.VehicleView], (422, 429), None),
    'read_vehicle': (VEHICLE, 'Consultar un vehículo del taller', 'vehicles.read', out.VehicleView, (404, 422), None),
    'update_vehicle': (VEHICLE, 'Actualizar datos y foto con VIN inmutable', 'vehicles.write', out.VehicleView, (404, 409, 422), VEHICLE_FIELDS),
    'vehicle_photo': (VEHICLE, 'Descargar la foto autorizada de un vehículo', 'vehicles.read', FileResponse, (404, 422), None),
    'deactivate_vehicle': (VEHICLE, 'Desactivar un vehículo', 'vehicles.deactivate', out.VehicleView, (404, 422), None),
    'change_owner': (VEHICLE, 'Cambiar propietario y conservar el historial', 'vehicles.write', out.RelationshipView, (404, 409, 422), {'client_id': 2}),
    'client_vehicles': (VEHICLE, 'Listar vehículos actuales e históricos de un cliente', 'vehicles.read', out.Page[out.OwnedVehicle], (404, 422, 429), None),
    'vehicle_client': (VEHICLE, 'Consultar el propietario actual de un vehículo', 'vehicles.read', out.VehicleClient, (404, 422), None),
    'owner_history': (VEHICLE, 'Listar historial de propietarios', 'vehicles.read', out.Page[out.OwnershipHistory], (404, 422, 429), None),
    'summary': (VEHICLE, 'Consultar resumen de vehículo y disponibilidad', 'vehicles.read', out.VehicleSummary, (404, 422), None),
}

DETAILS = {
    'health': 'Comprueba que el proceso responde.',
    'registration_csrf': 'Envía la cookie HttpOnly registration_csrf y el valor para el encabezado X-CSRF-Token.',
    'register_client': 'Requiere una ficha coincidente y activa. Usa antes el endpoint de CSRF y envía X-CSRF-Token.',
    'register_workshop': 'Envía multipart/form-data y X-CSRF-Token. El taller se activa al confirmar el correo del administrador.',
    'login': 'El desafío dura tres minutos. Si hay varias cuentas válidas, selecciona un taller de la respuesta. Este paso no emite sesión.',
    'verify_login': 'Envía workshop_choice cuando el desafío tenga más de un taller. El navegador recibe refresh (HttpOnly) y csrf al verificar.',
    'refresh': 'Exige la cookie HttpOnly refresh y X-CSRF-Token con el valor de la cookie csrf. El origen debe estar permitido.',
    'logout': 'Exige la cookie HttpOnly refresh y X-CSRF-Token con el valor de la cookie csrf. El origen debe estar permitido.',
    'change_status': 'El permiso clients.deactivate también es necesario si el estado actual o solicitado es inactivo.',
    'reactivate_workshop': 'Con taller inactivo solo su administrador puede reactivar su propio taller.',
    'change_owner': 'Cierra la relación anterior y asocia un cliente activo del mismo taller.',
}


REGISTRATION_CSRF = {'register_client', 'register_workshop'}
SESSION_CSRF = {'refresh', 'logout'}


def operation(name, body=None, *, multipart=False, photo=False, json_body=False):
    tag, summary, access, model, errors, _ = OPERATIONS[name]
    if access in ACCESS_ROLES:
        names = ', '.join(label for code, label in ROLES.items() if code in ACCESS_ROLES[access])
        description = f'Roles permitidos: {names}. Requiere el permiso efectivo `{access}` y respeta el alcance del taller.'
    else:
        description = f'Roles permitidos: {access}.'
    if name in DETAILS:
        description += '\n\n' + DETAILS[name]
    codes = set(errors)
    if access != PUBLIC:
        codes.update((401, 403))
    if name != 'health':
        codes.add(503)
    responses = {
        code: {'description': ERRORS[code][0],
               'content': {'application/json': {
                   'schema': {'type': 'object', 'required': ['detail'], 'properties': {'detail': {
                       'oneOf': [{'type': 'string'}, {'type': 'object'}, {'type': 'array', 'items': {'type': 'object'}}],
                   }}},
                   'example': ERROR_EXAMPLES.get((name, code), ERRORS[code][1]),
               }}}
        for code in sorted(codes)
    }
    options = dict(tags=[tag], operation_id=name, summary=summary, description=description, responses=responses)
    if 429 in responses:
        responses[429]['headers'] = {'Retry-After': {'schema': {'type': 'integer', 'minimum': 1},
                                                     'description': 'Segundos restantes antes de reintentar.'}}
    if body is not None:
        schema = body.model_json_schema()
        content = {}
        if not multipart or json_body:
            content['application/json'] = {'schema': schema}
        if multipart:
            properties = dict(schema['properties'])
            if photo:
                properties['photo'] = {'type': 'string', 'format': 'binary', 'description': 'Imagen JPEG o PNG opcional.'}
            content['multipart/form-data'] = {'schema': {**schema, 'properties': properties}}
        options['openapi_extra'] = {'requestBody': {'required': True, 'content': content}}
    if model is out.OrderPDFResponse:
        options['response_class'] = model
        responses[200] = {'description': 'PDF original autorizado', 'content': {
            'application/pdf': {'schema': {'type': 'string', 'format': 'binary'}},
        }}
    elif model is FileResponse:
        options['response_class'] = FileResponse
        responses[200] = {'description': 'Imagen autorizada', 'content': {
            media: {'schema': {'type': 'string', 'format': 'binary'}} for media in ('image/jpeg', 'image/png')
        }}
    else:
        options['response_model'] = model
    return options


def enrich_schema(schema):
    schemes = schema.setdefault('components', {}).setdefault('securitySchemes', {})
    schemes.update({
        'RefreshCookie': {'type': 'apiKey', 'in': 'cookie', 'name': 'refresh', 'description': 'Cookie HttpOnly emitida al iniciar o renovar sesión.'},
        'RegistrationCookie': {'type': 'apiKey', 'in': 'cookie', 'name': 'registration_csrf',
                               'description': 'Cookie HttpOnly emitida por GET /api/auth/register/csrf.'},
        'CSRF': {'type': 'apiKey', 'in': 'header', 'name': 'X-CSRF-Token',
                 'description': 'Valor de csrf para sesión o csrf_token devuelto por el endpoint de registro.'},
    })
    for path in schema['paths'].values():
        for endpoint in path.values():
            name = endpoint['operationId']
            body = OPERATIONS[name][5]
            if body is not None:
                for media in endpoint['requestBody']['content'].values():
                    media['example'] = body
            if name in SESSION_CSRF | REGISTRATION_CSRF:
                cookie = 'RefreshCookie' if name in SESSION_CSRF else 'RegistrationCookie'
                endpoint['security'] = [{cookie: [], 'CSRF': []}]
            validation = endpoint['responses'].get('422')
            if validation:
                validation['content']['application/json'].setdefault('example', ERRORS[422][1])
            for parameter in endpoint.get('parameters', []):
                if parameter['in'] == 'path':
                    parameter['example'] = (1 if parameter['schema'].get('type') == 'integer'
                                            else '42800' if parameter['name'] == 'code' else TOKEN)
    return schema
