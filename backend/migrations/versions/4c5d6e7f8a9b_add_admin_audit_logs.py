"""add admin audit logs

Revision ID: 4c5d6e7f8a9b
Revises: 841b71b7fd07
Create Date: 2026-12-28
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "4c5d6e7f8a9b"
down_revision = "841b71b7fd07"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "audit_logs",
        sa.Column("audit_id", sa.BigInteger(), primary_key=True),
        sa.Column("admin_id", sa.BigInteger(), sa.ForeignKey("admin_users.admin_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("entity_type", sa.String(length=50)),
        sa.Column("entity_id", sa.BigInteger()),
        sa.Column("details", postgresql.JSONB()),
        sa.Column("ip_address", sa.String(length=45)),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_audit_logs_occurred", "audit_logs", ["occurred_at"])
    op.create_index("ix_audit_logs_admin", "audit_logs", ["admin_id", "occurred_at"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action", "occurred_at"])


def downgrade():
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_index("ix_audit_logs_admin", table_name="audit_logs")
    op.drop_index("ix_audit_logs_occurred", table_name="audit_logs")
    op.drop_table("audit_logs")
