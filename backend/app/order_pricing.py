from datetime import timezone
from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import select

from .models import WorkOrderConcept, WorkOrderPricing


CENT = Decimal('0.01')
IVA = Decimal('0.1600')
MAX_TOTAL = Decimal('999999999999.99')


class ConceptInput(BaseModel):
    model_config = ConfigDict(extra='forbid')

    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    cost: Decimal = Field(ge=0, max_digits=12, decimal_places=2)

    @field_validator('cost', mode='before')
    @classmethod
    def validate_cost(cls, value):
        raw = str(value).strip()
        if not re.fullmatch(r'[0-9]{1,10}(\.[0-9]{1,2})?', raw):
            raise ValueError('El costo debe ser positivo o cero y tener hasta dos decimales')
        return raw


def calculate_pricing(concepts):
    subtotal = sum((item.cost for item in concepts), Decimal('0.00')).quantize(CENT)
    tax = (subtotal * IVA).quantize(CENT, rounding=ROUND_HALF_UP)
    total = subtotal + tax
    if total > MAX_TOTAL:
        raise HTTPException(422, 'El total de los conceptos supera el límite monetario de la orden')
    return {'subtotal': subtotal, 'tax_rate': IVA, 'tax': tax, 'total': total}


def pricing_view(pricing, concepts):
    return {'subtotal': pricing.subtotal, 'tax_rate': pricing.tax_rate, 'tax': pricing.tax, 'total': pricing.total,
            'concepts': [{'id': item.id, 'description': item.description, 'cost': item.cost,
                          'created_at': item.created_at.replace(tzinfo=timezone.utc)} for item in concepts]}


def save_pricing(db, order_id, concepts, amounts, moment):
    pricing = WorkOrderPricing(order_id=order_id, **amounts)
    db.add(pricing)
    db.flush()
    items = [WorkOrderConcept(order_id=order_id, description=concept.description,
                              cost=concept.cost.quantize(CENT), created_at=moment) for concept in concepts]
    db.add_all(items)
    db.flush()
    return pricing_view(pricing, items)


def read_pricing(db, order_id):
    pricing = db.get(WorkOrderPricing, order_id)
    if pricing is None:
        return None
    concepts = db.scalars(select(WorkOrderConcept).where(WorkOrderConcept.order_id == order_id)
                          .order_by(WorkOrderConcept.id))
    return pricing_view(pricing, concepts)
