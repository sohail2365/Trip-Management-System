"""
Multi-tenant migration script.
Idempotent — safe to re-run multiple times.

Chalao:
    python -m scripts.migrate_multitenant --dry-run   # check only
    python -m scripts.migrate_multitenant             # actually migrate

NOTE: DATABASE_URL must be direct/session connection (port 5432),
      NOT transaction pooler (port 6543). DDL fails on transaction pooler.
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import text
from app.database import engine


# All business tables that need tenant_id
TENANT_TABLES = [
    "users", "clients", "vehicles", "drivers", "conductors",
    "trips", "trip_vehicles", "trip_waypoints",
    "vehicle_maintenance", "app_settings", "staff_payments", "receipts",
]

# users stays nullable (superadmin = tenant_id NULL)
NOT_NULL_TABLES = [t for t in TENANT_TABLES if t != "users"]

# (table, old_single_col, new_constraint_name, new_cols)
# Old single-column unique constraints must be dropped and replaced with
# per-tenant versions. Constraint names vary, so we detect dynamically.
UNIQUE_CHANGES = [
    ("users",    "email",          "uq_user_tenant_email",     "tenant_id, email"),
    ("vehicles", "reg_no",         "uq_vehicle_tenant_reg",    "tenant_id, reg_no"),
    ("vehicles", "diary_number",   "uq_vehicle_tenant_diary",  "tenant_id, diary_number"),
    ("receipts", "receipt_number", "uq_receipt_tenant_number", "tenant_id, receipt_number"),
]


# ─────────────────────────────────────────────────────────
# STEPS
# ─────────────────────────────────────────────────────────

async def step_preflight(conn):
    print("\n[PREFLIGHT]")
    r = await conn.execute(text("SELECT version()"))
    print(f"  DB: {r.scalar()[:70]}...")

    r = await conn.execute(text("""
        SELECT table_name FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_name = ANY(:tables)
    """), {"tables": TENANT_TABLES})
    found = {row[0] for row in r}
    missing = set(TENANT_TABLES) - found

    if missing:
        print(f"  ❌ Missing tables: {sorted(missing)}")
        print("     Pehle scripts.migrate chalao + tables create karo.")
        sys.exit(1)

    print(f"  ✓ All {len(TENANT_TABLES)} tables present")


async def step_tenants_table(conn):
    print("\n[1/7] tenants table")
    await conn.execute(text("""
        CREATE TABLE IF NOT EXISTS tenants (
            id SERIAL PRIMARY KEY,
            slug VARCHAR(50) UNIQUE NOT NULL,
            name VARCHAR(150) NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'active',
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        )
    """))
    print("  ✓ ensured")


async def step_default_tenant(conn) -> int:
    print("\n[2/7] default tenant")
    await conn.execute(text("""
        INSERT INTO tenants (slug, name) VALUES ('default', 'My Company')
        ON CONFLICT (slug) DO NOTHING
    """))
    r = await conn.execute(text("SELECT id FROM tenants WHERE slug = 'default'"))
    tid = r.scalar()
    print(f"  ✓ default tenant id = {tid}")
    return tid


async def step_add_columns(conn):
    print("\n[3/7] tenant_id columns")
    for t in TENANT_TABLES:
        await conn.execute(text(f"""
            ALTER TABLE {t} ADD COLUMN IF NOT EXISTS tenant_id INTEGER
                REFERENCES tenants(id) ON DELETE CASCADE
        """))
        print(f"  ✓ {t}")


async def step_backfill(conn, tenant_id: int):
    print(f"\n[4/7] backfill → tenant {tenant_id}")
    total = 0
    for t in TENANT_TABLES:
        r = await conn.execute(text(
            f"UPDATE {t} SET tenant_id = :tid WHERE tenant_id IS NULL"
        ), {"tid": tenant_id})
        if r.rowcount:
            print(f"  ✓ {t}: {r.rowcount} rows updated")
            total += r.rowcount
    print(f"  → total {total} rows backfilled")


async def step_not_null(conn):
    print("\n[5/7] NOT NULL constraints")
    for t in NOT_NULL_TABLES:
        r = await conn.execute(text(
            f"SELECT COUNT(*) FROM {t} WHERE tenant_id IS NULL"
        ))
        null_count = r.scalar()
        if null_count > 0:
            print(f"  ⚠ {t}: {null_count} NULL rows, skipping NOT NULL")
            continue

        # Check current nullability
        r = await conn.execute(text("""
            SELECT is_nullable FROM information_schema.columns
            WHERE table_name = :t AND column_name = 'tenant_id'
        """), {"t": t})
        if r.scalar() == "NO":
            print(f"  ✓ {t}: already NOT NULL")
            continue

        await conn.execute(text(f"ALTER TABLE {t} ALTER COLUMN tenant_id SET NOT NULL"))
        print(f"  ✓ {t}: NOT NULL set")


async def step_unique_constraints(conn):
    print("\n[6/7] unique constraints (global → per-tenant)")

    for table, old_col, new_name, new_cols in UNIQUE_CHANGES:
        # Drop old single-column unique constraint (dynamic name detection)
        await conn.execute(text(f"""
            DO $$
            DECLARE con_name text;
            BEGIN
                SELECT conname INTO con_name FROM pg_constraint
                WHERE conrelid = '{table}'::regclass
                  AND contype = 'u'
                  AND array_length(conkey, 1) = 1
                  AND conkey[1] = (
                      SELECT attnum FROM pg_attribute
                      WHERE attrelid = '{table}'::regclass
                        AND attname = '{old_col}'
                  );
                IF con_name IS NOT NULL THEN
                    EXECUTE format('ALTER TABLE {table} DROP CONSTRAINT %I', con_name);
                END IF;
            END $$;
        """))

        # Add new per-tenant unique constraint (idempotent)
        await conn.execute(text(f"""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = '{new_name}'
                ) THEN
                    ALTER TABLE {table} ADD CONSTRAINT {new_name} UNIQUE ({new_cols});
                END IF;
            END $$;
        """))
        print(f"  ✓ {table}: {new_name} ({new_cols})")

    # app_settings: one row per tenant
    await conn.execute(text("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'uq_app_settings_tenant'
            ) THEN
                ALTER TABLE app_settings ADD CONSTRAINT uq_app_settings_tenant UNIQUE (tenant_id);
            END IF;
        END $$;
    """))
    print("  ✓ app_settings: uq_app_settings_tenant (tenant_id)")


