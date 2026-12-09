from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def _lower(value: str) -> str:
    return value.lower()


# "#rrggbb", stored lower-case
HexColour = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$"), AfterValidator(_lower)]


class BrandingUpdate(BaseModel):
    """PUT /organizations/me/branding. A field left out is kept; null clears it."""

    model_config = ConfigDict(extra="forbid")

    accentHex: HexColour | None = None
    backgroundHex: HexColour | None = None
    # 0 = a plain background
    glow: Annotated[int, Field(ge=0, le=100)] | None = None


class BrandingOut(BaseModel):
    accentHex: str | None
    backgroundHex: str | None
    glow: int | None
    # /api/v1/organizations/{orgId}/logo?v={version}, or null with no logo
    logoUrl: str | None
    version: int
