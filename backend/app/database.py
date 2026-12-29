"""PostgreSQL connection setup for the PPIRP data foundation."""
import os

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker


DATABASE_URL = os.getenv(
    "DATABASE_URL"
)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    pool_recycle=1800,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def check_database() -> dict:
    with engine.connect() as conn:
        version = conn.execute(text("SELECT current_setting('server_version')")).scalar_one()
        vector = conn.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")).scalar_one_or_none()
        migration = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar_one_or_none()
    if vector is None:
        raise RuntimeError("pgvector extension is missing; run `alembic upgrade head`.")
    if migration is None:
        raise RuntimeError("Database schema migration has not been applied.")
    return {"status": "ok", "postgres_version": version, "pgvector_version": vector,
            "schema_revision": migration}
