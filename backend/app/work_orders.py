from datetime import timedelta, timezone
from typing import Annotated

from fastapi import Depends, File, Form, HTTPException, Path, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession, aliased

from .api_contract import operation
from .api_responses import OrderPDFResponse
from .m02 import scoped_client
from .models import (
    Audit, Client, ClientVehicle, Grant, Role, User, Vehicle, WorkOrder, WorkOrderDocument, WorkOrderEvidence,
    WorkOrderResolution, WorkOrderSignedDocument, Workshop, utcnow,
)
from .order_evidence import discard_evidence, evidence_path, evidence_view, save_evidence
from .order_documents import IssueOrderDocument, create_document, document_filename, document_view, find_document
from .order_pricing import ConceptInput, calculate_pricing, read_pricing, save_pricing
from .pagination import paginate
from .signed_order_documents import (
    build_signed_document, find_signed_document, read_signed_upload, signed_document_filename, signed_document_view,
)
from .vehicle_cases import scoped_vehicle


ORDER_PERMISSIONS = {'receptionist': 'orders.open', 'admin': 'orders.assigned', 'technician': 'orders.assigned'}
DOCUMENT_ROLES = {'admin', 'receptionist'}


class WorkOrderIntake(BaseModel):
    model_config = ConfigDict(extra='forbid')

    intake_at: AwareDatetime
    intake_mileage: int = Field(ge=0, le=2_147_483_647, strict=True)
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    observations: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ''


class WorkOrderInput(WorkOrderIntake):
    client_id: int = Field(ge=1)
    vehicle_id: int = Field(ge=1)


class MechanicAssignment(BaseModel):
    model_config = ConfigDict(extra='forbid')

    mechanic_id: int = Field(ge=1, strict=True)


class DiagnosisInput(BaseModel):
    model_config = ConfigDict(extra='forbid')

    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    concepts: list[ConceptInput] = Field(default_factory=list)


class CancellationInput(BaseModel):
    model_config = ConfigDict(extra='forbid')

    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ''


def intake_values(data):
    intake_at = data.intake_at.astimezone(timezone.utc).replace(tzinfo=None)
    if intake_at > utcnow() + timedelta(minutes=1):
        raise HTTPException(422, 'La fecha de ingreso no puede estar en el futuro')
    return {'intake_at': intake_at, 'intake_mileage': data.intake_mileage,
            'reason': data.reason, 'observations': data.observations}


def mechanic_query(workshop_id):
    return (select(User)
            .join(Role, and_(Role.id == User.role, Role.workshop_id == User.workshop_id))
            .join(Grant, and_(Grant.role == User.role, Grant.workshop_id == User.workshop_id,
                              Grant.permission == 'orders.assigned'))
            .where(User.workshop_id == workshop_id, User.active.is_(True),
                   Role.system_code == 'technician', Role.status == 'activo'))


def can_read_work_orders(db, user):
    permission = ORDER_PERMISSIONS.get(user.role_code)
    return permission is not None and db.get(Grant, (user.workshop_id, user.role, permission)) is not None


def order_query(workshop_id):
    receiver = aliased(User)
    mechanic = aliased(User)
    return (
        select(WorkOrder, Client.name, Vehicle.plate, Vehicle.brand, Vehicle.model, receiver.name, mechanic.name)
        .join(Client, and_(Client.id == WorkOrder.client_id, Client.workshop_id == WorkOrder.workshop_id))
        .join(Vehicle, and_(Vehicle.id == WorkOrder.vehicle_id, Vehicle.workshop_id == WorkOrder.workshop_id))
        .join(receiver, and_(receiver.id == WorkOrder.received_by_id, receiver.workshop_id == WorkOrder.workshop_id))
        .outerjoin(mechanic, and_(mechanic.id == WorkOrder.mechanic_id, mechanic.workshop_id == WorkOrder.workshop_id))
        .where(WorkOrder.workshop_id == workshop_id)
    )


