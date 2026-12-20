"""Store pending notifications in the same transaction as the order."""

import sqlalchemy as sa
from alembic import op

revision = "61b4778507b5"
down_revision = "397882ec772c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "order_notifications",
        sa.Column("order_id", sa.Uuid(), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("order_notifications")
