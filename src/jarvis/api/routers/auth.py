"""Authentication routes: Basic login, JWT refresh, and validation."""

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBasicCredentials

from jarvis.api.dependencies import security_basic, security_bearer, verify_jwt_token
from jarvis.api.schemas.auth import TokenResponse
from jarvis.api.services.auth_service import auth_service

router = APIRouter(tags=["auth"])


@router.post("/token", response_model=TokenResponse)
def login_for_token(
    credentials: HTTPBasicCredentials = Depends(security_basic),
) -> TokenResponse:
    """
    Authenticate with HTTP Basic and return a bearer JWT.

    Args:
        credentials: Username and password (access_name / password).

    Returns:
        TokenResponse with access_token, token_type, and expires_in.

    Raises:
        HTTPException: 401 if credentials are invalid.
    """
    return auth_service.login(credentials.username, credentials.password)


@router.post("/token/refresh", response_model=TokenResponse)
def refresh_access_token(
    credentials: HTTPAuthorizationCredentials = Depends(security_bearer),
) -> TokenResponse:
    """
    Renew a bearer JWT without Basic login.

    Accepts a still-valid or already-expired access token whose signature
    verifies. Returns a fresh token for the same user. Use this so the app can
    keep the chat session after long pauses; clearing the token (logout) is
    how the session ends.

    Args:
        credentials: Authorization Bearer header (current access token).

    Returns:
        TokenResponse with a new access_token.

    Raises:
        HTTPException: 401 if the token is invalid or the user no longer exists.
    """
    return auth_service.refresh(credentials.credentials)


@router.get("/validate-token")
async def validate_token(user: dict[str, Any] = Depends(verify_jwt_token)) -> dict:
    """
    Verify that the Bearer JWT is valid (signature and expiry).

    Args:
        user: JWT payload (dependency).

    Returns:
        Dict with status, message, and user (claims).
    """
    return auth_service.build_validate_token_response(user)
