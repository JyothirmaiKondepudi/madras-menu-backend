"""org branding

Per-organization look for the web app (Settings -> Infra -> Branding):
accent and background colours, glow strength, and the logo image itself,
kept in the database until file storage exists (BE-20). One row per
organization, deleted with it; an organization with no row uses defaults.

Revision ID: c3e1b7a94d20
Revises: 3f1c9a7e2d40
Create Date: 2026-11-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'c3e1b7a94d20'
down_revision: Union[str, Sequence[str], None] = '3f1c9a7e2d40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'org_branding',
        sa.Column('org_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('accent_hex', sa.String(), nullable=True),
        sa.Column('background_hex', sa.String(), nullable=True),
        sa.Column('glow', sa.SmallInteger(), nullable=True),
        sa.Column('logo', sa.LargeBinary(), nullable=True),
        sa.Column('logo_type', sa.String(), nullable=True),
        sa.Column('version', sa.Integer(), server_default='0', nullable=False),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("accent_hex ~ '^#[0-9a-f]{6}$'", name='org_branding_accent_hex_check'),
        sa.CheckConstraint("background_hex ~ '^#[0-9a-f]{6}$'", name='org_branding_background_hex_check'),
        sa.CheckConstraint('glow BETWEEN 0 AND 100', name='org_branding_glow_check'),
        sa.CheckConstraint(
            "logo_type IN ('image/png', 'image/jpeg', 'image/webp')", name='org_branding_logo_type_check'
        ),
        sa.CheckConstraint('(logo IS NULL) = (logo_type IS NULL)', name='org_branding_logo_pair_check'),
        sa.ForeignKeyConstraint(
            ['org_id'], ['organizations.org_id'], name='org_branding_org_id_fkey', ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('org_id'),
    )


def downgrade() -> None:
    op.drop_table('org_branding')
