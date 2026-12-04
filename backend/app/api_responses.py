"""Contratos de salida de los endpoints públicos del proyecto."""
from datetime import datetime
from decimal import Decimal
from typing import Generic, Literal, TypeVar

from fastapi.responses import Response
from pydantic import BaseModel


class Message(BaseModel):
    message: str


class Confirmation(Message):
    email: str
    workshop_rfc: str


class RegistrationCsrf(BaseModel):
    csrf_token: str


class AuthenticatorSetup(BaseModel):
    secret: str


class Health(BaseModel):
    status: str


class UserView(BaseModel):
    id: int
    name: str
    email: str
    role: str
    role_id: str
    role_name: str
    active: bool
    workshop_id: int


class SessionUser(UserView):
    workshop_status: str
    work_orders: bool = False


class Profile(SessionUser):
    permissions: list[str]


class LoginResult(BaseModel):
    access_token: str
    user: SessionUser


class LoginWorkshopOption(BaseModel):
    id: str
    name: str
    rfc: str | None


class LoginChallengeResult(BaseModel):
    challenge: str
    expires_in: int
    workshops: list[LoginWorkshopOption]


class SessionView(BaseModel):
    id: str
    agent: str
    created_at: datetime
    expires_at: datetime
    current: bool


class WorkOrderSummary(BaseModel):
    id: int
    folio: str
    client_id: int
    client_name: str
    vehicle_id: int
    vehicle_plate: str
    vehicle_brand: str
    vehicle_model: str
    intake_at: datetime
    status: Literal['activa', 'completada', 'cancelada']
    mechanic_id: int | None
    mechanic_name: str | None
    document_status: Literal['pending_original', 'pending_signed', 'archived'] | None = None


class WorkOrderDiagnosis(BaseModel):
    description: str
    mechanic_id: int
    diagnosed_at: datetime


class WorkOrderCancellation(BaseModel):
    reason: str
    administrator_id: int
    cancelled_at: datetime


class OrderConceptView(BaseModel):
    id: int
    description: str
    cost: Decimal
    created_at: datetime


class OrderPricingView(BaseModel):
    concepts: list[OrderConceptView]
    subtotal: Decimal
    tax_rate: Decimal
    tax: Decimal
    total: Decimal


class OrderDocumentView(BaseModel):
    id: int
    order_id: int
    issued_by_id: int
    administrator_name: str
    client_name: str
    issued_at: datetime
    version: int
    sha256: str
    filename: str


class OrderPDFResponse(Response):
    media_type = 'application/pdf'


class SignedOrderDocumentView(BaseModel):
    id: int
    order_id: int
    original_document_id: int
    original_version: int
    original_filename: str
    media_type: Literal['application/pdf']
    size_bytes: int
    sha256: str
    uploaded_by_id: int
    uploaded_by_name: str
    uploaded_at: datetime
    filename: str


class WorkOrderDetail(WorkOrderSummary):
    received_by_id: int
    received_by_name: str
    intake_mileage: int
    reason: str
    observations: str
    created_at: datetime
    updated_at: datetime
    diagnosis: WorkOrderDiagnosis | None = None
    cancellation: WorkOrderCancellation | None = None
    pricing: OrderPricingView | None = None
    document: OrderDocumentView | None = None
    signed_document: SignedOrderDocumentView | None = None
    signed_pdf_max_bytes: int | None = None


class OrderMechanic(BaseModel):
    id: int
    name: str


class OrderEvidence(BaseModel):
    id: int
    order_id: int
    media_type: Literal['image/jpeg', 'image/png']
    size_bytes: int
    uploaded_by_id: int
    uploaded_at: datetime


T = TypeVar('T')


class Items(BaseModel, Generic[T]):
    items: list[T]


class CountedItems(Items[T]):
    total: int


class Page(CountedItems[T]):
    page: int
    size: int


class RoleView(BaseModel):
    id: str
    name: str
    description: str | None
    status: str
    system_code: str | None
    permissions: list[str]


class CatalogRole(RoleView):
    allowed_permissions: list[str]


class RoleCatalog(BaseModel):
    catalog: list[str]
    roles: list[CatalogRole]


class WorkshopView(BaseModel):
    id: int
    name: str
    rfc: str | None
    email: str | None
    street_number: str | None
    codigo_postal: str | None
    state_id: str | None
    municipality_id: int | None
    colony_id: int | None
    estado: str | None
    municipio: str | None
    colonia: str | None
    status: str
    photo_url: str | None


class StateView(BaseModel):
    id: str
    nombre: str


class MunicipalityView(BaseModel):
    id: int
    nombre: str
    estado_id: str


class ColonyView(MunicipalityView):
    municipio_id: int


class PostalCatalog(BaseModel):
    codigo_postal: str
    estado: StateView | None
    municipio: MunicipalityView | None
    estados: list[StateView]
    municipios: list[MunicipalityView]
    colonias: list[ColonyView]


class ClientView(BaseModel):
    id: int
    workshop_id: int
    name: str
    email: str
    phone: str
    status: str
    created_at: datetime


class OwnVehicle(BaseModel):
    id: int
    vin: str
    system_vin: str
    plate: str
    brand: str
    model: str
    version: str
    year: int
    color: str
    mileage: int
    status: str


class VehicleView(OwnVehicle):
    workshop_id: int
    foto_url: str | None


class ClientDetail(ClientView):
    vehicles: list[VehicleView]
    vehicle_total: int
    vehicle_page: int
    vehicle_size: int


class DuplicateMatch(ClientView):
    reasons: list[str]


class Duplicates(BaseModel):
    matches: list[DuplicateMatch]
    matches_truncated: bool
    can_continue: bool


class RelationshipView(BaseModel):
    id: int
    workshop_id: int
    client_id: int
    vehicle_id: int
    started_at: datetime
    ended_at: datetime | None
    created_by: int | None


class OwnedVehicle(BaseModel):
    vehicle: VehicleView
    relationship: RelationshipView


class VehicleClient(BaseModel):
    relationship: RelationshipView | None
    client: ClientView | None


class OwnershipHistory(RelationshipView):
    client_name: str


class CreatedVehicle(VehicleView):
    created_at: datetime


class VehicleSummary(BaseModel):
    vehicle: CreatedVehicle
    current_client: ClientView | None
    current_relationship: RelationshipView | None
    available_for_new_operations: bool
