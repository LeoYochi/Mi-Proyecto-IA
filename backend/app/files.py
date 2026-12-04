import io
import warnings
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError
from fastapi import HTTPException
from .config import settings

PHOTO_FORMATS = ('JPEG', 'PNG')
def write_photo(directory, filename, content):
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / filename
    written = False
    try:
        with target.open('xb') as output:
            written = True
            output.write(content)
    except Exception:
        if written: target.unlink(missing_ok=True)
        raise
    return target

def verified_photo(upload):
    extension = Path(upload.filename or '').suffix.lower()
    if extension not in {'.jpg','.jpeg','.png'} or upload.content_type not in {'image/jpeg','image/png'}:
        raise HTTPException(422, 'La foto debe ser JPG o PNG')
    if upload.size is not None and upload.size > settings.photo_max_bytes:
        raise HTTPException(422, 'La foto supera el límite de tamaño permitido')
    content = upload.file.read(settings.photo_max_bytes + 1)
    if not content or len(content) > settings.photo_max_bytes:
        raise HTTPException(422, 'Foto vacía o mayor al límite de tamaño permitido')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(content), formats=PHOTO_FORMATS) as image:
                actual = image.format
                if actual not in {'JPEG','PNG'} or image.width * image.height > 20_000_000:
                    raise ValueError()
                if (actual == 'JPEG' and (extension == '.png' or upload.content_type != 'image/jpeg')) or (actual == 'PNG' and (extension != '.png' or upload.content_type != 'image/png')):
                    raise ValueError()
                image.verify()
            with Image.open(io.BytesIO(content), formats=PHOTO_FORMATS) as image:
                image = ImageOps.exif_transpose(image)
                image.load()
                output = io.BytesIO()
                # Re-encode: no metadatos ni contenido añadido al archivo original.
                image.convert('RGB' if actual == 'JPEG' else 'RGBA').save(output, format=actual)
                result = output.getvalue()
                if len(result) > settings.photo_max_bytes: raise ValueError()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(422, 'El archivo no es una imagen JPG/PNG válida o excede los límites')
    return result, '.jpg' if actual == 'JPEG' else '.png'


