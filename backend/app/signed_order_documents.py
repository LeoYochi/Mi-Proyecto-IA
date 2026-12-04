from datetime import timezone
from hashlib import sha256
from io import BytesIO
from time import monotonic
import re
import unicodedata

from fastapi import HTTPException
from pypdf import PdfReader, apply_configuration
from pypdf.errors import PdfReadError
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, NameObject, NullObject
from sqlalchemy import select

from .models import WorkOrderSignedDocument, utcnow


MAX_PDF_OBJECTS = 50_000
MAX_PDF_PAGES = 250
ACTIVE_KEYS = {'/AA', '/OpenAction', '/JS', '/JavaScript', '/EmbeddedFiles', '/EF', '/AF',
               '/RichMediaContent', '/RichMediaSettings', '/XFA'}
ACTIVE_NAMES = {'/JavaScript', '/Launch', '/URI', '/SubmitForm', '/ImportData', '/GoToR', '/GoToE',
                '/Rendition', '/RichMedia', '/Movie', '/Sound', '/Screen', '/3D', '/EmbeddedFile', '/FileAttachment'}


def inspect_pdf(content):
    if not re.match(rb'%PDF-[12]\.[0-9]', content) or not content.rstrip().endswith(b'%%EOF'):
        raise HTTPException(422, 'El archivo no es un PDF válido')
    deadline = monotonic() + 5
    try:
        with apply_configuration(page_tree_maximum_entries=2000, page_tree_maximum_depth=64,
                                 array_maximum_element_count=20_000, dictionary_maximum_element_count=20_000,
                                 zlib_maximum_output_length=32 * 1024 * 1024):
            with PdfReader(BytesIO(content), strict=True, xref_stream_maximum_entries=MAX_PDF_OBJECTS,
                           xref_rebuild_maximum_entries=MAX_PDF_OBJECTS) as reader:
                if reader.is_encrypted:
                    raise HTTPException(422, 'Los PDF cifrados no se pueden archivar')
                stack = [reader.trailer]
                seen = set()
                inspected = 0
                while stack:
                    inspected += 1
                    if inspected + len(stack) > MAX_PDF_OBJECTS or monotonic() > deadline:
                        raise HTTPException(422, 'El PDF supera los límites de inspección')
                    obj = stack.pop()
                    if isinstance(obj, IndirectObject):
                        reference = (obj.idnum, obj.generation)
                        if reference in seen:
                            continue
                        seen.add(reference)
                        resolved = obj.get_object()
                        if isinstance(resolved, NullObject):
                            continue
                        stack.append(resolved)
                    elif isinstance(obj, DictionaryObject):
                        if ACTIVE_KEYS.intersection(obj):
                            raise HTTPException(422, 'El PDF contiene acciones activas o archivos adjuntos')
                        stack.extend(obj.values())
                    elif isinstance(obj, ArrayObject):
                        stack.extend(obj)
                    elif isinstance(obj, NameObject) and obj in ACTIVE_NAMES:
                        raise HTTPException(422, 'El PDF contiene acciones activas o archivos adjuntos')
                if not 1 <= len(reader.pages) <= MAX_PDF_PAGES or monotonic() > deadline:
                    raise HTTPException(422, 'El PDF debe contener de 1 a 250 páginas y permitir su inspección')
    except (PdfReadError, ValueError, TypeError, KeyError, IndexError, AttributeError,
            RecursionError, OverflowError, EOFError, OSError) as error:
        raise HTTPException(422, 'No se pudo inspeccionar el PDF; puede estar dañado o ser inválido') from error


def signed_document_filename(order):
    return f'orden-trabajo-{order.folio:06d}-firmada.pdf'


def find_signed_document(db, original_id, *, lock=False):
    query = select(WorkOrderSignedDocument).where(WorkOrderSignedDocument.original_document_id == original_id)
    return db.scalar(query.with_for_update() if lock else query)


def signed_document_view(signed, order):
    return {
        'id': signed.id, 'order_id': order.id, 'original_document_id': signed.original_document_id,
        'original_version': signed.original_version, 'original_filename': signed.original_filename,
        'media_type': signed.media_type, 'size_bytes': signed.size_bytes, 'sha256': signed.sha256,
        'uploaded_by_id': signed.uploaded_by_id, 'uploaded_by_name': signed.uploaded_by_name,
        'uploaded_at': signed.uploaded_at.replace(tzinfo=timezone.utc), 'filename': signed_document_filename(order),
    }


def read_signed_upload(upload, max_bytes):
    filename = (upload.filename or '').replace('\\', '/').rsplit('/', 1)[-1]
    filename = ''.join(char for char in unicodedata.normalize('NFC', filename) if char.isprintable()).strip()
    if len(filename) <= 4 or len(filename) > 255 or not filename.lower().endswith('.pdf'):
        raise HTTPException(422, 'Selecciona un archivo con extensión PDF')
    if upload.content_type not in {'application/pdf', 'application/octet-stream'}:
        raise HTTPException(422, 'El archivo debe ser PDF')
    if upload.size is not None and upload.size > max_bytes:
        raise HTTPException(413, 'El PDF firmado supera el tamaño permitido')
    content = upload.file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(413, 'El PDF firmado supera el tamaño permitido')
    inspect_pdf(content)
    return filename, content


def build_signed_document(original, user, filename, content):
    return WorkOrderSignedDocument(original_document_id=original.id, original_version=original.version,
                                   original_filename=filename, media_type='application/pdf', size_bytes=len(content),
                                   sha256=sha256(content).hexdigest(), pdf=content, uploaded_by_id=user.id,
                                   uploaded_by_name=user.name, uploaded_at=utcnow().replace(microsecond=0))
