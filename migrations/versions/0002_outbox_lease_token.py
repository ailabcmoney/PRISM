"""Add fencing token to leased outbox claims.

Revision ID: 0002_outbox_lease_token
Revises: 0001_foundation
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_outbox_lease_token"
down_revision: Union[str, Sequence[str], None] = "0001_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "outbox_messages",
        sa.Column("lease_token", sa.String(100), nullable=True),
    )
    op.create_index(
        "ix_outbox_messages_lease_token",
        "outbox_messages",
        ["lease_token"],
    )


def downgrade() -> None:
    op.drop_index("ix_outbox_messages_lease_token", table_name="outbox_messages")
    op.drop_column("outbox_messages", "lease_token")
