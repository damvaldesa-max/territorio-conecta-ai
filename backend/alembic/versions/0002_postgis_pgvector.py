"""Índices espaciales (PostGIS) y vectoriales (pgvector). Solo PostgreSQL.

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    # Columna geográfica derivada de lat/lon, con índice GiST para consultas por radio
    op.execute("""
        ALTER TABLE companies ADD COLUMN IF NOT EXISTS geog geography(Point, 4326)
        GENERATED ALWAYS AS (
            CASE WHEN lat IS NOT NULL AND lon IS NOT NULL
                 THEN ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography END
        ) STORED
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_companies_geog ON companies USING GIST (geog)")
    # Índices HNSW para búsqueda semántica por similitud coseno
    for table in ("document_chunks", "competencies", "subjects", "learning_outcomes"):
        op.execute(f"CREATE INDEX IF NOT EXISTS ix_{table}_embedding ON {table} "
                   f"USING hnsw (embedding vector_cosine_ops)")


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in ("document_chunks", "competencies", "subjects", "learning_outcomes"):
        op.execute(f"DROP INDEX IF EXISTS ix_{table}_embedding")
    op.execute("DROP INDEX IF EXISTS ix_companies_geog")
    op.execute("ALTER TABLE companies DROP COLUMN IF EXISTS geog")
