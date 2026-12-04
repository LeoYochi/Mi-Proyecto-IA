from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import JSON, LargeBinary, Numeric, text
from sqlalchemy.dialects.mysql import LONGBLOB, MEDIUMBLOB
from sqlalchemy import Computed, String, ForeignKey, ForeignKeyConstraint, DateTime, Boolean, Integer, UniqueConstraint, CheckConstraint, Index, MetaData, event, false
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from .validation import client_match_keys

def utcnow(): return datetime.now(timezone.utc).replace(tzinfo=None)
class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        'ix': 'ix_%(table_name)s_%(column_0_name)s',
        'uq': 'uq_%(table_name)s_%(column_0_name)s',
        'fk': 'fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s',
        'pk': 'pk_%(table_name)s'})

class Role(Base):
    __tablename__ = 'roles'
    __table_args__ = (UniqueConstraint('workshop_id', 'normalized_name', name='uq_roles_workshop_name'),
                     UniqueConstraint('workshop_id', 'system_code', name='uq_roles_workshop_code'),
                     CheckConstraint("status IN ('activo','inactivo')", name='ck_roles_status'))
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    workshop_id: Mapped[int] = mapped_column(ForeignKey('workshops.id'), index=True)
    system_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    name: Mapped[str] = mapped_column(String(80))
    normalized_name: Mapped[str] = mapped_column(String(160).with_variant(String(160, collation='utf8mb4_bin'), 'mysql'))
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(8), default='activo')

class Workshop(Base):
    __tablename__ = 'workshops'
    __table_args__ = (CheckConstraint("status IN ('activo','inactivo')", name='ck_workshops_status'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    normalized_name: Mapped[str | None] = mapped_column(String(240).with_variant(String(240, collation='utf8mb4_bin'), 'mysql'), nullable=True, unique=True)
    rfc: Mapped[str | None] = mapped_column(String(13), nullable=True, unique=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True, unique=True)
    street_number: Mapped[str | None] = mapped_column(String(180), nullable=True)
    colony_id: Mapped[int | None] = mapped_column(ForeignKey('colonies.id'), nullable=True)
    photo_filename: Mapped[str | None] = mapped_column(String(40), nullable=True, unique=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', use_alter=True, name='fk_workshops_created_by_users'), nullable=True)
    registered_by_workshop_id: Mapped[int | None] = mapped_column(ForeignKey('workshops.id'), nullable=True)
    status: Mapped[str] = mapped_column(String(8), default='activo')
    last_order_folio: Mapped[int] = mapped_column(Integer, server_default=text('0'))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class User(Base):
    __tablename__ = 'users'
    __table_args__ = (UniqueConstraint('workshop_id', 'email', name='uq_users_workshop_email'),
                     Index('ix_users_email_login', 'email'),
                     UniqueConstraint('workshop_id', 'id', name='uq_users_workshop_id'))
    id: Mapped[int] = mapped_column(primary_key=True)
    workshop_id: Mapped[int] = mapped_column(ForeignKey('workshops.id'), index=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    role: Mapped[str] = mapped_column(ForeignKey('roles.id'))
    role_info: Mapped[Role] = relationship(foreign_keys=[role])
    @property
    def role_code(self): return self.role_info.system_code or self.role
    password_hash: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

class UserAuthenticator(Base):
    __tablename__ = 'user_authenticators'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), primary_key=True, autoincrement=False)
    encrypted_secret: Mapped[bytes] = mapped_column(LargeBinary)
    last_accepted_step: Mapped[int] = mapped_column(Integer)


class LoginChallenge(Base):
    __tablename__ = 'login_challenges'
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    accounts: Mapped[dict] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class AuthenticatorEnrollment(Base):
    __tablename__ = 'authenticator_enrollments'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), primary_key=True, autoincrement=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    encrypted_secret: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revealed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class Session(Base):
    __tablename__ = 'sessions'
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    totp_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    agent: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class Reset(Base):
    __tablename__ = 'password_resets'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used: Mapped[bool] = mapped_column(Boolean, default=False)

class Grant(Base):
    __tablename__ = 'role_permissions'
    workshop_id: Mapped[int] = mapped_column(ForeignKey('workshops.id'), primary_key=True)
    role: Mapped[str] = mapped_column(ForeignKey('roles.id'), primary_key=True)
    permission: Mapped[str] = mapped_column(String(64), primary_key=True)
    s03_backfilled: Mapped[bool] = mapped_column(Boolean, server_default=false())

class Audit(Base):
    __tablename__ = 'audit_events'
    id: Mapped[int] = mapped_column(primary_key=True)
    workshop_id: Mapped[int | None] = mapped_column(ForeignKey('workshops.id'), nullable=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    action: Mapped[str] = mapped_column(String(64))
    target: Mapped[str] = mapped_column(String(120), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class RateBucket(Base):
    __tablename__ = 'rate_buckets'
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    hits: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime)

class State(Base):
    __tablename__ = 'states'
    id: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))

