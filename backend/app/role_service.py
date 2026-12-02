import uuid
from fastapi import HTTPException
from sqlalchemy import select
from .models import Role, Grant
from .security import ROLES, DEFAULTS
from .validation import normalize_name

def role_for(db, workshop_id, value, active=True):
    role = db.scalar(select(Role).where(Role.workshop_id == workshop_id, (Role.id == value) | (Role.system_code == value)))
    if not role or (active and role.status != 'activo'):
        raise HTTPException(422, 'Rol inexistente, inactivo o ajeno al taller')
    return role

def ensure_base_roles(db, workshop_id):
    result = {}
    for code, name in ROLES.items():
        role = db.scalar(select(Role).where(Role.workshop_id == workshop_id, Role.system_code == code))
        if role is None:
            role_id = code if db.get(Role, code) is None else uuid.uuid4().hex
            role = Role(id=role_id, workshop_id=workshop_id, system_code=code,
                        name=name, normalized_name=normalize_name(name), status='activo')
            db.add(role); db.flush()
            for permission in DEFAULTS[code]: db.add(Grant(workshop_id=workshop_id, role=role.id, permission=permission))
        result[code] = role
    return result

def role_view(role, permissions=None):
    return dict(id=role.id, name=role.name, description=role.description,
                status=role.status, system_code=role.system_code,
                permissions=permissions or [])
