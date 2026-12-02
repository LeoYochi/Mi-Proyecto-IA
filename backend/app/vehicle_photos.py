"""Foto opcional: validación común con talleres y archivo privado por vehículo."""
import uuid
from pathlib import Path
from fastapi import HTTPException, Request
from pydantic import ValidationError
from .config import settings
from .files import verified_photo, write_photo
from .validation_errors import safe_validation_errors
from starlette.datastructures import UploadFile
from json import JSONDecodeError

async def vehicle_payload(request: Request):
    if request.headers.get('content-type','').startswith('multipart/form-data'):
        form = await request.form()
        values = dict(form)
        photo = values.pop('photo', None)
        if photo is not None and not isinstance(photo, UploadFile): raise HTTPException(422, 'La foto debe ser un archivo JPG o PNG')
        for key in ['year','brand','model']:
            if values.get(key) == '': values[key] = None
        return values, photo
    try: return await request.json(), None
    except JSONDecodeError: raise HTTPException(422, 'JSON inválido')


def validated(model, values):
    try: return model.model_validate(values)
    except ValidationError as error:
        details = safe_validation_errors(error.errors())
        raise HTTPException(422, detail={
            'code': 'validation_error',
            'message': 'Revisa los campos del vehículo',
            'errors': details,
        })


def photo_directory(): return settings.upload_dir.parent / 'vehicles'


def save_photo(upload):
    content, extension = verified_photo(upload)
    directory = photo_directory()
    filename = uuid.uuid4().hex + extension
    write_photo(directory, filename, content)
    return filename


def discard_photo(filename):
    if filename: (photo_directory() / Path(filename).name).unlink(missing_ok=True)

def retire_photo(filename):
    try: discard_photo(filename)
    except OSError:
        import logging
        logging.getLogger(__name__).warning('No se pudo retirar la foto anterior del vehículo')