class Municipality(Base):
    __tablename__ = 'municipalities'
    __table_args__ = (UniqueConstraint('state_id', 'code', name='uq_municipality_state_code'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    state_id: Mapped[str] = mapped_column(ForeignKey('states.id'), index=True)
    code: Mapped[str] = mapped_column(String(3))
    name: Mapped[str] = mapped_column(String(120))

class PostalCode(Base):
    __tablename__ = 'postal_codes'
    code: Mapped[str] = mapped_column(String(5), primary_key=True)

class Colony(Base):
    __tablename__ = 'colonies'
    __table_args__ = (UniqueConstraint('postal_code', 'municipality_id', 'source_id', name='uq_colony_source'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    postal_code: Mapped[str] = mapped_column(ForeignKey('postal_codes.code'), index=True)
    municipality_id: Mapped[int] = mapped_column(ForeignKey('municipalities.id'), index=True)
    source_id: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(160))

class Client(Base):
    __tablename__ = 'clients'
    __table_args__ = (UniqueConstraint('workshop_id', 'id', name='uq_clients_workshop_id'),
                     UniqueConstraint('workshop_id', 'user_id', name='uq_clients_user'),
                     ForeignKeyConstraint(['workshop_id', 'user_id'], ['users.workshop_id', 'users.id'], name='fk_clients_tenant_user'),
                     Index('ix_clients_workshop_name_key', 'workshop_id', 'name_key'),
                     Index('ix_clients_workshop_email_key', 'workshop_id', 'email_key'),
                     Index('ix_clients_workshop_phone_key', 'workshop_id', 'phone_key'),
                     CheckConstraint("status IN ('activo','suspendido','inactivo')", name='ck_clients_status'))
    id: Mapped[int] = mapped_column(primary_key=True)
    workshop_id: Mapped[int] = mapped_column(ForeignKey('workshops.id'), index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    name_key: Mapped[str] = mapped_column(String(64), nullable=False)
    email_key: Mapped[str] = mapped_column(String(64), nullable=False)
    phone_key: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(8), default='activo')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

@event.listens_for(Client, 'before_insert')
@event.listens_for(Client, 'before_update')
def update_client_match_keys(mapper, connection, client):
    client.name_key, client.email_key, client.phone_key = client_match_keys(client.name, client.email, client.phone)


class ClientEmailVerification(Base):
    __tablename__ = 'client_email_verifications'
    __table_args__ = (
        ForeignKeyConstraint(['workshop_id', 'client_id'], ['clients.workshop_id', 'clients.id'],
                             name='fk_email_verification_client'),
        ForeignKeyConstraint(['workshop_id', 'user_id'], ['users.workshop_id', 'users.id'],
                             name='fk_email_verification_user'),
    )
    user_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    workshop_id: Mapped[int] = mapped_column(Integer)
    client_id: Mapped[int] = mapped_column(Integer)
    email: Mapped[str] = mapped_column(String(254))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class ClientEmailResend(Base):
    __tablename__ = 'client_email_resends'
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('client_email_verifications.user_id', ondelete='CASCADE'), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class PendingWorkshopRegistration(Base):
    __tablename__ = 'pending_workshop_registrations'
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    rfc: Mapped[str] = mapped_column(String(13), unique=True)
    normalized_name: Mapped[str] = mapped_column(String(240).with_variant(String(240, collation='utf8mb4_bin'), 'mysql'),
                                                unique=True)
    contact_email: Mapped[str] = mapped_column(String(254), unique=True)
    account_email: Mapped[str] = mapped_column(String(254), unique=True)
    account_name: Mapped[str] = mapped_column(String(120))
    workshop_data: Mapped[dict] = mapped_column(JSON)
    filename: Mapped[str | None] = mapped_column(String(255))


class Vehicle(Base):
    __tablename__ = 'vehicles'
    __table_args__ = (UniqueConstraint('system_vin', name='uq_vehicles_system_vin'),
                     UniqueConstraint('workshop_id', 'id', name='uq_vehicles_workshop_id'),
                     UniqueConstraint('vin', name='uq_vehicles_vin'),
                     UniqueConstraint('plate', name='uq_vehicles_plate'),
                     CheckConstraint("status IN ('activo','inactivo')", name='ck_vehicles_status'))
    id: Mapped[int] = mapped_column(primary_key=True)
    foto_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    workshop_id: Mapped[int] = mapped_column(ForeignKey('workshops.id'), index=True)
    plate: Mapped[str] = mapped_column(String(20), nullable=False)
    vin: Mapped[str] = mapped_column(String(17), nullable=False)
    system_vin: Mapped[str] = mapped_column(String(19), nullable=False, index=True)
    brand: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[str] = mapped_column(String(80), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    color: Mapped[str] = mapped_column(String(50), nullable=False)
    mileage: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(8), default='activo')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ClientVehicle(Base):
    __tablename__ = 'client_vehicles'
    __table_args__ = (
        ForeignKeyConstraint(['workshop_id', 'client_id'], ['clients.workshop_id', 'clients.id'], name='fk_ownership_client'),
        ForeignKeyConstraint(['workshop_id', 'vehicle_id'], ['vehicles.workshop_id', 'vehicles.id'], name='fk_ownership_vehicle'),
        UniqueConstraint('active_vehicle_id', name='uq_ownership_current_vehicle'),
        CheckConstraint('ended_at IS NULL OR ended_at >= started_at', name='ck_ownership_dates'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    workshop_id: Mapped[int] = mapped_column(ForeignKey('workshops.id'), index=True)
    client_id: Mapped[int] = mapped_column(Integer, index=True)
    vehicle_id: Mapped[int] = mapped_column(Integer, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    active_vehicle_id: Mapped[int | None] = mapped_column(Integer, Computed('CASE WHEN ended_at IS NULL THEN vehicle_id ELSE NULL END', persisted=True))


class WorkOrder(Base):
    __tablename__ = 'work_orders'
    __table_args__ = (
        UniqueConstraint('workshop_id', 'folio', name='uq_work_orders_workshop_folio'),
        ForeignKeyConstraint(['workshop_id', 'client_id'], ['clients.workshop_id', 'clients.id'], name='fk_work_orders_client'),
        ForeignKeyConstraint(['workshop_id', 'vehicle_id'], ['vehicles.workshop_id', 'vehicles.id'], name='fk_work_orders_vehicle'),
        ForeignKeyConstraint(['workshop_id', 'received_by_id'], ['users.workshop_id', 'users.id'], name='fk_work_orders_receiver'),
        ForeignKeyConstraint(['workshop_id', 'mechanic_id'], ['users.workshop_id', 'users.id'], name='fk_work_orders_mechanic'),
        CheckConstraint("status IN ('activa','completada','cancelada')", name='ck_work_orders_status'),
        CheckConstraint('intake_mileage >= 0', name='ck_work_orders_mileage'),
        Index('ix_work_orders_workshop_client', 'workshop_id', 'client_id'),
        Index('ix_work_orders_workshop_vehicle', 'workshop_id', 'vehicle_id'),
        Index('ix_work_orders_workshop_receiver', 'workshop_id', 'received_by_id'),
        Index('ix_work_orders_workshop_mechanic', 'workshop_id', 'mechanic_id'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    workshop_id: Mapped[int] = mapped_column(ForeignKey('workshops.id'))
    folio: Mapped[int] = mapped_column(Integer)
    client_id: Mapped[int] = mapped_column(Integer)
    vehicle_id: Mapped[int] = mapped_column(Integer)
    received_by_id: Mapped[int] = mapped_column(Integer)
    mechanic_id: Mapped[int | None] = mapped_column(Integer)
    intake_at: Mapped[datetime] = mapped_column(DateTime)
    intake_mileage: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(1000))
    observations: Mapped[str] = mapped_column(String(2000))
    status: Mapped[str] = mapped_column(String(10), server_default='activa')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class WorkOrderResolution(Base):
    __tablename__ = 'work_order_resolutions'
    __table_args__ = (
        CheckConstraint("status IN ('completada','cancelada')", name='ck_work_order_resolution_status'),
    )
    order_id: Mapped[int] = mapped_column(ForeignKey('work_orders.id'), primary_key=True, autoincrement=False)
    actor_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    status: Mapped[str] = mapped_column(String(10))
    note: Mapped[str] = mapped_column(String(4000))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WorkOrderPricing(Base):
    __tablename__ = 'work_order_pricing'
    order_id: Mapped[int] = mapped_column(ForeignKey('work_order_resolutions.order_id'), primary_key=True, autoincrement=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 4))
    tax: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))


class WorkOrderConcept(Base):
    __tablename__ = 'work_order_concepts'
    __table_args__ = (CheckConstraint('cost >= 0', name='ck_work_order_concept_cost'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('work_order_pricing.order_id'), index=True)
    description: Mapped[str] = mapped_column(String(500))
    cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WorkOrderDocument(Base):
    __tablename__ = 'work_order_documents'
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('work_orders.id'), unique=True)
    issued_by_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    administrator_name: Mapped[str] = mapped_column(String(120))
    client_name: Mapped[str] = mapped_column(String(120))
    issued_at: Mapped[datetime] = mapped_column(DateTime)
    version: Mapped[int] = mapped_column(Integer, default=1)
    sha256: Mapped[str] = mapped_column(String(64))
    pdf: Mapped[bytes] = mapped_column(LargeBinary().with_variant(MEDIUMBLOB(), 'mysql'), deferred=True)


class WorkOrderSignedDocument(Base):
    __tablename__ = 'work_order_signed_documents'
    id: Mapped[int] = mapped_column(primary_key=True)
    original_document_id: Mapped[int] = mapped_column(ForeignKey('work_order_documents.id'), unique=True)
    original_version: Mapped[int] = mapped_column(Integer)
    original_filename: Mapped[str] = mapped_column(String(255))
    media_type: Mapped[str] = mapped_column(String(32))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    uploaded_by_name: Mapped[str] = mapped_column(String(120))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime)
    pdf: Mapped[bytes] = mapped_column(LargeBinary().with_variant(LONGBLOB(), 'mysql'), deferred=True)


class WorkOrderEvidence(Base):
    __tablename__ = 'work_order_evidence'
    __table_args__ = (
        CheckConstraint("media_type IN ('image/jpeg','image/png')", name='ck_order_evidence_media'),
        CheckConstraint('size_bytes > 0', name='ck_order_evidence_size'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('work_orders.id'), index=True)
    filename: Mapped[str] = mapped_column(String(36), unique=True)
    media_type: Mapped[str] = mapped_column(String(10))
    size_bytes: Mapped[int] = mapped_column(Integer)
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
