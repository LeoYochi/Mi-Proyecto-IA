from datetime import timezone
from hashlib import sha256

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from .models import Client, User, Vehicle, WorkOrderDocument, WorkOrderResolution, Workshop, utcnow
from .order_pdf import render_order_pdf
from .order_pricing import read_pricing


class IssueOrderDocument(BaseModel):
    model_config = ConfigDict(extra='forbid')


def find_document(db, order_id, *, lock=False):
    query = select(WorkOrderDocument).where(WorkOrderDocument.order_id == order_id)
    return db.scalar(query.with_for_update() if lock else query)


def document_filename(order):
    return f'orden-trabajo-{order.folio:06d}.pdf'


def document_view(document, order):
    return {
        'id': document.id, 'order_id': document.order_id, 'issued_by_id': document.issued_by_id,
        'administrator_name': document.administrator_name, 'client_name': document.client_name,
        'issued_at': document.issued_at.replace(tzinfo=timezone.utc), 'version': document.version,
        'sha256': document.sha256, 'filename': document_filename(order),
    }


def create_document(db, order, administrator):
    if order.status != 'completada':
        raise HTTPException(409, 'Solo se puede emitir el PDF de una orden completada')
    pricing = read_pricing(db, order.id)
    if pricing is None:
        raise HTTPException(409, 'La orden no tiene costos definitivos registrados y no se puede emitir el PDF')
    resolution = db.get(WorkOrderResolution, order.id)
    if resolution is None or resolution.status != 'completada':
        raise HTTPException(409, 'La orden no tiene diagnóstico definitivo registrado')
    workshop = db.get(Workshop, order.workshop_id)
    client = db.get(Client, order.client_id)
    vehicle = db.get(Vehicle, order.vehicle_id)
    receiver = db.get(User, order.received_by_id)
    mechanic = db.get(User, resolution.actor_id)
    issued_at = utcnow().replace(microsecond=0)
    pdf = render_order_pdf(order=order, workshop=workshop, client=client, vehicle=vehicle, receiver_name=receiver.name,
                           mechanic_name=mechanic.name, resolution=resolution, pricing=pricing,
                           administrator_name=administrator.name, issued_at=issued_at)
    return WorkOrderDocument(order_id=order.id, issued_by_id=administrator.id, administrator_name=administrator.name,
                             client_name=client.name, issued_at=issued_at, version=1, sha256=sha256(pdf).hexdigest(), pdf=pdf)