def order_view(row, resolution=None):
    item, client_name, plate, brand, model, receiver, mechanic = row
    result = {
        'id': item.id, 'folio': f'{item.folio:06d}', 'client_id': item.client_id, 'client_name': client_name,
        'vehicle_id': item.vehicle_id, 'vehicle_plate': plate, 'vehicle_brand': brand, 'vehicle_model': model,
        'received_by_id': item.received_by_id, 'received_by_name': receiver,
        'mechanic_id': item.mechanic_id, 'mechanic_name': mechanic,
        'intake_at': item.intake_at.replace(tzinfo=timezone.utc), 'intake_mileage': item.intake_mileage,
        'reason': item.reason, 'observations': item.observations, 'status': item.status,
        'created_at': item.created_at.replace(tzinfo=timezone.utc), 'updated_at': item.updated_at.replace(tzinfo=timezone.utc),
    }
    if resolution is not None:
        created_at = resolution.created_at.replace(tzinfo=timezone.utc)
        if resolution.status == 'completada':
            result['diagnosis'] = {'description': resolution.note, 'mechanic_id': resolution.actor_id,
                                   'diagnosed_at': created_at}
        else:
            result['cancellation'] = {'reason': resolution.note, 'administrator_id': resolution.actor_id,
                                      'cancelled_at': created_at}
    return result


def scoped_order(db, user, order_id, *, edit=False, lock=False):
    query = select(WorkOrder).where(WorkOrder.id == order_id, WorkOrder.workshop_id == user.workshop_id)
    if user.role_code == 'technician':
        query = query.where(WorkOrder.mechanic_id == user.id)
    if edit or lock:
        query = query.with_for_update()
    item = db.scalar(query)
    if item is None:
        raise HTTPException(404, 'Orden no encontrada')
    if edit and item.status != 'activa':
        raise HTTPException(409, 'Solo se pueden modificar las órdenes activas')
    return item


def get_evidence(db, order, evidence_id):
    item = db.scalar(select(WorkOrderEvidence).where(
        WorkOrderEvidence.id == evidence_id, WorkOrderEvidence.order_id == order.id,
    ))
    if item is None:
        raise HTTPException(404, 'Evidencia no encontrada')
    return item


def record_order(db, user, order, action, target=None):
    db.add(Audit(action=action, actor_id=user.id, workshop_id=user.workshop_id, target=target or str(order.id)))


def document_status(original, signed):
    return 'archived' if signed else 'pending_signed' if original else 'pending_original'


def pdf_response(content, filename, download):
    disposition = 'attachment' if download else 'inline'
    return OrderPDFResponse(content, headers={
        'Content-Disposition': f'{disposition}; filename="{filename}"',
        'Cache-Control': 'no-store',
        'X-Content-Type-Options': 'nosniff',
    })


def resolve_order(db, user, order_id, *, status, note, concepts=()):
    moment = utcnow().replace(microsecond=0)
    amounts = calculate_pricing(concepts) if status == 'completada' else None
    conditions = [WorkOrder.id == order_id, WorkOrder.workshop_id == user.workshop_id, WorkOrder.status == 'activa']
    if status == 'completada':
        conditions.append(WorkOrder.mechanic_id == user.id)
    # Evaluate the active state and assignment in the same write that closes the order.
    changed = db.execute(update(WorkOrder).where(*conditions).values(status=status, updated_at=moment))
    if changed.rowcount != 1:
        scoped_order(db, user, order_id, edit=True)
        raise HTTPException(409, 'La orden cambió. Actualiza el detalle')
    resolution = WorkOrderResolution(order_id=order_id, actor_id=user.id, status=status, note=note, created_at=moment)
    db.add(resolution)
    row = db.execute(order_query(user.workshop_id).where(WorkOrder.id == order_id)).one()
    item = row[0]
    result = order_view(row, resolution)
    if status == 'completada':
        db.flush()
        result['pricing'] = save_pricing(db, order_id, concepts, amounts, moment)
        record_order(db, user, item, 'order.pricing.finalized')
        record_order(db, user, item, 'order.diagnosis.recorded')
        record_order(db, user, item, 'order.completed')
    else:
        record_order(db, user, item, 'order.cancelled')
    db.commit()
    return result


