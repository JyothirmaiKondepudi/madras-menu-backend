"""event outbox; dish references without foreign keys

- event_outbox: user and organization events waiting to be sent to the menu
  engine (Pub/Sub first, a direct signed POST as fallback).
- quote_dishes.menu_item_id and pricing_adjustments.menu_item_id keep their
  values, but lose their foreign keys: dishes now live in the menu engine's
  own database. The old dish tables, if this database still has them, are
  left alone here; scripts/drop_moved_dish_tables.py removes them once their
  move to the engine's database is verified.

Revision ID: d4a8e2f6b1c9
Revises: c3e1b7a94d20
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "d4a8e2f6b1c9"
down_revision: Union[str, Sequence[str], None] = "c3e1b7a94d20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "event_outbox",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("data", pg.JSONB(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_error", sa.Text()),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("sent_via", sa.String()),
    )
    op.create_index("event_outbox_pending", "event_outbox", ["next_attempt_at"],
                    postgresql_where=sa.text("sent_at IS NULL"))
    op.execute("ALTER TABLE quote_dishes DROP CONSTRAINT IF EXISTS quote_dishes_menu_item_id_fkey")
    op.execute("ALTER TABLE pricing_adjustments DROP CONSTRAINT IF EXISTS pricing_adjustments_menu_item_id_fkey")


def downgrade() -> None:
    # the dish foreign keys are not restored: their target may no longer be in this database
    op.drop_table("event_outbox")
