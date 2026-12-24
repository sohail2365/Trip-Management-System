from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db, set_current_tenant
from app.models import Tenant, User, AppSettings
from app.schemas import UserRegister, UserLogin, TokenResponse, UserOut
from app.security import hash_password, verify_password, create_token
from app.deps import current_user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(payload: UserRegister, db: AsyncSession = Depends(get_db)):
    """
    Public signup: naya Tenant + admin User + default AppSettings.
    ALLOW_SIGNUP=false ho to 403.
    """
    if not settings.ALLOW_SIGNUP:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Signup disabled")

    # Slug already taken?
    existing = await db.scalar(select(Tenant).where(Tenant.slug == payload.tenant_slug))
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Tenant slug already taken")

    # Email already used in this tenant? (naya tenant hai to nahi, but safe)
    # Create tenant
    tenant = Tenant(slug=payload.tenant_slug, name=payload.company_name)
    db.add(tenant)
    await db.flush()  # get tenant.id

    # Create admin user — tenant_id explicitly (no context set yet)
    user = User(
        tenant_id=tenant.id,
        name=payload.name,
        email=payload.email,
        password=hash_password(payload.password),
        role="admin",
    )
    db.add(user)

    # Create default AppSettings
    db.add(AppSettings(tenant_id=tenant.id))

    await db.commit()
    await db.refresh(user)

    token = create_token(user.id, tenant.id, user.role)
    return TokenResponse(access_token=token)


@router.post("/login", response_model=TokenResponse)
async def login(payload: UserLogin, db: AsyncSession = Depends(get_db)):
    """
    Email globally search karo (email tenant-scoped unique hai).
    Agar same email multiple tenants mein hai to error — users use unique emails.
    """
    rows = (await db.execute(select(User).where(User.email == payload.email))).scalars().all()

    if not rows:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    if len(rows) > 1:
        # Same email multiple tenants — ambiguous. Require unique emails.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Multiple accounts with this email. Contact admin.",
        )

    user = rows[0]
    if not verify_password(payload.password, user.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    if user.tenant_id is not None:
        # Verify tenant is active
        tenant = await db.get(Tenant, user.tenant_id)
        if not tenant or tenant.status != "active":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Tenant suspended")

    token = create_token(user.id, user.tenant_id, user.role)
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(current_user)):
    return user