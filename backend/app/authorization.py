from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session as DBSession

from .models import Audit, Grant, User
from .security import ACCESS_ROLES


def require_permission(db: DBSession, user: User, permission: str):
    if user.role_code not in ACCESS_ROLES[permission] or db.get(
        Grant, (user.workshop_id, user.role, permission)
    ) is None:
        raise HTTPException(403, 'Tu rol no permite realizar esta acción')


def permission_dependency(db_dependency, current_dependency, *, audit_admin_denials=False):
    DB = Annotated[DBSession, Depends(db_dependency)]
    Current = Annotated[User, Depends(current_dependency)]

    def permit(permission):
        def authorize(user: Current, db: DB):
            try:
                require_permission(db, user, permission)
            except HTTPException:
                if audit_admin_denials:
                    db.add(Audit(action='access.denied', actor_id=user.id, workshop_id=user.workshop_id))
                    db.commit()
                raise
            return user

        return Annotated[User, Depends(authorize)]

    return permit