async def step_indexes(conn):
    print("\n[7/7] indexes")
    for t in TENANT_TABLES:
        if t == "app_settings":
            continue  # unique constraint already provides index
        await conn.execute(text(
            f"CREATE INDEX IF NOT EXISTS ix_{t}_tenant ON {t}(tenant_id)"
        ))
        print(f"  ✓ ix_{t}_tenant")


async def step_verify(conn):
    print("\n[VERIFY]")
    ok = True

    for t in NOT_NULL_TABLES:
        r = await conn.execute(text(
            f"SELECT COUNT(*) FROM {t} WHERE tenant_id IS NULL"
        ))
        if r.scalar() > 0:
            print(f"  ❌ {t}: NULL tenant_id rows remain")
            ok = False

    for _, _, new_name, _ in UNIQUE_CHANGES:
        r = await conn.execute(text(
            "SELECT EXISTS(SELECT 1 FROM pg_constraint WHERE conname = :n)"
        ), {"n": new_name})
        if not r.scalar():
            print(f"  ❌ Missing constraint: {new_name}")
            ok = False

    r = await conn.execute(text(
        "SELECT EXISTS(SELECT 1 FROM pg_constraint WHERE conname = 'uq_app_settings_tenant')"
    ))
    if not r.scalar():
        print("  ❌ Missing constraint: uq_app_settings_tenant")
        ok = False

    if ok:
        print("  ✓ all checks passed")


# ─────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────

async def main(dry_run: bool = False):
    print("=" * 60)
    print(f"Multi-tenant migration {'[DRY-RUN]' if dry_run else '[LIVE]'}")
    print("=" * 60)

    if dry_run:
        async with engine.connect() as conn:
            await step_preflight(conn)
        print("\n✅ Dry-run complete. No changes made.")
        return

    # Single transaction — any failure → complete rollback
    async with engine.begin() as conn:
        await step_preflight(conn)
        await step_tenants_table(conn)
        tenant_id = await step_default_tenant(conn)
        await step_add_columns(conn)
        await step_backfill(conn, tenant_id)
        await step_not_null(conn)
        await step_unique_constraints(conn)
        await step_indexes(conn)
        await step_verify(conn)

    print("\n" + "=" * 60)
    print("✅ Migration complete — committed")
    print("=" * 60)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true", help="Check only, no changes")
    args = p.parse_args()
    asyncio.run(main(args.dry_run))