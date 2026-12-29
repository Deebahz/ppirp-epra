"""Initial PPIRP relational and pgvector schema."""
from pathlib import Path

from alembic import op

revision = "0001_data_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    ddl_path = Path(__file__).with_suffix(".sql")
    for statement in ddl_path.read_text(encoding="utf-8").split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade():
    for table in (
        "chat_messages", "chat_sessions", "validation_logs", "ingestion_record_errors", "ingestion_logs",
        "approval_events", "legal_chunks", "legal_document_versions", "legal_documents",
        "fuel_prices", "price_periods", "publications", "admin_users", "fuel_types",
        "town_aliases", "towns", "counties",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
