"""Remove the notification outbox after restoring direct publication."""

import sqlalchemy as sa
from alembic import op

revision = "209eb7ec052f"
down_revision = "61b4778507b5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("order_notifications")


def downgrade() -> None:
    op.create_table(
        "order_notifications",
        sa.Column("order_id", sa.Uuid(), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
    )
