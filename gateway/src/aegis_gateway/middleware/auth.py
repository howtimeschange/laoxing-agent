"""
Auth Middleware — validates bearer token on every request.
"""

from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware

# Default token (used if config not present)
DEFAULT_TOKEN = "aegis-dev-token-change-me"

# Try to read token from config
_token: str | None = None


def _get_token() -> str:
    global _token
    if _token is None:
        config_path = Path.home() / ".aegis" / "config.yaml"
        if config_path.exists():
            try:
                import yaml

                with open(config_path) as f:
                    config = yaml.safe_load(f)
                _token = config.get("gateway", {}).get("token", DEFAULT_TOKEN)
            except Exception:
                _token = DEFAULT_TOKEN
        else:
            _token = DEFAULT_TOKEN
    return _token


class AuthMiddleware(BaseHTTPMiddleware):
    """
    Validates Bearer token on all /v1/* routes.

    Exempts: /health, /v1/openapi.json
    """

    EXEMPT_PATHS = {"/health", "/v1/openapi.json", "/docs", "/redoc", "/openapi.json"}

    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        # Exempt certain paths
        if path in self.EXEMPT_PATHS or path.startswith("/docs") or path.startswith("/redoc"):
            return await call_next(request)

        # All /v1/* routes require auth
        if path.startswith("/v1/"):
            auth_header = request.headers.get("Authorization", "")
            if not auth_header.startswith("Bearer "):
                raise HTTPException(status_code=401, detail="Missing Authorization header")

            token = auth_header[7:]  # Strip "Bearer "
            expected = _get_token()

            if not secrets.compare_digest(token, expected):
                raise HTTPException(status_code=401, detail="Invalid token")

        return await call_next(request)
