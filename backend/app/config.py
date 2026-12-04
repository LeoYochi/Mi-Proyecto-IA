from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from pydantic import EmailStr, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_ORIGINS = ['http://localhost:5173', 'http://127.0.0.1:5173']
EXAMPLE_PREFIXES = (
    'replace', 'change', 'example', 'ejemplo', 'placeholder', 'your_', 'your-', 'synthetic', 'test-', 'dummy',
    'reemplaza', 'cambia_', 'todo', '<',
)


class Settings(BaseSettings):
    app_env: Literal['development', 'production'] = 'development'
    enable_docs: bool = False
    db_host: str = '127.0.0.1'
    db_port: int = Field(default=3307, ge=1, le=65535)
    db_user: str = 'm01'
    db_password: SecretStr
    db_name: str = Field(default='taller', pattern=r'^[A-Za-z0-9_]+$')
    jwt_secret: SecretStr
    totp_encryption_key: SecretStr | None = None
    auth_max_failures: int = Field(default=5, ge=1, le=100)
    auth_lock_minutes: int = Field(default=15, ge=1, le=1440)
    auth_ip_max_requests: int = Field(default=30, ge=1, le=10000)
    auth_ip_window_minutes: int = Field(default=15, ge=1, le=1440)
    cors_origins: list[str] = Field(default_factory=lambda: DEV_ORIGINS.copy())
    web_origin: str = 'http://localhost:5173'
    login_workshop_slug: str | None = None
    cookie_secure: bool = True
    upload_dir: Path = Path(__file__).resolve().parents[1] / 'uploads' / 'workshops'
    photo_max_bytes: int = 5 * 1024 * 1024
    order_evidence_request_max_bytes: int = Field(default=25 * 1024 * 1024, ge=1)
    signed_pdf_max_bytes: int = Field(default=20 * 1024 * 1024, ge=1, le=30 * 1024 * 1024)
    smtp_host: str = 'localhost'
    smtp_port: int = 1025
    smtp_user: str = ''
    smtp_password: SecretStr = SecretStr('')
    smtp_starttls: bool = False
    mail_from: str = 'identidad@taller.local'
    seed_workshop_slug: str = 'taller-ejemplo'
    seed_workshop_name: str = 'Taller de ejemplo'
    seed_admin_email: EmailStr = 'admin@example.com'
    seed_admin_password: SecretStr | None = None
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / '.env',
        env_file_encoding='utf-8', extra='ignore', hide_input_in_errors=True)

    @model_validator(mode='after')
    def secure_production(self):
        if self.app_env == 'development':
            self.cookie_secure = False
            self.cors_origins = DEV_ORIGINS.copy()
            return self
        if not self.cookie_secure or not self.smtp_starttls:
            raise ValueError('APP_ENV=production requiere COOKIE_SECURE=true y SMTP_STARTTLS=true')
        if not self.is_https_origin(self.web_origin.removesuffix('/')):
            raise ValueError('APP_ENV=production requiere un WEB_ORIGIN válido con HTTPS')
        self.web_origin = self.web_origin.removesuffix('/')
        if 'cors_origins' not in self.model_fields_set:
            self.cors_origins = [self.web_origin]
        if not self.cors_origins or any(not self.is_https_origin(value) for value in self.cors_origins):
            raise ValueError('APP_ENV=production requiere orígenes HTTPS explícitos en CORS_ORIGINS')
        secrets = {'DB_PASSWORD': self.db_password, 'JWT_SECRET': self.jwt_secret}
        if self.smtp_user or self.smtp_password.get_secret_value():
            secrets['SMTP_PASSWORD'] = self.smtp_password
        if self.seed_admin_password is not None and self.seed_admin_password.get_secret_value():
            secrets['SEED_ADMIN_PASSWORD'] = self.seed_admin_password
        for name, secret in secrets.items():
            value = secret.get_secret_value().strip().lower()
            if not value or value.startswith(EXAMPLE_PREFIXES) or value in {
                'password', 'password123', 'admin', 'root', 'secret', '123456', '12345678',
            }:
                raise ValueError(f'APP_ENV=production requiere un valor propio para {name}')
        return self

    @staticmethod
    def is_https_origin(value):
        try:
            parts = urlsplit(value)
            return (parts.scheme == 'https' and bool(parts.hostname) and parts.username is None
                    and parts.port != 0 and not any(char.isspace() or char in '*\\?#' for char in value)
                    and not (parts.path or parts.query or parts.fragment))
        except ValueError:
            return False

    @field_validator('jwt_secret')
    @classmethod
    def strong_secret(cls, value):
        raw = value.get_secret_value()
        if len(raw) < 32 or raw.lower().startswith(('replace', 'change')):
            raise ValueError('JWT_SECRET requiere un secreto aleatorio de al menos 32 caracteres')
        return value

settings = Settings()
