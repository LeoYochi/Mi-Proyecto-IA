import re

from anyio import fail_after
from starlette.responses import JSONResponse

from .config import settings

BODY_TIMEOUT_SECONDS = 15
MULTIPART_OVERHEAD_BYTES = 256 * 1024
ORDER_DIAGNOSIS_MAX_BYTES = 512 * 1024


class RequestBodyLimit:
    def __init__(self, app, config=settings):
        self.app = app
        self.config = config

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['method'] not in {'POST', 'PUT', 'PATCH', 'DELETE'}:
            await self.app(scope, receive, send)
            return

        limit = self.config.photo_max_bytes + MULTIPART_OVERHEAD_BYTES
        if scope['method'] == 'POST' and re.fullmatch(r'/api/orders/[0-9]+/evidence/?', scope.get('path', '')):
            limit = self.config.order_evidence_request_max_bytes
        if scope['method'] == 'POST' and re.fullmatch(r'/api/orders/[0-9]+/diagnosis/?', scope.get('path', '')):
            limit = ORDER_DIAGNOSIS_MAX_BYTES
        if scope['method'] == 'POST' and re.fullmatch(r'/api/orders/[0-9]+/document/signed/?', scope.get('path', '')):
            limit = self.config.signed_pdf_max_bytes + MULTIPART_OVERHEAD_BYTES
        lengths = [value for key, value in scope['headers'] if key == b'content-length']
        if lengths:
            try:
                if len(lengths) != 1 or not lengths[0].isdigit():
                    raise ValueError
                announced = int(lengths[0])
            except ValueError:
                await JSONResponse({'detail': 'Content-Length inválido'}, 400)(scope, receive, send)
                return
            if announced > limit:
                await JSONResponse({'detail': 'El cuerpo de la solicitud supera el límite'}, 413)(scope, receive, send)
                return

        body = bytearray()
        try:
            with fail_after(BODY_TIMEOUT_SECONDS):
                while True:
                    message = await receive()
                    if message['type'] == 'http.disconnect':
                        return
                    chunk = message.get('body', b'')
                    oversized = len(body) + len(chunk) > limit
                    if oversized:
                        break
                    body.extend(chunk)
                    if not message.get('more_body', False):
                        break
        except TimeoutError:
            await JSONResponse({'detail': 'Se agotó el tiempo para recibir la solicitud'}, 408)(scope, receive, send)
            return
        if oversized:
            await JSONResponse({'detail': 'El cuerpo de la solicitud supera el límite'}, 413)(scope, receive, send)
            return

        async def replay_body():
            nonlocal body
            if body is None:
                return await receive()
            message = {'type': 'http.request', 'body': bytes(body), 'more_body': False}
            body = None
            return message

        await self.app(scope, replay_body, send)
