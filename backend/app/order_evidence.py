import logging
import re
from datetime import timezone
from uuid import uuid4

from fastapi import HTTPException

from .config import settings
from .files import verified_photo, write_photo
from .models import WorkOrderEvidence

logger = logging.getLogger(__name__)


def evidence_directory():
    return settings.upload_dir.parent / 'order-evidence'


def evidence_path(filename):
    if not re.fullmatch(r'[0-9a-f]{32}\.(jpg|png)', filename):
        raise HTTPException(404, 'Evidencia no encontrada')
    target = evidence_directory() / filename
    if target.is_symlink():
        raise HTTPException(404, 'Evidencia no encontrada')
    return target


def discard_evidence(path):
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning('No se pudo retirar un archivo privado de evidencia')


def save_evidence(upload, order_id, user_id, remaining_bytes):
    content, extension = verified_photo(upload)
    if len(content) > remaining_bytes:
        raise HTTPException(413, 'El tamaño total de las fotografías procesadas supera el límite')
    filename = uuid4().hex + extension
    path = write_photo(evidence_directory(), filename, content)
    item = WorkOrderEvidence(order_id=order_id, filename=filename, uploaded_by_id=user_id, size_bytes=len(content),
                             media_type='image/png' if extension == '.png' else 'image/jpeg')
    return item, path


def evidence_view(item):
    return {'id': item.id, 'order_id': item.order_id, 'media_type': item.media_type, 'size_bytes': item.size_bytes,
            'uploaded_by_id': item.uploaded_by_id, 'uploaded_at': item.uploaded_at.replace(tzinfo=timezone.utc)}
