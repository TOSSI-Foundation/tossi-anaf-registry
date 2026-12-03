# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# All Rights Reserved.
#
# SPDX-License-Identifier: Apache-2.0
#
#    Licensed under the Apache License, Version 2.0 (the "License"); you may
#    not use this file except in compliance with the License. You may obtain
#    a copy of the License at
#
#         http://www.apache.org/licenses/LICENSE-2.0
#
#    Unless required by applicable law or agreed to in writing, software
#    distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
#    WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
#    License for the specific language governing permissions and limitations
#    under the License.

# middleware.py
import asyncio
import hmac
import os
from typing import Optional

from fastapi import Request, status
from fastapi.responses import JSONResponse
from loguru import logger
from starlette.middleware.base import BaseHTTPMiddleware

# ---------- Write authentication (bearer token) ----------
# Every mutating request (any method other than GET/HEAD/OPTIONS) must carry
# "Authorization: Bearer <token>". The token comes from TOSSI_REGISTRY_TOKEN,
# falling back to TOSSI_AGENT_TOKEN. With neither set the check is disabled
# (dev behaviour unchanged). Reads stay open. This gate sits in front of, and
# is independent of, signature validation / owner isolation / agent approval.
REGISTRY_TOKEN_ENV = "TOSSI_REGISTRY_TOKEN"
AGENT_TOKEN_ENV = "TOSSI_AGENT_TOKEN"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# POST endpoints that only read (semantic search) and stay open like GET.
READ_ONLY_POST_PATHS = frozenset({"/rest/v1/registry-center/agent-cards/semantic-query"})


def resolve_write_token() -> str:
    """Configured write token ('' = write authentication disabled)."""
    return (os.environ.get(REGISTRY_TOKEN_ENV, "").strip()
            or os.environ.get(AGENT_TOKEN_ENV, "").strip())


def requires_write_auth(method: str, path: str) -> bool:
    if method.upper() in SAFE_METHODS:
        return False
    return (path.rstrip("/") or "/") not in READ_ONLY_POST_PATHS


def bearer_token_matches(authorization: Optional[str], expected: str) -> bool:
    """Constant-time comparison of an 'Authorization: Bearer <token>' header."""
    if not authorization or not expected:
        return False
    scheme, _, presented = authorization.strip().partition(" ")
    presented = presented.strip()
    if scheme.lower() != "bearer" or not presented:
        return False
    return hmac.compare_digest(presented.encode("utf-8"), expected.encode("utf-8"))


def _unauthorized(message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"errors": {"error": [{"errorMessage": message}]}},
        headers={"WWW-Authenticate": 'Bearer realm="registry-center"'},
    )


async def write_auth_middleware(request: Request, call_next):
    """Reject unauthenticated writes with 401 before the request body is read."""
    expected = resolve_write_token()
    if not expected or not requires_write_auth(request.method, request.url.path):
        return await call_next(request)
    authorization = request.headers.get("Authorization")
    if bearer_token_matches(authorization, expected):
        return await call_next(request)
    client_ip = request.client.host if request.client else "unknown"
    reason = "missing" if not authorization else "invalid"
    logger.warning(f"Write rejected ({reason} bearer token): {request.method} {request.url.path} client={client_ip}")
    return _unauthorized("Unauthorized: a valid bearer token is required for write operations")



class ConnectionLimitMiddleware(BaseHTTPMiddleware):
    """Connection limit middleware"""

    def __init__(self, app, max_connections: int):
        super().__init__(app)
        self.max_connections = max_connections
        self.active_connections = 0
        self._lock = asyncio.Lock()

    async def dispatch(self, request: Request, call_next):
        async with self._lock:
            if self.active_connections >= self.max_connections:
                logger.error(f"The server is at maximum connection capacity. ({self.max_connections})")
                return JSONResponse(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    content={
                        "code": status.HTTP_503_SERVICE_UNAVAILABLE,
                        "message": f"The server is at maximum connection capacity. ({self.max_connections})"
                    }
                )
            self.active_connections += 1

        try:
            response = await call_next(request)
            return response
        finally:
            async with self._lock:
                self.active_connections -= 1


class TimeoutMiddleware(BaseHTTPMiddleware):
    """Timeout control middleware"""

    def __init__(self, app, timeout_seconds: int):
        super().__init__(app)
        self.timeout_seconds = timeout_seconds

    async def dispatch(self, request: Request, call_next):
        try:
            # Apply timeout
            response = await asyncio.wait_for(
                call_next(request),
                timeout=self.timeout_seconds
            )
            return response
        except asyncio.TimeoutError:
            logger.error(f"Request processing timeout. ({self.timeout_seconds}s)")
            return JSONResponse(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                content={
                    "code": status.HTTP_504_GATEWAY_TIMEOUT,
                    "message": f"Request processing timeout. ({self.timeout_seconds}s)"
                }
            )
