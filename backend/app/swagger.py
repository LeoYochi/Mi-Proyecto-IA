"""Interfaz Swagger y esquema con la misma protección en producción."""
from secrets import token_urlsafe

from fastapi.openapi.docs import get_redoc_html
from fastapi.openapi.utils import get_openapi
from fastapi.responses import HTMLResponse

from .api_contract import TAGS, enrich_schema

ASSETS = 'https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.36.0'
SCRIPT_INTEGRITY = 'sha384-fUpRgC19yPykTqzdrUbdAg8NTiu16NEKf9U12J+IJWCg8/1mEI8f2+PEIz60Wyd+'
STYLE_INTEGRITY = 'sha384-z/AtSaOHGn5MJ5auAHXUypohywlIWLBZo1jeGmhdpVIbCnFhxAH92cwdV41oyINc'


def install_openapi(app, *, development, authorization):
    def schema():
        if app.openapi_schema is None:
            app.openapi_schema = enrich_schema(get_openapi(
                title=app.title, version=app.version, description=app.description,
                contact=app.contact, routes=app.routes, tags=TAGS,
            ))
        return app.openapi_schema

    app.openapi = schema
    app.add_api_route('/openapi.json', schema, dependencies=authorization, include_in_schema=False)

    @app.get('/docs', dependencies=authorization, include_in_schema=False)
    def swagger():
        nonce = token_urlsafe(24)
        page = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Swagger UI · Taller</title>
<link rel="stylesheet" href="{ASSETS}/swagger-ui.css" integrity="{STYLE_INTEGRITY}" crossorigin="anonymous">
</head><body><div id="swagger-ui"></div>
<script src="{ASSETS}/swagger-ui-bundle.js" integrity="{SCRIPT_INTEGRITY}" crossorigin="anonymous"></script>
<script nonce="{nonce}">
SwaggerUIBundle({{
  url: '/openapi.json',
  dom_id: '#swagger-ui',
  deepLinking: true,
  validatorUrl: null,
  persistAuthorization: false,
  withCredentials: true,
  requestInterceptor: async (request) => {{
    const url = new URL(request.url, location.origin);
    if (url.origin !== location.origin || request.method !== 'POST') return request;
    if (['/api/auth/refresh', '/api/auth/logout'].includes(url.pathname)) {{
      const cookie = document.cookie.split('; ').find(value => value.startsWith('csrf='));
      if (cookie) request.headers['X-CSRF-Token'] = cookie.slice(5);
    }} else if (['/api/auth/register', '/api/auth/register/workshop'].includes(url.pathname)) {{
      const response = await fetch('/api/auth/register/csrf', {{ credentials: 'same-origin' }});
      if (!response.ok) throw new Error('No se pudo obtener la protección CSRF para el registro.');
      request.headers['X-CSRF-Token'] = (await response.json()).csrf_token;
    }}
    return request;
  }}
}});
</script></body></html>"""
        csp = ("default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
               f"script-src 'self' https://cdn.jsdelivr.net 'nonce-{nonce}'; "
               "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; img-src 'self' data: blob:; "
               "connect-src 'self'; form-action 'self'")
        return HTMLResponse(page, headers={'Content-Security-Policy': csp})

    if development:
        @app.get('/redoc', include_in_schema=False)
        def redoc():
            return get_redoc_html(openapi_url='/openapi.json', title='Taller · ReDoc')
