from .password_policy import MIN_LENGTH, MAX_LENGTH


# Pydantic y los validadores externos pueden incorporar el dato original en msg.
# Solo se usan mensajes producidos por el proyecto o por tipos de error de texto fijo.
STATIC_MESSAGE_TYPES = {
    'missing', 'string_type', 'string_too_short', 'string_too_long', 'int_type',
    'int_parsing', 'int_from_float', 'greater_than', 'greater_than_equal',
    'less_than', 'less_than_equal', 'string_pattern_mismatch', 'json_invalid',
}
STATIC_VALUE_MESSAGES = {
    'Campo obligatorio',
    'Nombre de al menos dos caracteres',
    'Campo de al menos tres caracteres',
    'El nombre requiere al menos dos caracteres',
    'Las contraseñas no coinciden',
    'RFC de persona física o moral inválido',
    'La fecha del RFC no es válida',
    'El VIN debe tener 17 caracteres alfanuméricos, sin I, O ni Q',
    'La placa debe tener entre 3 y 20 letras o números',
}


def safe_validation_errors(errors):
    result = []
    for error in errors:
        code = error['type']
        location = list(error['loc'])
        message = error['msg'].removeprefix('Value error, ')
        if code == 'extra_forbidden':
            if location and location[-1] not in {'vin', 'system_vin', 'role'}:
                location[-1] = 'campo_adicional'
            message = 'Campo no permitido'
        elif code == 'password_length':
            message = f'La contraseña debe tener entre {MIN_LENGTH} y {MAX_LENGTH} caracteres'
        elif code not in STATIC_MESSAGE_TYPES and message not in STATIC_VALUE_MESSAGES:
            message = 'Valor inválido'
        result.append({'loc': location, 'type': code, 'msg': message})
    return result
