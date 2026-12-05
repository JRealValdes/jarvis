"""JWT payload building and signing (no FastAPI dependencies)."""

from datetime import datetime, timedelta, timezone

import jwt

from jarvis.core.config import (
    JWT_ALGORITHM,
    JWT_EXP_DELTA_SECONDS,
    get_jwt_secret_key as read_jwt_secret_key,
)


def get_jwt_secret_key() -> str:
    """
    Read the JWT signing key from Jarvis configuration.

    Returns:
        Value of ``JWT_SECRET_KEY``.

    Raises:
        RuntimeError: If the variable is not set.
    """
    return read_jwt_secret_key()


def token_expires_in_seconds() -> int | None:
    """
    Lifetime advertised to clients for newly issued tokens.

    Returns:
        Seconds until expiry, or ``None`` when tokens have no ``exp`` claim
        (``JWT_EXP_DELTA_SECONDS`` is ``0`` or negative).
    """
    if JWT_EXP_DELTA_SECONDS <= 0:
        return None
    return JWT_EXP_DELTA_SECONDS


def build_token_payload(
    *,
    sub: str,
    real_name: str | None = None,
    jarvis_name: str | None = None,
    is_female: bool | None = None,
    admin: bool | None = None,
) -> dict:
    """
    Build a JWT payload.

    When ``JWT_EXP_DELTA_SECONDS`` is ``0`` or negative, omits ``exp`` so the
    token does not expire server-side until the secret rotates or the client
    discards it.

    Args:
        sub: Subject (access_name or username).
        real_name: User's real name (extended claim after login).
        jarvis_name: Courtesy name Jarvis uses for the user.
        is_female: Gender for personalization.
        admin: Administrator privileges.

    Returns:
        Dict ready for ``jwt.encode``.
    """
    payload: dict = {"sub": sub}
    expires_in = token_expires_in_seconds()
    if expires_in is not None:
        payload["exp"] = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
    if real_name is not None:
        payload["real_name"] = real_name
    if jarvis_name is not None:
        payload["jarvis_name"] = jarvis_name
    if is_female is not None:
        payload["is_female"] = is_female
    if admin is not None:
        payload["admin"] = admin
    return payload


def build_token_payload_from_user(user: dict) -> dict:
    """
    Build a full JWT payload from a ``users`` row.

    Args:
        user: Dict returned by ``get_user_by_field``.

    Returns:
        Claims with sub, real_name, jarvis_name, is_female, admin, and optional exp.
    """
    return build_token_payload(
        sub=user["access_name"],
        real_name=user["real_name"],
        jarvis_name=user["jarvis_name"],
        is_female=bool(user["is_female"]),
        admin=bool(user["admin"]),
    )


def encode_jwt(payload: dict) -> str:
    """
    Sign a JWT payload.

    Args:
        payload: Claims (may include ``exp``).

    Returns:
        JWT token string.
    """
    return jwt.encode(payload, get_jwt_secret_key(), algorithm=JWT_ALGORITHM)


def decode_jwt_for_refresh(token: str) -> dict:
    """
    Decode a Bearer JWT for refresh, ignoring expiration.

    Signature and algorithm are still verified so only tokens this server
    issued can be renewed. Expired access tokens are accepted so the client
    can silently renew after a long pause without Basic login again.

    Args:
        token: Raw JWT string (no ``Bearer`` prefix).

    Returns:
        Decoded claims (``exp`` may be in the past).

    Raises:
        jwt.InvalidTokenError: If the token is malformed or the signature fails.
    """
    return jwt.decode(
        token,
        get_jwt_secret_key(),
        algorithms=[JWT_ALGORITHM],
        options={"verify_exp": False},
    )


def create_jwt_token(username: str) -> str:
    """
    Generate a minimal JWT (sub + optional exp) for internal use.

    Args:
        username: Identifier (sub).

    Returns:
        Signed JWT token.
    """
    return encode_jwt(build_token_payload(sub=username))
