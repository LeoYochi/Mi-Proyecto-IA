"""Issue an enrollment authorization from a trusted operator terminal."""

import argparse
import secrets
import sys
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from .config import settings
from .database import SessionLocal
from .main import account_enabled, now, totp_cipher
from .models import Audit, AuthenticatorEnrollment, User, Workshop
from .security import digest
from .totp import encrypt_secret, generate_secret


def issue_authorization(db, cipher, workshop_slug: str, email: str) -> str:
    workshop = db.scalar(select(Workshop).where(Workshop.slug == workshop_slug).with_for_update())
    if workshop is None:
        raise ValueError('Cuenta no disponible en ese taller')
    user = db.scalar(select(User).where(
        User.workshop_id == workshop.id, User.email == email.strip().lower(),
    ).with_for_update())
    if not user or not account_enabled(db, user) or (workshop.status != 'activo' and user.role_code != 'admin'):
        raise ValueError('Cuenta no disponible en ese taller')

    token = secrets.token_urlsafe(32)
    enrollment = db.get(AuthenticatorEnrollment, user.id)
    if enrollment is None:
        enrollment = AuthenticatorEnrollment(user_id=user.id)
        db.add(enrollment)
    enrollment.token_hash = digest(token)
    enrollment.encrypted_secret = encrypt_secret(cipher, user.id, generate_secret())
    enrollment.expires_at = now() + timedelta(minutes=15)
    enrollment.revealed = False
    db.add(Audit(action='totp.enrollment.authorized', workshop_id=workshop.id, target=str(user.id)))
    return token


def main():
    parser = argparse.ArgumentParser(description='Autorizar un autenticador tras verificar la identidad fuera de la aplicación.')
    parser.add_argument('--workshop', required=True, help='Slug del taller')
    parser.add_argument('--email', required=True, help='Correo de la cuenta verificada')
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.exit(1, 'Ejecuta este comando en una terminal interactiva sin redirección.\n')
    if input('¿Verificaste presencialmente o por un canal independiente la identidad del titular? [si/NO] ').strip().lower() != 'si':
        parser.exit(1, 'Identidad sin verificar.\n')
    try:
        cipher = totp_cipher(settings)
        with SessionLocal.begin() as db:
            token = issue_authorization(db, cipher, args.workshop, args.email)
    except (HTTPException, ValueError):
        parser.exit(1, 'Verifica la cuenta, el taller y TOTP_ENCRYPTION_KEY.\n')
    except SQLAlchemyError:
        parser.exit(1, 'La autorización no se pudo guardar. Verifica la conexión y la migración.\n')
    print('Entrega esta autorización al titular por el canal independiente verificado. Vigencia: 15 minutos.')
    print(token)


if __name__ == '__main__':
    main()
