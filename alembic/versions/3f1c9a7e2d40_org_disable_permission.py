"""org:disable permission

Disabling an organization (org_disabled) now locks its users out, so turning
it on or off gets its own permission, held by platform_admin only. Vendors
could set it through PATCH /organizations/{org_id} before; they can't now,
because a vendor turning it on would lock their own org out for good.

No rows in other tables change.

Revision ID: 3f1c9a7e2d40
Revises: c328735b18fd
Create Date: 2026-11-24

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3f1c9a7e2d40'
down_revision: Union[str, Sequence[str], None] = 'c328735b18fd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# written out here, not read from auth/permissions.py, so this migration keeps
# doing the same thing if that list changes later
NAME = "org:disable"
DESCRIPTION = "Disable or re-enable an org; its users are locked out while it is disabled"


def upgrade() -> None:
    op.execute(
        sa.text(
            "INSERT INTO permissions (id, name, description) "
            "VALUES (gen_random_uuid(), :name, :description) ON CONFLICT (name) DO NOTHING"
        ).bindparams(name=NAME, description=DESCRIPTION)
    )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role, permission_id) "
            "SELECT 'platform_admin', id FROM permissions WHERE name = :name "
            "ON CONFLICT DO NOTHING"
        ).bindparams(name=NAME)
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT id FROM permissions WHERE name = :name)"
        ).bindparams(name=NAME)
    )
    op.execute(sa.text("DELETE FROM permissions WHERE name = :name").bindparams(name=NAME))
