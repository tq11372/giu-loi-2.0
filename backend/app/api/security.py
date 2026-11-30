"""Enterprise Security Layer: Signed HS256 JWT + RBAC + Multi-Tenancy + LLM Quota + Headers.

Zero extra third-party crypto dependencies (uses Python stdlib `hmac`, `hashlib`, `base64`).
Backward compatible: when neither `GIU_LOI_JWT_SECRET` nor `GIU_LOI_API_KEY` is configured,
runs in open demo mode (`tenant_id="default"`, `role=ADMIN`) so local & contest demos work
out of the box with zero login friction.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import time
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict

from app.api.state_store import SharedKeyValueStore

_TENANT_SAFE_RE = re.compile(r"[^a-zA-Z0-9._-]")


class UserRole(StrEnum):
    """Role-Based Access Control (RBAC) levels for Fintech promotion governance."""

    VIEWER = "VIEWER"
    MARKETING = "MARKETING"
    OPS_QA = "OPS_QA"
    APPROVER = "APPROVER"
    ADMIN = "ADMIN"


VERIFY_ROLES: frozenset[UserRole] = frozenset(
    {UserRole.MARKETING, UserRole.OPS_QA, UserRole.APPROVER, UserRole.ADMIN}
)
REGRESSION_WRITE_ROLES: frozenset[UserRole] = frozenset(
    {UserRole.OPS_QA, UserRole.APPROVER, UserRole.ADMIN}
)
CI_GATE_ROLES: frozenset[UserRole] = frozenset(
    {UserRole.OPS_QA, UserRole.APPROVER, UserRole.ADMIN}
)


class TenantContext(BaseModel):
    """Resolved authenticated identity and tenant boundary for an incoming API request."""

    model_config = ConfigDict(extra="forbid")

    tenant_id: str = "default"
    user_id: str = "local-demo"
    role: UserRole = UserRole.ADMIN
    auth_mode: Literal["OPEN_DEMO", "API_KEY", "BEARER_JWT"] = "OPEN_DEMO"


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    pad = "=" * ((4 - len(encoded) % 4) % 4)
    return base64.urlsafe_b64decode(encoded + pad)


def sanitize_tenant_id(raw: str | None) -> str:
    cleaned = _TENANT_SAFE_RE.sub("", (raw or "").strip())[:60]
    return cleaned or "default"


def issue_hs256_token(
    *,
    secret: str,
    user_id: str,
    tenant_id: str = "default",
    role: UserRole = UserRole.OPS_QA,
    ttl_seconds: int = 3_600,
) -> str:
    """Issue a standard RFC-7519 HS256 JWT carrying `sub`, `tenant_id`, `role`, and `exp`."""
    header = {"alg": "HS256", "typ": "JWT"}
    now = int(time.time())
    payload = {
        "sub": user_id,
        "tenant_id": sanitize_tenant_id(tenant_id),
        "role": role.value,
        "iat": now,
        "exp": now + max(1, ttl_seconds),
    }
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"


def verify_hs256_token(token: str, secret: str) -> TenantContext:
    """Verify an HS256 JWT and return a cryptographically bound `TenantContext`."""
    parts = token.strip().split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=401, detail="Bearer token không đúng định dạng JWT.")
    h_b64, p_b64, s_b64 = parts
    try:
        header = json.loads(_b64url_decode(h_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
        provided_sig = _b64url_decode(s_b64)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Không thể giải mã Bearer JWT.") from exc

    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise HTTPException(status_code=401, detail="Thuật toán JWT không được hỗ trợ (yêu cầu HS256).")

    expected_sig = hmac.new(
        secret.encode("utf-8"), f"{h_b64}.{p_b64}".encode("ascii"), hashlib.sha256
    ).digest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise HTTPException(status_code=401, detail="Chữ ký Bearer JWT không hợp lệ.")

    if not isinstance(payload, dict):
        raise HTTPException(status_code=401, detail="Payload JWT không hợp lệ.")

    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or time.time() > float(exp):
        raise HTTPException(status_code=401, detail="Bearer JWT đã hết hạn.")

    raw_role = str(payload.get("role", UserRole.VIEWER.value)).upper()
    try:
        role = UserRole(raw_role)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=f"Vai trò RBAC không hợp lệ: {raw_role}") from exc

    sub = str(payload.get("sub", "")).strip()
    if not sub:
        raise HTTPException(status_code=401, detail="Bearer JWT thiếu trường `sub`.")

    return TenantContext(
        tenant_id=sanitize_tenant_id(str(payload.get("tenant_id", "default"))),
        user_id=sub[:100],
        role=role,
        auth_mode="BEARER_JWT",
    )


class AuthManager:
    """Resolves `TenantContext` and enforces RBAC across API routes."""

    def __init__(
        self,
        *,
        api_key: str = "",
        jwt_secret: str = "",
    ) -> None:
        self.api_key = api_key.strip()
        self.jwt_secret = jwt_secret.strip()

    @property
    def auth_enforced(self) -> bool:
        return bool(self.api_key or self.jwt_secret)

    def resolve_context(self, request: Request, *, require_auth: bool = False) -> TenantContext:
        auth_header = request.headers.get("authorization", "").strip()
        api_key_header = request.headers.get("x-api-key", "").strip()
        header_tenant = sanitize_tenant_id(request.headers.get("x-tenant-id"))

        # 1. Signed Bearer JWT takes top precedence when configured
        if auth_header.lower().startswith("bearer "):
            if not self.jwt_secret:
                raise HTTPException(
                    status_code=401,
                    detail="Máy chủ chưa cấu hình `GIU_LOI_JWT_SECRET` để xác thực Bearer token.",
                )
            return verify_hs256_token(auth_header[7:].strip(), self.jwt_secret)

        # 2. Static X-API-Key authentication (machine-to-machine CI/CD webhook)
        if self.api_key and api_key_header:
            if hmac.compare_digest(api_key_header, self.api_key):
                actor = request.headers.get("x-actor-id", "").strip()[:100] or "api-key-client"
                return TenantContext(
                    tenant_id=header_tenant,
                    user_id=actor,
                    role=UserRole.ADMIN,
                    auth_mode="API_KEY",
                )
            raise HTTPException(
                status_code=401,
                detail="Mã xác thực `X-API-Key` không đúng.",
            )

        # 3. Reject missing credentials on protected endpoints when auth is configured
        if self.auth_enforced and require_auth:
            raise HTTPException(
                status_code=401,
                detail="Thiếu xác thực (`Authorization: Bearer <JWT>` hoặc `X-API-Key`).",
            )

        # 4. Open demo mode (or public read route): respect X-Tenant-ID for multi-tenant isolation
        return TenantContext(
            tenant_id=header_tenant,
            user_id="local-demo",
            role=UserRole.ADMIN if not self.auth_enforced else UserRole.VIEWER,
            auth_mode="OPEN_DEMO",
        )

    @staticmethod
    def require_role(ctx: TenantContext, allowed_roles: frozenset[UserRole]) -> None:
        if ctx.role not in allowed_roles:
            allowed_str = ", ".join(sorted(r.value for r in allowed_roles))
            raise HTTPException(
                status_code=403,
                detail=(
                    f"Vai trò `{ctx.role.value}` không có quyền thực hiện thao tác này "
                    f"(yêu cầu: {allowed_str})."
                ),
            )


class DailyTenantQuotaGuard:
    """Per-tenant daily LLM/Vision API budget guard backed by Redis or memory."""

    def __init__(
        self,
        store: SharedKeyValueStore,
        max_calls_per_tenant_day: int | None = None,
    ) -> None:
        self._store = store
        self.max_calls_per_tenant_day = (
            max_calls_per_tenant_day
            if max_calls_per_tenant_day is not None
            else int(os.environ.get("GIU_LOI_MAX_LLM_CALLS_PER_TENANT_DAY", "500"))
        )

    def reserve_call(self, tenant_id: str) -> bool:
        """Reserve one provider request. Cached responses and local grammar do not call this."""
        if self.max_calls_per_tenant_day <= 0:
            return True
        day_str = datetime.now(UTC).strftime("%Y-%m-%d")
        key = f"giuloi:llm_quota:{sanitize_tenant_id(tenant_id)}:{day_str}"
        used = self._store.increment_with_ttl(key, ttl_seconds=90_000)
        return used <= self.max_calls_per_tenant_day


def apply_security_headers(response: Response, *, is_https: bool = False) -> None:
    """Attach standard OWASP HTTP security headers onto every API response."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if is_https:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
