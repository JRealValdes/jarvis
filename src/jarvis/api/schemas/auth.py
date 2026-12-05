"""Pydantic schemas for authentication (JWT)."""

from pydantic import BaseModel, Field


class TokenResponse(BaseModel):
    """POST /token and POST /token/refresh response after successful auth."""

    access_token: str = Field(description="Signed JWT.")
    token_type: str = Field(
        default="bearer", description="OAuth2 type (always bearer)."
    )
    expires_in: int | None = Field(
        default=None,
        description=(
            "Seconds until this access token expires, or null when the token "
            "has no exp claim (session until explicit logout)."
        ),
    )
