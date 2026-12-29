
"""use exact EPRA town names

Revision ID: 841b71b7fd07
Revises: 0001_data_foundation
Create Date: 2026-12-17 12:47:48.357948
"""
from alembic import op
import sqlalchemy as sa


revision = "841b71b7fd07"
down_revision = "0001_data_foundation"
branch_labels = None
depends_on = None


def upgrade():
    # Remove normalized town-name lookup.
    op.drop_index(
        "ix_towns_normalized_name",
        table_name="towns"
    )

    op.drop_constraint(
        "uq_towns_normalized_name",
        "towns",
        type_="unique"
    )

    op.drop_column("towns", "normalized_name")

    # Enforce uniqueness on the original EPRA town name.
    op.create_unique_constraint(
        "uq_towns_town_name",
        "towns",
        ["town_name"]
    )

    op.create_index(
        "ix_towns_town_name",
        "towns",
        ["town_name"]
    )


def downgrade():
    # Restore the previous normalized_name column.
    op.drop_index(
        "ix_towns_town_name",
        table_name="towns"
    )

    op.drop_constraint(
        "uq_towns_town_name",
        "towns",
        type_="unique"
    )

    op.add_column(
        "towns",
        sa.Column("normalized_name", sa.String(150), nullable=True)
    )

    op.execute(
        "UPDATE towns SET normalized_name = town_name"
    )

    op.alter_column(
        "towns",
        "normalized_name",
        existing_type=sa.String(150),
        nullable=False
    )

    op.create_unique_constraint(
        "uq_towns_normalized_name",
        "towns",
        ["normalized_name"]
    )

    op.create_index(
        "ix_towns_normalized_name",
        "towns",
        ["normalized_name"]
    )
