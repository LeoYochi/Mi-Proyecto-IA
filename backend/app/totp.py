"""TOTP credentials and transactional replay protection."""

import re
from datetime import datetime, timezone
from hmac import compare_digest

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import update
from sqlalchemy.orm import Session

from .models import UserAuthenticator


def generate_secret() -> str:
    return pyotp.random_base32()


def encrypt_secret(cipher: Fernet, user_id: int, secret: str) -> bytes:
    return cipher.encrypt(f'{user_id}:{secret}'.encode('ascii'))


def decrypt_secret(cipher: Fernet, user_id: int, encrypted: bytes) -> str | None:
    try:
        owner, secret = cipher.decrypt(encrypted).decode('ascii').split(':', 1)
    except (InvalidToken, ValueError):
        return None
    return secret if owner == str(user_id) else None


def matching_step(secret: str, code: str, at: datetime) -> int | None:
    """Accept the current 30-second step or one preceding step."""
    if not re.fullmatch(r'[0-9]{6}', code):
        return None
    clock = at.replace(tzinfo=timezone.utc) if at.tzinfo is None else at
    totp = pyotp.TOTP(secret, digits=6, interval=30)
    step = totp.timecode(clock)
    for candidate in (step, step - 1):
        if candidate >= 0 and compare_digest(totp.generate_otp(candidate), code):
            return candidate
    return None


def consume_code(db: Session, cipher: Fernet, user_id: int, code: str, at: datetime) -> bool:
    """Consume a code in the same transaction as the caller's session creation."""
    credential = db.get(UserAuthenticator, user_id)
    if credential is None:
        return False
    secret = decrypt_secret(cipher, user_id, credential.encrypted_secret)
    if secret is None:
        return False
    step = matching_step(secret, code, at)
    if step is None or step <= credential.last_accepted_step:
        return False
    result = db.execute(
        update(UserAuthenticator)
        .where(
            UserAuthenticator.user_id == user_id,
            UserAuthenticator.encrypted_secret == credential.encrypted_secret,
            UserAuthenticator.last_accepted_step < step,
        )
        .values(last_accepted_step=step)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 1:
        db.expire(credential, ['last_accepted_step'])
        return True
    return False
