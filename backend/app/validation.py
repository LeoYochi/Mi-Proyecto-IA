import re
import unicodedata
from datetime import datetime
from hashlib import sha256
from fastapi import HTTPException

RFC_PATTERN = r'^[A-ZÑ&]{3,4}[0-9]{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])[A-Z0-9]{3}$'
POSTAL_PATTERN = r'^[0-9]{5}$'

def clean_name(value): return ' '.join(unicodedata.normalize('NFKC', value).split())
def normalize_name(value): return clean_name(value).casefold()


def client_match_keys(name: str, email: str, phone: str) -> tuple[str, str, str]:
    normalized = (normalize_name(name), email.casefold(), re.sub(r'\D', '', phone))
    return tuple(sha256(value.encode()).hexdigest() for value in normalized)


def normalize_rfc(value):
    value = value.strip().upper()
    if not re.fullmatch(RFC_PATTERN, value): raise ValueError('RFC de persona física o moral inválido')
    prefix = 4 if len(value) == 13 else 3
    try: datetime.strptime(value[prefix:prefix+6], '%y%m%d')
    except ValueError: raise ValueError('La fecha del RFC no es válida')
    return value

VIN_PATTERN = r'^[A-HJ-NPR-Z0-9]{17}$'
PLATE_PATTERN = r'^[A-Z0-9]{3,20}$'

def normalize_vin(value):
    value = value.strip().upper()
    if not re.fullmatch(VIN_PATTERN, value):
        raise ValueError('El VIN debe tener 17 caracteres alfanuméricos, sin I, O ni Q')
    return value

def normalize_plate(value):
    value = re.sub(r'[\s-]+', '', value.upper())
    if not re.fullmatch(PLATE_PATTERN, value):
        raise ValueError('La placa debe tener entre 3 y 20 letras o números')
    return value
