"""Política única compartida con la SPA."""
import json
from pathlib import Path
from typing import Annotated
from pydantic import BeforeValidator, Field
from pydantic_core import PydanticCustomError

POLICY = json.loads((Path(__file__).resolve().parents[2] / 'config' / 'password-policy.json').read_text(encoding='utf-8-sig'))
MIN_LENGTH, MAX_LENGTH = POLICY['minLength'], POLICY['maxLength']

def check_password(value):
    if isinstance(value, str) and not MIN_LENGTH <= len(value) <= MAX_LENGTH:
        raise PydanticCustomError('password_length', 'La contraseña debe tener entre {minimum} y {maximum} caracteres', {'minimum':MIN_LENGTH,'maximum':MAX_LENGTH})
    return value

Password = Annotated[str, BeforeValidator(check_password), Field(min_length=MIN_LENGTH, max_length=MAX_LENGTH)]
