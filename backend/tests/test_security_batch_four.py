from conftest import authenticate, provision_code
import re
import ssl
from importlib.metadata import version
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from packaging.requirements import Requirement
from packaging.version import Version
from pydantic import ValidationError

from app import main
from app.config import Settings, settings


BACKEND = Path(__file__).resolve().parents[1]


def make_settings(**values):
    return Settings(_env_file=None, db_password='db-value-for-fixtures',
                    jwt_secret='fixtures-config-jwt-abcdefghijklmnopqrstuvwxyz', **values)


@pytest.mark.parametrize(('secure', 'starttls'), [(False, True), (True, False), (False, False)])
def test_production_rejects_insecure_transport_configuration(monkeypatch, secure, starttls):
    monkeypatch.setenv('APP_ENV', 'production')
    with pytest.raises(ValidationError, match='COOKIE_SECURE=true y SMTP_STARTTLS=true') as error:
        make_settings(cookie_secure=secure, smtp_starttls=starttls)
    assert 'db-value-for-fixtures' not in str(error.value)


@pytest.mark.parametrize('origin', ['http://taller.example.com', 'https://', 'https://[invalid'])
def test_production_rejects_web_origin_without_valid_https(origin):
    with pytest.raises(ValueError, match='WEB_ORIGIN válido con HTTPS'):
        make_settings(app_env='production', cookie_secure=True, smtp_starttls=True, web_origin=origin)


def test_openapi_is_available_only_in_development(monkeypatch):
    monkeypatch.setenv('APP_ENV', 'development')
    development = make_settings(cookie_secure=False, smtp_starttls=False)
    monkeypatch.setenv('APP_ENV', 'production')
    origin = 'https://taller.example.com'
    production = make_settings(cookie_secure=True, smtp_starttls=True, web_origin=origin, cors_origins=[origin])
    with TestClient(main.create_api(development)) as dev, TestClient(main.create_api(production)) as prod:
        for path in ('/openapi.json', '/docs', '/redoc'):
            assert dev.get(path).status_code == 200
            assert prod.get(path).status_code == 404
    monkeypatch.setenv('APP_ENV', 'invalid')
    with pytest.raises(ValidationError):
        make_settings()


def test_production_headers_and_cookie_flags(client, monkeypatch):
    monkeypatch.setattr(settings, 'app_env', 'production')
    monkeypatch.setattr(settings, 'cookie_secure', True)
    response = authenticate(client, 'u1@example.com', provision_code(1))
    assert response.status_code == 200
    assert "frame-ancestors 'none'" in response.headers['Content-Security-Policy']
    assert response.headers['X-Frame-Options'] == 'DENY'
    assert response.headers['X-Content-Type-Options'] == 'nosniff'
    assert response.headers['Referrer-Policy'] == 'no-referrer'
    assert response.headers['Strict-Transport-Security'] == 'max-age=31536000'
    cookies = response.headers.get_list('set-cookie')
    refresh = next(cookie for cookie in cookies if cookie.startswith('refresh='))
    assert 'HttpOnly' in refresh and 'Secure' in refresh and 'SameSite=strict' in refresh
    monkeypatch.setattr(settings, 'app_env', 'development')
    development = client.get('/openapi.json')
    assert 'Strict-Transport-Security' not in development.headers


def test_starttls_validates_certificates_before_sending(monkeypatch):
    monkeypatch.setattr(settings, 'smtp_starttls', True)
    monkeypatch.setattr(settings, 'smtp_user', '')
    calls = []

    class SMTP:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self, *, context):
            assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
            calls.append('tls_verificado')

        def send_message(self, message):
            calls.append('mensaje')

    monkeypatch.setattr(main.smtplib, 'SMTP', SMTP)
    main.send_auth_mail('pruebas@example.com', 'Mensaje sintético', 'Contenido de prueba')
    assert calls == ['tls_verificado', 'mensaje']


@pytest.mark.parametrize(('package', 'fixed'), [
    ('certifi', '2026.10.18'),
    ('dnspython', '2.9.2'),
    ('opentelemetry-api', '1.45.2'),
])
def test_audited_python_packages_are_at_fixed_versions(package, fixed):
    assert Version(version(package)) >= Version(fixed)


def test_python_and_mysql_are_pinned():
    for filename in ('requirements.txt', 'requirements-load.txt'):
        for line in (BACKEND / filename).read_text().splitlines():
            if not line.strip() or line.startswith(('#', '-r ')):
                continue
            requirement = Requirement(line)
            pins = list(requirement.specifier)
            assert len(pins) == 1 and pins[0].operator == '==' and '*' not in pins[0].version
            if filename == 'requirements.txt' and (not requirement.marker or requirement.marker.evaluate()):
                assert requirement.specifier.contains(version(requirement.name), prereleases=True)
    compose = (BACKEND.parent / 'docker-compose.yml').read_text()
    assert re.search(r'^\s+image: mysql:8\.0\.\d+@sha256:[0-9a-f]{64}$', compose, re.MULTILINE)
