"""PostGIS geometry columns (only when the extension is available; SQLite keeps WKT + lat/lon)

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

GEO = [("project_site", "POINT"), ("parcel", "MULTIPOLYGON")]


def _has_postgis(bind):
    if bind.dialect.name != "postgresql":
        return False
    return bool(bind.execute(sa.text("select 1 from pg_available_extensions where name='postgis'")).scalar())


def upgrade():
    bind = op.get_bind()
    if not _has_postgis(bind):
        return
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    for table, kind in GEO:
        op.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS geom geometry({kind}, 4326)")
        op.execute(f"CREATE INDEX IF NOT EXISTS ix_{table}_geom ON {table} USING gist (geom)")
    op.execute("UPDATE project_site SET geom = ST_SetSRID(ST_MakePoint(lon, lat), 4326) WHERE lat IS NOT NULL AND geom IS NULL")
    op.execute("UPDATE parcel SET geom = ST_Multi(ST_GeomFromText(geom_wkt, 4326)) WHERE geom_wkt IS NOT NULL AND geom IS NULL")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table, _ in GEO:
        op.execute(f"ALTER TABLE {table} DROP COLUMN IF EXISTS geom")
