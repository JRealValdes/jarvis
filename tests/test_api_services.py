"""API service tests (no LLM or database)."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt
import pytest
from fastapi import HTTPException

from jarvis.api.services.admin_service import AdminService
from jarvis.api.services.auth_service import AuthService
from jarvis.api.services.chat_service import ChatService
from jarvis.core.config import JWT_ALGORITHM


def test_auth_service_validate_response_shape():
    user = {"sub": "u", "real_name": "R", "admin": False}
    body = AuthService().build_validate_token_response(user)
    assert body["status"] == "ok"
    assert body["user"] == user


def test_auth_service_refresh_renews_expired_token() -> None:
    secret = __import__("os").environ["JWT_SECRET_KEY"]
    expired = jwt.encode(
        {
            "sub": "alice",
            "exp": datetime.now(timezone.utc) - timedelta(days=1),
        },
        secret,
        algorithm=JWT_ALGORITHM,
    )
    user_row = {
        "access_name": "alice",
        "real_name": "Alice",
        "jarvis_name": "Sir",
        "is_female": 0,
        "admin": 0,
    }
    with patch(
        "jarvis.api.services.auth_service.get_user_by_field",
        return_value=user_row,
    ):
        out = AuthService().refresh(expired)

    assert out.token_type == "bearer"
    assert out.access_token
    claims = jwt.decode(
        out.access_token,
        secret,
        algorithms=[JWT_ALGORITHM],
        options={"verify_exp": False},
    )
    assert claims["sub"] == "alice"
    assert claims["real_name"] == "Alice"


def test_auth_service_refresh_rejects_unknown_user() -> None:
    secret = __import__("os").environ["JWT_SECRET_KEY"]
    token = jwt.encode({"sub": "gone"}, secret, algorithm=JWT_ALGORITHM)
    with patch(
        "jarvis.api.services.auth_service.get_user_by_field",
        return_value=None,
    ):
        with pytest.raises(HTTPException) as exc_info:
            AuthService().refresh(token)
    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid token"


def test_auth_service_refresh_rejects_garbage_token() -> None:
    with pytest.raises(HTTPException) as exc_info:
        AuthService().refresh("not-a-jwt")
    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid token"


def test_chat_service_resolve_thread_id_default():
    user = {"real_name": "Alice", "admin": False}
    tid = ChatService()._resolve_thread_id(None, user, action="read")
    assert tid == "Alice"


def test_chat_service_resolve_model_default_and_unknown() -> None:
    from jarvis.core.config import DEFAULT_MODEL

    svc = ChatService()
    assert svc._resolve_model(None) is DEFAULT_MODEL
    assert svc._resolve_model(DEFAULT_MODEL.name) is DEFAULT_MODEL
    with pytest.raises(HTTPException) as exc_info:
        svc._resolve_model("NOT_A_MODEL")
    assert exc_info.value.status_code == 400


def test_chat_service_get_history_passes_model() -> None:
    user = {"real_name": "Alice", "admin": False}
    with patch(
        "jarvis.api.services.chat_service.get_message_history",
        return_value=[{"role": "user", "content": "hi"}],
    ) as history_fn:
        out = ChatService().get_history(
            None, user, model_name="GPT_4O_MINI"
        )
    from jarvis.core.enums import ModelEnum

    history_fn.assert_called_once_with("Alice", ModelEnum.GPT_4O_MINI)
    assert out["thread_id"] == "Alice"
    assert out["model_name"] == "GPT_4O_MINI"
    assert out["messages"] == [{"role": "user", "content": "hi"}]


def test_chat_service_reset_passes_model() -> None:
    user = {"real_name": "Alice", "admin": False}
    from jarvis.api.schemas.chat import ThreadIdPayload
    from jarvis.core.enums import ModelEnum

    with patch("jarvis.api.services.chat_service.reset_session") as reset_fn:
        out = ChatService().reset_session_for_user(
            ThreadIdPayload(model_name="GPT_4O_MINI"), user
        )
    reset_fn.assert_called_once_with("Alice", ModelEnum.GPT_4O_MINI)
    assert out["model_name"] == "GPT_4O_MINI"


def test_admin_service_instances_exported():
    from jarvis.api.services import (
        admin_service,
        auth_service,
        chat_service,
        transcribe_service,
    )
    from jarvis.api.services.transcribe_service import TranscribeService

    assert isinstance(auth_service, AuthService)
    assert isinstance(chat_service, ChatService)
    assert isinstance(admin_service, AdminService)
    assert isinstance(transcribe_service, TranscribeService)
