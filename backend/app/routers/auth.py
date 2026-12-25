import re
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import Tenant, User, AppSettings
from app.schemas import UserRegister, UserLogin, TokenResponse, UserOut
from app.security import hash_password, verify_password, create_token
from app.deps import current_user

router = APIRouter(prefix="/auth", tags=["auth"])


def _slugify(text: str) -> str:
    """Company name → URL-safe slug."""
    s = text.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")[:40] or "tenant"


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(payload: UserRegister, db: AsyncSession = Depends(get_db)):
    """
    Naya tenant + admin user + default AppSettings.
    Signup se seedha login (token return hota hai).
    """
    if not settings.ALLOW_SIGNUP:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Signup is disabled")

    # Email globally unique — login by email unambiguous rakhne ke liye
    existing_user = await db.scalar(select(User).where(User.email == payload.email))
    if existing_user:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Ye email already registered hai. Login karo ya doosra email use karo.",
        )

    # Slug resolve (provided ya auto-generate)
    if payload.tenant_slug:
        slug = payload.tenant_slug
        if not re.match(r"^[a-z0-9][a-z0-9-]*[a-z0-9]$", slug):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Slug format: lowercase letters/numbers/hyphens, 2-50 chars",
            )
        existing_tenant = await db.scalar(select(Tenant).where(Tenant.slug == slug))
        if existing_tenant:
            raise HTTPException(status.HTTP_409_CONFLICT, "Slug already taken")
    else:
        base = _slugify(payload.company_name)
        slug = base
        counter = 1
        while await db.scalar(select(Tenant).where(Tenant.slug == slug)):
            slug = f"{base}-{counter}"
            counter += 1

    # Tenant banao
    tenant = Tenant(slug=slug, name=payload.company_name)
    db.add(tenant)
    await db.flush()  # tenant.id milega

    # Admin user
    user = User(
        tenant_id=tenant.id,
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        password=hash_password(payload.password),
        role="admin",
    )
    db.add(user)

    # Default AppSettings
    db.add(AppSettings(tenant_id=tenant.id))

    await db.commit()
    await db.refresh(user)

    token = create_token(user.id, tenant.id, user.role)
    return TokenResponse(access_token=token)


@router.post("/login", response_model=TokenResponse)
async def login(payload: UserLogin, db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(User).where(User.email == payload.email))).scalars().all()

    if not rows:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    if len(rows) > 1:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Multiple accounts with this email. Contact admin.",
        )

    user = rows[0]
    if not verify_password(payload.password, user.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    if user.tenant_id is not None:
        tenant = await db.get(Tenant, user.tenant_id)
        if not tenant or tenant.status != "active":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Tenant suspended")

    token = create_token(user.id, user.tenant_id, user.role)
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(current_user)):
    return user