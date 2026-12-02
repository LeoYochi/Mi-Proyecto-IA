from sqlalchemy import URL, create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import Request, HTTPException
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from .config import settings
from .audit_session import AuditedSession
from .models import Audit

# URL.create conserva correctamente caracteres especiales en la contraseña.
database_url = URL.create(
    'mysql+pymysql', username=settings.db_user,
    password=settings.db_password.get_secret_value(),
    host=settings.db_host, port=settings.db_port, database=settings.db_name,
    query={'charset': 'utf8mb4'})
engine = create_engine(database_url, pool_pre_ping=True, pool_recycle=1800,
                       connect_args={'connect_timeout': 10}, echo=False)
SessionLocal = sessionmaker(bind=engine, class_=AuditedSession, autoflush=False, expire_on_commit=False)

def db_session(request: Request):
    with SessionLocal() as db:
        if request is not None and hasattr(request.state, 'correlation_id'):
            db.info['correlation_id'] = request.state.correlation_id
        try:
            yield db
        except (HTTPException, RequestValidationError) as error:
            db.rollback()
            # Registrar también acciones rechazadas sin incluir cuerpo ni secretos.
            try:
                db.add(Audit(actor_id=getattr(request.state, 'actor_id', None),
                             workshop_id=getattr(request.state, 'workshop_id', None),
                             action=f'http.rejected.{getattr(error, "status_code", 422)}',
                             target=f'{request.method} {request.url.path}'[:120]))
                db.commit()
            except SQLAlchemyError:
                db.rollback()
            raise
        except Exception:
            db.rollback()
            raise
        # Cada operación confirma explícitamente su transacción.
        # El context manager revierte lo pendiente y cierra la sesión.