def register_work_orders(app, db_dependency, current_dependency):
    DB = Annotated[DBSession, Depends(db_dependency)]
    Current = Annotated[User, Depends(current_dependency)]

    def order_reader(user: Current, db: DB):
        if not can_read_work_orders(db, user):
            raise HTTPException(403, 'Tu rol no permite consultar órdenes')
        return user

    def order_receiver(user: Annotated[User, Depends(order_reader)]):
        if user.role_code != 'receptionist':
            raise HTTPException(403, 'El registro de órdenes corresponde a Recepción')
        return user

    Reader = Annotated[User, Depends(order_reader)]
    Receiver = Annotated[User, Depends(order_receiver)]

    def document_reader(user: Reader):
        if user.role_code not in DOCUMENT_ROLES:
            raise HTTPException(403, 'Tu rol no permite gestionar documentos')
        return user

    DocumentReader = Annotated[User, Depends(document_reader)]

    def visible_orders(user):
        query = order_query(user.workshop_id)
        if user.role_code == 'technician':
            query = query.where(WorkOrder.mechanic_id == user.id)
        return query

    @app.post('/api/orders', status_code=201, **operation('create_work_order'))
    def create_order(data: WorkOrderInput, user: Receiver, db: DB):
        intake = intake_values(data)
        # The update serializes folio allocation and rolls back together with a rejected order.
        counter = db.execute(
            update(Workshop).where(Workshop.id == user.workshop_id, Workshop.status == 'activo')
            .values(last_order_folio=Workshop.last_order_folio + 1)
            .execution_options(synchronize_session=False)
        )
        if counter.rowcount != 1:
            raise HTTPException(403, 'Taller inactivo')
        folio = db.scalar(select(Workshop.last_order_folio).where(Workshop.id == user.workshop_id))
        client = scoped_client(db, user, data.client_id, lock=True)
        vehicle = scoped_vehicle(db, user, data.vehicle_id, lock=True)
        if client.status != 'activo' or vehicle.status != 'activo':
            raise HTTPException(409, 'El cliente y el vehículo deben estar activos')
        relation = db.scalar(select(ClientVehicle.id).where(
            ClientVehicle.workshop_id == user.workshop_id, ClientVehicle.active_vehicle_id == vehicle.id,
            ClientVehicle.client_id == client.id,
        ).with_for_update())
        if relation is None:
            raise HTTPException(409, 'El vehículo no tiene una relación vigente con el cliente seleccionado')
        item = WorkOrder(workshop_id=user.workshop_id, folio=folio, client_id=client.id, vehicle_id=vehicle.id,
                         received_by_id=user.id, **intake)
        db.add(item)
        db.flush()
        record_order(db, user, item, 'order.created')
        result = order_view(db.execute(order_query(user.workshop_id).where(WorkOrder.id == item.id)).one())
        db.commit()
        return result

    @app.get('/api/orders', **operation('list_work_orders'))
    def list_orders(user: Reader, db: DB, page: int = Query(1, ge=1, le=10_000),
                    size: int = Query(20, ge=1, le=100), search: str = Query('', max_length=120)):
        query = visible_orders(user)
        if term := search.strip():
            matches = [column.contains(term, autoescape=True) for column in
                       (Client.name, Vehicle.plate, Vehicle.vin, Vehicle.brand, Vehicle.model)]
            if term.isascii() and term.isdecimal() and int(term) <= 2_147_483_647:
                matches.append(WorkOrder.folio == int(term))
            query = query.where(or_(*matches))
        rows, total = paginate(db, query, WorkOrder.folio.desc(), page, size)
        items = [order_view(row) for row in db.execute(rows)]
        if user.role_code in DOCUMENT_ROLES:
            completed = [item for item in items if item['status'] == 'completada']
            if completed:
                order_ids = [item['id'] for item in completed]
                documents = dict(db.execute(
                    select(WorkOrderDocument.order_id, WorkOrderSignedDocument.id)
                    .outerjoin(WorkOrderSignedDocument, WorkOrderSignedDocument.original_document_id == WorkOrderDocument.id)
                    .where(WorkOrderDocument.order_id.in_(order_ids))
                ).all())
                for item in completed:
                    item['document_status'] = document_status(item['id'] in documents, documents.get(item['id']))
        return {'items': items, 'total': total, 'page': page, 'size': size}

    @app.get('/api/orders/mechanics', **operation('list_order_mechanics'))
    def list_mechanics(user: Receiver, db: DB):
        items = db.scalars(mechanic_query(user.workshop_id).order_by(User.name, User.id))
        return {'items': [{'id': item.id, 'name': item.name} for item in items]}

    @app.get('/api/orders/{order_id}', **operation('read_work_order'))
    def read_order(order_id: Annotated[int, Path(ge=1)], request: Request, user: Reader, db: DB):
        query = (visible_orders(user).outerjoin(WorkOrderResolution, WorkOrderResolution.order_id == WorkOrder.id)
                 .add_columns(WorkOrderResolution).where(WorkOrder.id == order_id))
        row = db.execute(query).one_or_none()
        if row is None:
            raise HTTPException(404, 'Orden no encontrada')
        result = order_view(row[:-1], row[-1])
        if row[-1] is not None and row[-1].status == 'completada':
            result['pricing'] = read_pricing(db, order_id)
        if user.role_code in DOCUMENT_ROLES and row[0].status == 'completada':
            issued = find_document(db, order_id)
            signed = find_signed_document(db, issued.id) if issued else None
            result['document_status'] = document_status(issued, signed)
            result['signed_pdf_max_bytes'] = request.app.state.config.signed_pdf_max_bytes
            if issued:
                result['document'] = document_view(issued, row[0])
            if signed:
                result['signed_document'] = signed_document_view(signed, row[0])
        return result

    @app.post('/api/orders/{order_id}/document', **operation('issue_order_document'))
    def issue_document(order_id: Annotated[int, Path(ge=1)], user: Reader, db: DB, data: IssueOrderDocument | None = None):
        if user.role_code != 'admin':
            raise HTTPException(403, 'La emisión del PDF corresponde a Administración')
        order = scoped_order(db, user, order_id, lock=True)
        issued = find_document(db, order.id, lock=True)
        if issued:
            return document_view(issued, order)
        issued = create_document(db, order, user)
        db.add(issued)
        record_order(db, user, order, 'order.document.issued')
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            # A unique order key also protects engines without row-level locking.
            existing = find_document(db, order_id)
            if existing is None:
                raise
            issued = existing
        return document_view(issued, order)

    @app.get('/api/orders/{order_id}/document', **operation('read_order_document'))
    def read_document(order_id: Annotated[int, Path(ge=1)], user: DocumentReader, db: DB, download: bool = False):
        order = scoped_order(db, user, order_id)
        issued = find_document(db, order.id)
        if issued is None:
            raise HTTPException(404, 'Todavía no se ha emitido el PDF de la orden')
        return pdf_response(issued.pdf, document_filename(order), download)

    @app.post('/api/orders/{order_id}/document/signed', status_code=201, **operation('archive_signed_order'))
    def archive_signed(order_id: Annotated[int, Path(ge=1)], request: Request, user: DocumentReader, db: DB,
                       file: Annotated[UploadFile, File()], confirmed: Annotated[bool, Form()]):
        order = scoped_order(db, user, order_id, lock=True)
        if order.status != 'completada':
            raise HTTPException(409, 'Solo se puede archivar el PDF firmado de una orden completada')
        original = find_document(db, order_id, lock=True)
        if original is None:
            raise HTTPException(409, 'Primero debe emitirse el PDF original')
        duplicate_message = 'La orden ya cuenta con un documento firmado archivado'
        if find_signed_document(db, original.id, lock=True):
            raise HTTPException(409, duplicate_message)
        if not confirmed:
            raise HTTPException(422, 'Confirma que el PDF corresponde a la orden y contiene ambas firmas físicas')
        filename, content = read_signed_upload(file, request.app.state.config.signed_pdf_max_bytes)
        signed = build_signed_document(original, user, filename, content)
        db.add(signed)
        record_order(db, user, order, 'order.document.signed.archived')
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if find_signed_document(db, original.id) is not None:
                raise HTTPException(409, duplicate_message) from None
            raise
        return signed_document_view(signed, order)

    @app.get('/api/orders/{order_id}/document/signed', **operation('read_signed_order'))
    def read_signed(order_id: Annotated[int, Path(ge=1)], user: DocumentReader, db: DB, download: bool = False):
        order = scoped_order(db, user, order_id)
        original = find_document(db, order_id)
        signed = find_signed_document(db, original.id) if original else None
        if signed is None:
            raise HTTPException(404, 'Todavía no hay un PDF firmado archivado')
        return pdf_response(signed.pdf, signed_document_filename(order), download)

    @app.post('/api/orders/{order_id}/diagnosis', **operation('diagnose_work_order'))
    def diagnose_order(order_id: Annotated[int, Path(ge=1)], data: DiagnosisInput, user: Reader, db: DB):
        if user.role_code != 'technician':
            raise HTTPException(403, 'El diagnóstico corresponde al técnico asignado')
        return resolve_order(db, user, order_id, status='completada', note=data.description, concepts=data.concepts)

    @app.post('/api/orders/{order_id}/cancel', **operation('cancel_work_order'))
    def cancel_order(order_id: Annotated[int, Path(ge=1)], data: CancellationInput, user: Reader, db: DB):
        if user.role_code != 'admin':
            raise HTTPException(403, 'La cancelación corresponde a Administración')
        return resolve_order(db, user, order_id, status='cancelada', note=data.reason)

    @app.put('/api/orders/{order_id}/intake', **operation('update_order_intake'))
    def update_intake(order_id: Annotated[int, Path(ge=1)], data: WorkOrderIntake, user: Receiver, db: DB):
        item = scoped_order(db, user, order_id, edit=True)
        for field, value in intake_values(data).items():
            setattr(item, field, value)
        if db.is_modified(item):
            record_order(db, user, item, 'order.intake.updated')
        db.flush()
        result = order_view(db.execute(order_query(user.workshop_id).where(WorkOrder.id == item.id)).one())
        db.commit()
        return result

    @app.put('/api/orders/{order_id}/mechanic', **operation('assign_order_mechanic'))
    def assign_mechanic(order_id: Annotated[int, Path(ge=1)], data: MechanicAssignment, user: Receiver, db: DB):
        item = scoped_order(db, user, order_id, edit=True)
        mechanic = db.scalar(mechanic_query(user.workshop_id).where(User.id == data.mechanic_id).with_for_update())
        if mechanic is None:
            raise HTTPException(422, 'Selecciona un técnico activo y habilitado de tu taller')
        previous = item.mechanic_id
        if previous != mechanic.id:
            item.mechanic_id = mechanic.id
            action = 'order.mechanic.reassigned' if previous is not None else 'order.mechanic.assigned'
            record_order(db, user, item, action, f'order:{item.id}/previous:{previous}/mechanic:{mechanic.id}')
        db.flush()
        result = order_view(db.execute(order_query(user.workshop_id).where(WorkOrder.id == item.id)).one())
        db.commit()
        return result

    @app.post('/api/orders/{order_id}/evidence', status_code=201, **operation('upload_order_evidence'))
    def upload_evidence(order_id: Annotated[int, Path(ge=1)], request: Request,
                        photos: Annotated[list[UploadFile], File(min_length=1)],
                        user: Receiver, db: DB):
        item = scoped_order(db, user, order_id, edit=True)
        remaining_bytes = request.app.state.config.order_evidence_request_max_bytes
        files, records = [], []
        try:
            for upload in photos:
                evidence, path = save_evidence(upload, item.id, user.id, remaining_bytes)
                remaining_bytes -= evidence.size_bytes
                files.append(path)
                records.append(evidence)
            db.add_all(records)
            item.updated_at = utcnow()
            db.flush()
            for evidence in records:
                record_order(db, user, item, 'order.evidence.uploaded', f'order:{item.id}/evidence:{evidence.id}')
            result = {'items': [evidence_view(evidence) for evidence in records]}
            db.commit()
        except Exception:
            db.rollback()
            for path in files:
                discard_evidence(path)
            raise
        return result

    @app.get('/api/orders/{order_id}/evidence', **operation('list_order_evidence'))
    def list_evidence(order_id: Annotated[int, Path(ge=1)], user: Reader, db: DB,
                      page: int = Query(1, ge=1), size: int = Query(12, ge=1, le=100)):
        item = scoped_order(db, user, order_id)
        query = select(WorkOrderEvidence).where(WorkOrderEvidence.order_id == item.id)
        rows, total = paginate(db, query, WorkOrderEvidence.id.desc(), page, size)
        return {'items': [evidence_view(evidence) for evidence in db.scalars(rows)],
                'total': total, 'page': page, 'size': size}

    @app.get('/api/orders/{order_id}/evidence/{evidence_id}', **operation('read_order_evidence'))
    def read_evidence(order_id: Annotated[int, Path(ge=1)], evidence_id: Annotated[int, Path(ge=1)], user: Reader, db: DB):
        evidence = get_evidence(db, scoped_order(db, user, order_id), evidence_id)
        target = evidence_path(evidence.filename)
        try:
            content = target.read_bytes()
        except FileNotFoundError:
            raise HTTPException(404, 'Evidencia no encontrada') from None
        return Response(content, media_type=evidence.media_type, headers={
            'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
        })

    @app.delete('/api/orders/{order_id}/evidence/{evidence_id}', status_code=204, **operation('delete_order_evidence'))
    def delete_evidence(order_id: Annotated[int, Path(ge=1)], evidence_id: Annotated[int, Path(ge=1)],
                        user: Receiver, db: DB):
        order = scoped_order(db, user, order_id, edit=True)
        evidence = get_evidence(db, order, evidence_id)
        path = evidence_path(evidence.filename)
        db.delete(evidence)
        order.updated_at = utcnow()
        record_order(db, user, order, 'order.evidence.deleted', f'order:{order.id}/evidence:{evidence.id}')
        db.commit()
        discard_evidence(path)
