from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import deferred

from database import Base


class OrgBranding(Base):
    """How an organization's web app looks: colours, glow and logo. One row
    per organization, created on its first save; no row reads as defaults."""

    __tablename__ = "org_branding"
    __table_args__ = (
        CheckConstraint(
            "accent_hex ~ '^#[0-9a-f]{6}$'", name="org_branding_accent_hex_check"
        ),
        CheckConstraint(
            "background_hex ~ '^#[0-9a-f]{6}$'", name="org_branding_background_hex_check"
        ),
        CheckConstraint("glow BETWEEN 0 AND 100", name="org_branding_glow_check"),
        CheckConstraint(
            "logo_type IN ('image/png', 'image/jpeg', 'image/webp')",
            name="org_branding_logo_type_check",
        ),
        CheckConstraint(
            "(logo IS NULL) = (logo_type IS NULL)", name="org_branding_logo_pair_check"
        ),
    )

    orgId = Column(
        "org_id",
        UUID(as_uuid=True),
        ForeignKey("organizations.org_id", ondelete="CASCADE"),
        primary_key=True,
    )
    # "#rrggbb", stored lower-case; null = the app's default
    accentHex = Column("accent_hex", String)
    backgroundHex = Column("background_hex", String)
    # 0-100; 0 = a plain background, null = the app's default
    glow = Column("glow", SmallInteger)
    # the image itself, until file storage exists (BE-20); PNG, JPEG or WebP, <= 500 KB
    logo = deferred(Column("logo", LargeBinary))  # loaded only when asked for
    logoType = Column("logo_type", String)
    # bumped on every change; the logo URL carries it so caches can keep it forever
    version = Column("version", Integer, nullable=False, server_default="0")
    updatedBy = Column("updated_by", UUID(as_uuid=True))
    updatedAt = Column(
        "updated_at",
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
