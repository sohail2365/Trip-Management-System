from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, SessionLocal
from app.deps import current_superadmin
from app.models import Tenant, User, AppSettings
from app.schemas import TenantCreate, TenantOut, TenantStatusUpdate
from app.security import hash_password

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(current_superadmin)])


@router.get("/tenants", response_model=list[TenantOut])
async def list_tenants(db: AsyncSession = Depends(get_db)):
    """Superadmin sees all tenants (no tenant context → no filter)."""
    rows = (await db.execute(select(Tenant).order_by(Tenant.id))).scalars().all()
    return rows


@router.post("/tenants", response_model=TenantOut, status_code=201)
async def create_tenant(payload: TenantCreate, db: AsyncSession = Depends(get_db)):
    existing = await db.scalar(select(Tenant).where(Tenant.slug == payload.slug))
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Slug already taken")

    tenant = Tenant(slug=payload.slug, name=payload.name)
    db.add(tenant)
    await db.flush()

    user = User(
        tenant_id=tenant.id,
        name=payload.admin_name,
        email=payload.admin_email,
        password=hash_password(payload.admin_password),
        role="admin",
    )
    db.add(user)
    db.add(AppSettings(tenant_id=tenant.id))
    await db.commit()
    await db.refresh(tenant)
    return tenant


@router.patch("/tenants/{tenant_id}/status", response_model=TenantOut)
async def update_tenant_status(
    tenant_id: int,
    payload: TenantStatusUpdate,
    db: AsyncSession = Depends(get_db),
):
    tenant = await db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(404, "Tenant not found")
    tenant.status = payload.status
    await db.commit()
    await db.refresh(tenant)
    return tenant


@router.delete("/tenants/{tenant_id}", status_code=204)
async def delete_tenant(tenant_id: int, db: AsyncSession = Depends(get_db)):
    """Hard delete — cascade sab kuch delete ho jayega. Careful!"""
    tenant = await db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(404, "Tenant not found")
    await db.delete(tenant)
    await db.commit()