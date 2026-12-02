import hashlib
from pwdlib import PasswordHash
from fastapi import HTTPException
from .password_policy import check_password

passwords = PasswordHash.recommended()
ROLES = {'admin': 'Administrador del taller', 'receptionist': 'Recepcionista', 'advisor': 'Asesor de servicio', 'technician': 'Técnico', 'client': 'Cliente', 'system': 'Sistema'}
ADMIN = frozenset({'admin'})
STAFF = ADMIN | {'receptionist'}
VEHICLE_READERS = STAFF | {'advisor', 'technician'}
ACCESS_ROLES = {
    'users.read': ADMIN, 'users.write': ADMIN, 'roles.manage': ADMIN,
    'clients.read': STAFF, 'clients.write': STAFF, 'clients.deactivate': ADMIN,
    'vehicles.read': VEHICLE_READERS, 'vehicles.write': STAFF, 'vehicles.deactivate': ADMIN,
    'vehicles.own': frozenset({'client'}),
    'workshops.read': STAFF, 'workshops.write': STAFF, 'workshops.reactivate': STAFF,
}
ORDER_DEFAULTS = {
    'orders.open': STAFF | {'advisor'},
    'orders.assigned': ADMIN | {'technician'},
    'orders.own': ADMIN | {'client'},
}
PERMISSIONS = [*ACCESS_ROLES, *ORDER_DEFAULTS]
DEFAULTS = {
    role: [permission for permission, roles in (ACCESS_ROLES | ORDER_DEFAULTS).items() if role in roles]
    for role in ROLES
}


def configurable_permissions(role):
    return [permission for permission, roles in ACCESS_ROLES.items() if role in roles] + list(ORDER_DEFAULTS)


def digest(value): return hashlib.sha256(value.encode()).hexdigest()
def validate_password(value):
    try: check_password(value)
    except ValueError as error: raise HTTPException(422, str(error))
    return value
