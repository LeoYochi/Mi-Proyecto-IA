from conftest import authenticate, provision_code
from secrets import token_urlsafe

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import database, main
from app.api_contract import TAGS
from app.config import Settings, settings
from app.models import User
from app.role_service import role_for

ORIGIN = 'https://taller.example.com'
PROFILE = {
    'app_env': 'production', 'web_origin': ORIGIN, 'cors_origins': [ORIGIN],
    'cookie_secure': True, 'smtp_starttls': True, 'smtp_user': '', 'smtp_password': '',
    'seed_admin_password': None,
}


def production(**values):
    config = PROFILE | {'db_password': token_urlsafe(24), 'jwt_secret': token_urlsafe(48)} | values
    return Settings(_env_file=None, **config)


def test_openapi_covers_all_api_endpoints_with_examples(client):
    response = client.get('/openapi.json')
    assert response.status_code == 200
    schema = response.json()
    assert {'title', 'description', 'version', 'contact'} <= schema['info'].keys()
    assert schema['tags'] == TAGS
    operations = {(path, method.upper()): item for path, path_items in schema['paths'].items()
                  for method, item in path_items.items()}
    assert set(operations) == {
        (route.path, method) for route in main.api_router.routes for method in route.methods
    }
    for endpoint in operations.values():
        assert endpoint['tags'][0] in {tag['name'] for tag in TAGS}
        assert endpoint['summary'] and 'Roles permitidos:' in endpoint['description']
        for status, response in endpoint['responses'].items():
            if status in {'401', '403', '404', '409', '422'}:
                assert 'example' in response['content']['application/json']
        for media in endpoint.get('requestBody', {}).get('content', {}).values():
            assert 'example' in media
    assert operations['/api/auth/refresh', 'POST']['security'] == [{'RefreshCookie': [], 'CSRF': []}]
    assert operations['/api/auth/register/workshop', 'POST']['security'] == [{'RegistrationCookie': [], 'CSRF': []}]
    assert operations['/api/me', 'GET']['security'] == [{'BearerAuth': []}]
    assert client.get('/api/health').json() == {'status': 'ok'}


def test_swagger_development_defaults_and_production_opt_in():
    development = Settings(_env_file=None, db_password=token_urlsafe(24), jwt_secret=token_urlsafe(48),
                           app_env='development', cookie_secure=True, cors_origins=['https://example.com'])
    with TestClient(main.create_api(development)) as client:
        assert 'SwaggerUIBundle' in client.get('/docs').text
        assert 'Secure' not in client.get('/api/auth/register/csrf').headers['set-cookie']
        allowed = client.get('/api/health', headers={'Origin': 'http://localhost:5173'})
        assert allowed.headers['access-control-allow-origin'] == 'http://localhost:5173'
        denied = client.get('/api/health', headers={'Origin': 'https://example.com'})
        assert 'access-control-allow-origin' not in denied.headers
    with TestClient(main.create_api(production(enable_docs=False)), base_url=ORIGIN) as client:
        assert client.get('/docs').status_code == 404
        assert client.get('/openapi.json').status_code == 404


def test_development_swagger_can_try_cookie_based_operations(client):
    source = 'http://localhost:8000'
    csrf_token = client.get(f'{source}/api/auth/register/csrf').json()['csrf_token']
    response = client.post(f'{source}/api/auth/register', json={}, headers={
        'Origin': source, 'X-CSRF-Token': csrf_token,
    })
    assert response.status_code == 422


def test_production_docs_require_live_admin_session(client, monkeypatch):
    config = production(enable_docs=True, totp_encryption_key=settings.totp_encryption_key)
    monkeypatch.setattr(main, 'settings', config)
    with TestClient(main.create_api(config), base_url=ORIGIN) as browser:
        paths = ('/docs', '/openapi.json')
        assert [browser.get(path).status_code for path in paths] == [401, 401]
        member = authenticate(browser, 'u2@example.com', provision_code(2))
        assert member.status_code == 200
        assert [browser.get(path).status_code for path in paths] == [401, 401]
        admin = authenticate(browser, 'u1@example.com', provision_code(1))
        assert admin.status_code == 200
        scoped_cookies = [item for item in admin.headers.get_list('set-cookie') if item.startswith(main.DOCS_COOKIE)]
        assert len(scoped_cookies) == 2
        assert all('HttpOnly' in item and 'Secure' in item and 'SameSite=strict' in item for item in scoped_cookies)
        for path in paths:
            assert any(f'Path={path};' in item for item in scoped_cookies)
        swagger = browser.get('/docs')
        assert swagger.status_code == 200
        assert 'SwaggerUIBundle' in swagger.text
        assert "'nonce-" in swagger.headers['content-security-policy']
        assert browser.get('/openapi.json').status_code == 200
        assert browser.get('/api/me').status_code == 401
        assert authenticate(browser, 'u2@example.com', provision_code(2)).status_code == 200
        assert [browser.get(path).status_code for path in paths] == [401, 401]
        assert authenticate(browser, 'u1@example.com', provision_code(1)).status_code == 200
        with database.SessionLocal.begin() as db:
            admin_user = db.get(User, 1)
            admin_user.role = role_for(db, admin_user.workshop_id, 'receptionist').id
        assert [browser.get(path).status_code for path in paths] == [403, 403]
        csrf = browser.cookies['csrf']
        assert browser.post('/api/auth/logout', headers={'Origin': ORIGIN, 'X-CSRF-Token': csrf}).status_code == 204
        assert [browser.get(path).status_code for path in paths] == [401, 401]


@pytest.mark.parametrize(('value', 'message'), [
    ({'db_password': ''}, 'DB_PASSWORD'),
    ({'db_password': 'CHANGE_ME_RANDOM_DB_PASSWORD'}, 'DB_PASSWORD'),
    ({'jwt_secret': 'example-' + 'x' * 32}, 'JWT_SECRET'),
    ({'smtp_user': 'mailer'}, 'SMTP_PASSWORD'),
    ({'seed_admin_password': 'ejemplo1'}, 'SEED_ADMIN_PASSWORD'),
])
def test_production_rejects_example_or_blank_secrets(value, message):
    with pytest.raises(ValidationError, match=message):
        production(**value)


@pytest.mark.parametrize('missing', ['DB_PASSWORD', 'JWT_SECRET'])
def test_production_rejects_missing_required_secret(monkeypatch, missing):
    monkeypatch.delenv(missing, raising=False)
    secrets = {name.lower(): token_urlsafe(48) for name in ('DB_PASSWORD', 'JWT_SECRET') if name != missing}
    with pytest.raises(ValidationError, match=missing.lower()):
        Settings(_env_file=None, **PROFILE, **secrets)
