from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, set_current_tenant
from app.models import User, Tenant
from app.security import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def _extract_payload(token: str | None) -> dict:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token missing")
    try:
        return decode_token(token)
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid ya expired token")


async def current_user(
    token: str | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Normal tenant-scoped user. Sets tenant context on request.
    Rejects superadmin tokens here (use current_superadmin for that).
    """
    payload = _extract_payload(token)
    try:
        user_id = int(payload["sub"])
        tenant_id = payload.get("tenant_id")
        if tenant_id is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Tenant context missing")
        tenant_id = int(tenant_id)
    except (ValueError, KeyError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Malformed token")

    # Set tenant context — all subsequent queries auto-filtered
    set_current_tenant(tenant_id)

    # Verify tenant is active
    tenant = await db.get(Tenant, tenant_id)
    if not tenant or tenant.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tenant suspended ya nahi mila")

    user = await db.get(User, user_id)
    if not user or user.tenant_id != tenant_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User nahi mila")

    return user


async def current_superadmin(
    token: str | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Superadmin — tenant_id=None. No tenant context set (sees everything).
    Only use in /api/admin/* routes.
    """
    payload = _extract_payload(token)
    try:
        user_id = int(payload["sub"])
        if payload.get("tenant_id") is not None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not a superadmin token")
    except (ValueError, KeyError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Malformed token")

    set_current_tenant(None)  # no auto-filter

    user = await db.get(User, user_id)
    if not user or user.tenant_id is not None or user.role != "superadmin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Superadmin only")

    return user


def require_role(*roles: str):
    """Usage: user = Depends(require_role('admin'))"""
    async def checker(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Forbidden")
        return user
    return checker