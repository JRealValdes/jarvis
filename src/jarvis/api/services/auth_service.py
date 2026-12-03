"""Authentication use cases (Basic login → JWT, refresh)."""

import secrets

import jwt
from fastapi import HTTPException, status

from jarvis.api.schemas.auth import TokenResponse
from jarvis.api.security.jwt import (
    build_token_payload_from_user,
    decode_jwt_for_refresh,
    encode_jwt,
    token_expires_in_seconds,
)
from jarvis.infrastructure.crypto.fernet import decode_symm_crypt_key
from jarvis.infrastructure.persistence.users.repository import get_user_by_field


class AuthService:
    """User authentication and token issuance."""

    def _issue_token_for_user(self, user: dict) -> TokenResponse:
        """
        Sign a JWT for a users-row and wrap it in TokenResponse.

        Args:
            user: Dict from ``get_user_by_field``.

        Returns:
            TokenResponse with access_token and expires_in.
        """
        token = encode_jwt(build_token_payload_from_user(user))
        return TokenResponse(
            access_token=token,
            expires_in=token_expires_in_seconds(),
        )

    def login(self, username: str, password: str) -> TokenResponse:
        """
        Validate HTTP Basic credentials and return a JWT.

        Args:
            username: User access_name.
            password: Plain-text password.

        Returns:
            TokenResponse with signed access_token.

        Raises:
            HTTPException: 401 if username or password is invalid.
        """
        user = get_user_by_field("access_name", username, is_sensitive=True)

        if not user or not secrets.compare_digest(
            password, decode_symm_crypt_key(user["password"])
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
                headers={"WWW-Authenticate": "Basic"},
            )

        return self._issue_token_for_user(user)

    def refresh(self, access_token: str) -> TokenResponse:
        """
        Issue a new JWT from an existing access token (even if expired).

        Verifies signature, loads the current user row by ``sub``, and returns
        a fresh token. Clients use this for silent renew so chat stays usable
        without Basic login until the user explicitly logs out (discards the
        token). Deleted users cannot refresh.

        Args:
            access_token: Raw Bearer JWT string.

        Returns:
            TokenResponse with a new access_token.

        Raises:
            HTTPException: 401 if the token is invalid or the user no longer exists.
        """
        try:
            claims = decode_jwt_for_refresh(access_token)
        except jwt.InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            ) from None

        sub = claims.get("sub")
        if not isinstance(sub, str) or not sub:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )

        user = get_user_by_field("access_name", sub, is_sensitive=True)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )

        return self._issue_token_for_user(user)

    def build_validate_token_response(self, user: dict) -> dict:
        """
        Format the GET /validate-token response.

        Args:
            user: Decoded JWT payload.

        Returns:
            Dict with status, message, and user.
        """
        return {
            "status": "ok",
            "message": "Token is valid",
            "user": user,
        }


auth_service = AuthService()
