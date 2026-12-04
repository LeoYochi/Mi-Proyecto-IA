import asyncio
from io import BytesIO
from pathlib import Path

import pytest
from fastapi import HTTPException
from PIL import Image, __version__ as pillow_version
from pydantic import SecretStr
from starlette.datastructures import Headers, UploadFile

from app import database, files, request_limits, seed
from app.config import settings


def test_photo_decoder_limits_both_opens_to_jpeg_and_png(monkeypatch):
    assert int(pillow_version.split('.')[0]) >= 13
    buffer = BytesIO()
    Image.new('RGB', (10, 10)).save(buffer, format='PNG')
    buffer.seek(0)
    upload = UploadFile(buffer, filename='foto.png', headers=Headers({'content-type': 'image/png'}))
    original = Image.open
    formats_seen = []

    def track(stream, *args, **kwargs):
        formats_seen.append(kwargs.get('formats'))
        return original(stream, *args, **kwargs)

    monkeypatch.setattr(files.Image, 'open', track)
    assert files.verified_photo(upload)[1] == '.png'
    assert formats_seen == [('JPEG', 'PNG'), ('JPEG', 'PNG')]


@pytest.mark.parametrize(('declared', 'chunks', 'status'), [
    (b'5', (), 413),
    (None, (b'abc', b'de'), 413),
    (b'4', (b'abc', b'de'), 413),
    (None, None, 408),
])
def test_body_limit_stops_request_before_multipart_parser(monkeypatch, declared, chunks, status):
    monkeypatch.setattr(settings, 'photo_max_bytes', 4)
    monkeypatch.setattr(request_limits, 'MULTIPART_OVERHEAD_BYTES', 0)
    monkeypatch.setattr(request_limits, 'BODY_TIMEOUT_SECONDS', 0.01)
    messages = []
    reads = 0

    async def downstream(scope, receive, send):
        pytest.fail('El parser no debe recibir un cuerpo rechazado')

    async def receive():
        nonlocal reads
        reads += 1
        if chunks is None:
            await asyncio.sleep(1)
        chunk = chunks[reads - 1]
        return {'type': 'http.request', 'body': chunk, 'more_body': reads < len(chunks)}

    async def send(message):
        messages.append(message)

    headers = [(b'content-type', b'multipart/form-data; boundary=test')]
    if declared is not None:
        headers.append((b'content-length', declared))
    asyncio.run(request_limits.RequestBodyLimit(downstream)(
        {'type': 'http', 'method': 'POST', 'headers': headers}, receive, send,
    ))
    assert messages[0]['status'] == status
    if not chunks:
        assert reads == (0 if declared else 1)


def test_validation_response_omits_sensitive_input(client):
    invalid = 'sintetico-valor-invalido'
    response = client.post('/api/auth/totp/confirm', json={'token': 'corto', 'code': invalid})
    assert response.status_code == 422
    assert invalid not in response.text and 'corto' not in response.text
    errors = response.json()['detail']
    assert {error['loc'][-1] for error in errors} == {'token', 'code'}
    assert all(set(error) == {'loc', 'type', 'msg'} for error in errors)


def test_seed_rejects_example_password_and_keeps_example_config_empty(client, monkeypatch):
    example_path = Path(__file__).resolve().parents[1] / '.env.example'
    assert 'SEED_ADMIN_PASSWORD=' in example_path.read_text(encoding='utf-8').splitlines()
    monkeypatch.setattr(settings, 'seed_workshop_slug', 'seed-prueba')
    monkeypatch.setattr(settings, 'seed_admin_password', SecretStr('Ejemplo1'))
    with pytest.raises(ValueError, match='Reemplaza SEED_ADMIN_PASSWORD'):
        with database.SessionLocal.begin() as db:
            seed.seed(db)


def test_seed_enforces_current_policy(client, monkeypatch):
    monkeypatch.setattr(settings, 'seed_workshop_slug', 'seed-prueba')
    monkeypatch.setattr(settings, 'seed_admin_password', SecretStr('abcde'))
    with pytest.raises(HTTPException, match='entre 6 y 8 caracteres'):
        with database.SessionLocal.begin() as db:
            seed.seed(db)
