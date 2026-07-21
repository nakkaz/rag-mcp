# mcp/rag_mcp/auth.py
import hmac

from starlette.responses import JSONResponse


def extract_token(auth_header):
    """Devuelve el token de 'Bearer <token>' o None si falta/está mal formado."""
    if not auth_header:
        return None
    parts = auth_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip() or None


class TokenAuthMiddleware:
    """Exige `Authorization: Bearer <MCP_API_KEY>`, comparado en tiempo constante."""

    def __init__(self, app, api_key):
        self.app = app
        self.api_key = api_key

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1")
                   for k, v in scope.get("headers", [])}
        # App Service termina TLS y reenvía http; honramos X-Forwarded-Proto para
        # que los redirects de Starlette no bajen a http:// (los clientes descartan
        # el Authorization al seguirlos).
        fp = headers.get("x-forwarded-proto")
        if fp:
            scope = dict(scope)
            scope["scheme"] = fp.split(",")[0].strip()
        token = extract_token(headers.get("authorization"))
        if token and hmac.compare_digest(token, self.api_key or ""):
            await self.app(scope, receive, send)
            return
        await JSONResponse({"error": "unauthorized"}, status_code=401,
                           headers={"WWW-Authenticate": "Bearer"})(scope, receive, send)
