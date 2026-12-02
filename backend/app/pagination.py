from sqlalchemy import func, select


def paginate(db, query, order, page, size):
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    return query.order_by(order).offset((page - 1) * size).limit(size), total
