import pytest
from pydantic import ValidationError
from sqlalchemy import select
from app.main import NewUser, EditUser, ResetInput, PasswordInput, now
from app.models import Reset, User
from app.security import passwords, digest
from app import database
from conftest import signin
from datetime import timedelta

@pytest.mark.parametrize('length,valid',[(5,False),(6,True),(8,True),(9,False)])
def test_password_boundaries_in_all_schemas(length,valid):
    value='a'*length
    examples=[(NewUser,dict(name='Nuevo',email='new@example.com',role='technician',password=value)),
              (EditUser,dict(name='Nuevo',email='new@example.com',role='technician',password=value)),
              (ResetInput,dict(token='token-con-longitud-valida-123',password=value)),
              (PasswordInput,dict(current_password='old',password=value))]
    for model,payload in examples:
        if valid: assert model.model_validate(payload).password==value
        else:
            with pytest.raises(ValidationError,match='entre 6 y 8 caracteres'): model.model_validate(payload)

@pytest.mark.parametrize('length,valid',[(5,False),(6,True),(8,True),(9,False)])
def test_password_boundaries_through_endpoints(client,length,valid):
    headers=signin(client);value='a'*length
    created=client.post('/api/users',headers=headers,json=dict(name='Nuevo',email='new@example.com',role='technician',password=value))
    assert created.status_code==(201 if valid else 422)
    edited=client.put('/api/users/2',headers=headers,json=dict(name='Cliente',email='u2@example.com',role='client',active=True,password=value))
    assert edited.status_code==(200 if valid else 422)
    with database.SessionLocal.begin() as db:
        db.add(Reset(user_id=2,token_hash=digest('token-con-longitud-valida-123'),expires_at=now()+timedelta(minutes=5)))
    reset=client.post('/api/auth/reset-password',json=dict(token='token-con-longitud-valida-123',password=value))
    assert reset.status_code==(204 if valid else 422)
    changed=client.put('/api/me/password',headers=headers,json=dict(current_password='Clave123',password=value))
    assert changed.status_code==(204 if valid else 422)
    if not valid:
        assert 'entre 6 y 8 caracteres' in changed.text
    else:
        with database.SessionLocal() as db:
            assert passwords.verify(value,db.get(User,1).password_hash)
@pytest.mark.parametrize('length,valid',[(5,False),(6,True),(8,True),(9,False)])
def test_seed_admin_password_boundaries(monkeypatch,length,valid):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from pydantic import SecretStr
    from fastapi import HTTPException
    from app.models import Base
    from app.seed import seed
    from app.config import settings
    engine=create_engine('sqlite://')
    Base.metadata.create_all(engine)
    factory=sessionmaker(engine)
    monkeypatch.setattr(settings,'seed_admin_password',SecretStr('a'*length))
    if valid:
        with factory.begin() as db:
            uid=seed(db)
            assert passwords.verify('a'*length,db.get(User,uid).password_hash)
    else:
        with pytest.raises(HTTPException):
            with factory.begin() as db: seed(db)
    engine.dispose()
