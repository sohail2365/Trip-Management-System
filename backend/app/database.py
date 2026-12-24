from contextvars import ContextVar
from sqlalchemy import event
from sqlalchemy.orm import Session, with_loader_criteria
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool
from app.config import settings


# ═══════════════════════════════════════════════════════
# TENANT CONTEXT
# ═══════════════════════════════════════════════════════

_current_tenant_id: ContextVar[int | None] = ContextVar("current_tenant_id", default=None)


def set_current_tenant(tenant_id: int | None):
    """Set current tenant for this request/task. Returns token for reset."""
    return _current_tenant_id.set(tenant_id)


def reset_current_tenant(token):
    """Restore previous tenant (use in finally block)."""
    _current_tenant_id.reset(token)


def get_current_tenant() -> int | None:
    """Get current tenant ID. None = superadmin / no context."""
    return _current_tenant_id.get()


# ═══════════════════════════════════════════════════════
# ENGINE / SESSION
# ═══════════════════════════════════════════════════════

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    poolclass=NullPool,
    pool_pre_ping=True,
    connect_args={
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
        "server_settings": {"jit": "off"},
    },
)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class TenantMixin:
    """Marker: any model inheriting this gets auto tenant-filtering.
    Model MUST have a `tenant_id` column.
    """
    pass


# ═══════════════════════════════════════════════════════
# AUTO-FILTER SELECTs by tenant
# ═══════════════════════════════════════════════════════

@event.listens_for(Session, "do_orm_execute")
def _add_tenant_filter(execute_state):
    """
    Every ORM SELECT automatically gets `WHERE tenant_id = current_tenant`
    for any model that inherits TenantMixin.

    Skipped if:
      - Not a SELECT (inserts/updates handled differently)
      - Column/relationship lazy load (parent already filtered)
      - No tenant context (superadmin, background scheduler)
    """
    if (
        execute_state.is_select
        and not execute_state.is_column_load
        and not execute_state.is_relationship_load
    ):
        tenant_id = _current_tenant_id.get()
        if tenant_id is not None:
            execute_state.statement = execute_state.statement.options(
                with_loader_criteria(
                    TenantMixin,
                    lambda cls: cls.tenant_id == tenant_id,
                    include_aliases=True,
                )
            )


# ═══════════════════════════════════════════════════════
# AUTO-SET tenant_id on INSERT
# ═══════════════════════════════════════════════════════

@event.listens_for(Session, "before_flush")
def _set_tenant_on_new(session, flush_context, instances):
    """
    New objects automatically get tenant_id from context (if not already set).
    Superadmin / scheduler (no context) → tenant_id stays None → validation error.
    """
    tenant_id = _current_tenant_id.get()
    if tenant_id is None:
        return
    for obj in session.new:
        if isinstance(obj, TenantMixin) and getattr(obj, "tenant_id", None) is None:
            obj.tenant_id = tenant_id


# ═══════════════════════════════════════════════════════
# DB DEPENDENCY
# ═══════════════════════════════════════════════════════

async def get_db():
    async with SessionLocal() as session:
        yield session


async def init_db():
    from app import models  # noqa
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)