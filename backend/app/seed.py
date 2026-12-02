"""python -m app.seed: idempotente; ejecutar después de alembic upgrade head."""
from sqlalchemy import select
from .config import settings
from .database import SessionLocal
from .models import Role, Workshop, User, Grant, Audit
from .security import digest, passwords, validate_password
from .role_service import ensure_base_roles
from .validation import normalize_name

# Huella de la credencial de ejemplo de las versiones anteriores.
LEGACY_EXAMPLE_DIGEST = '240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9'

def seed(db):
    workshop = db.scalar(select(Workshop).where(Workshop.slug == settings.seed_workshop_slug))
    if workshop is None:
        workshop = Workshop(slug=settings.seed_workshop_slug, name=settings.seed_workshop_name, normalized_name=normalize_name(settings.seed_workshop_name))
        db.add(workshop); db.flush()
    base_roles = ensure_base_roles(db, workshop.id)
    email = str(settings.seed_admin_email).lower()
    admin = db.scalar(select(User).where(User.workshop_id == workshop.id, User.email == email))
    if admin is None:
        if settings.seed_admin_password is None:
            raise ValueError('Configura SEED_ADMIN_PASSWORD en .env')
        password = settings.seed_admin_password.get_secret_value()
        validate_password(password)
        if (password.casefold().startswith(('change', 'replace', 'example', 'ejemplo'))
                or digest(password.casefold()) == LEGACY_EXAMPLE_DIGEST):
            raise ValueError('Reemplaza SEED_ADMIN_PASSWORD antes de ejecutar el seed')
        admin = User(workshop_id=workshop.id, name='Administrador inicial', email=email,
                     role=base_roles['admin'].id, password_hash=passwords.hash(password), active=True)
        db.add(admin); db.flush()
        db.add(Audit(workshop_id=workshop.id, actor_id=None, action='seed.admin.created', target=str(admin.id)))
    elif admin.role_code != 'admin' or not admin.active:
        raise ValueError('La cuenta existente no es administrador activo; el seed no la sobrescribe')
    # Repetir el seed no cambia contraseñas, permisos modificados ni usuarios existentes.
    return admin.id

def main():
    with SessionLocal.begin() as db: seed(db)
    print('Seed completado: seis roles y administrador del taller de ejemplo')

if __name__ == '__main__': main()
