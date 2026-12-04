"""Jarvis conversation routes and cached session management."""

from typing import Any

from fastapi import APIRouter, Body, Depends, File, Request, UploadFile
from fastapi.responses import JSONResponse

from jarvis.api.dependencies import verify_jwt_token
from jarvis.api.schemas.chat import AskInput, ThreadIdPayload
from jarvis.api.schemas.transcribe import TranscribeResponse
from jarvis.api.services.chat_service import chat_service
from jarvis.api.services.transcribe_service import transcribe_service

router = APIRouter(tags=["chat"])


@router.post("/ask")
async def ask_json(
    input_data: AskInput,
    request: Request,
    user: dict[str, Any] = Depends(verify_jwt_token),
) -> dict[str, list[str]]:
    """
    Send a message to Jarvis and return the reply.

    Args:
        input_data: Message, model, and optional thread_id.
        request: Incoming request, used to build stored-image URLs.
        user: JWT payload (dependency).

    Returns:
        Dict with key ``response`` (list of strings).
    """
    return await chat_service.ask(
        input_data, user, origin=str(request.base_url)
    )


@router.post("/transcribe", response_model=TranscribeResponse)
async def transcribe_audio(
    file: UploadFile = File(..., description="Audio file (wav, mp3, m4a, …)."),
    user: dict[str, Any] = Depends(verify_jwt_token),
) -> dict[str, str]:
    """
    Transcribe short audio with Whisper for mobile mic and attachments.

    Same JWT as ``/ask``. Audio is not stored after the request. Mic → prompt
    and attach-audio → context both use this endpoint; the client decides how
    to apply ``text``.

    Args:
        file: Multipart form field ``file``.
        user: JWT payload (dependency).

    Returns:
        Dict ``{text}`` with the transcription.
    """
    _ = user
    return await transcribe_service.transcribe_upload(file)


@router.post("/reset-session")
async def reset_session_individual(
    payload: ThreadIdPayload | None = Body(default=None),
    user: dict = Depends(verify_jwt_token),
) -> dict:
    """
    Reset session memory for the user (or another thread if admin).

    Args:
        payload: Optional thread_id.
        user: JWT payload.

    Returns:
        Dict ``{status, message}``.

    Raises:
        HTTPException: 403 if a non-admin tries to reset another thread.
    """
    return chat_service.reset_session_for_user(payload, user)


@router.get("/individual-cache-status")
async def individual_cache_status(
    user: dict = Depends(verify_jwt_token),
    model_name: str | None = None,
) -> JSONResponse:
    """
    Report whether a cached session exists for the JWT real_name and model.

    Args:
        user: JWT payload.
        model_name: ModelEnum member; defaults to configured default.

    Returns:
        JSON ``{exists: bool, model_name: str}``.
    """
    return JSONResponse(
        content=chat_service.individual_cache_status(
            user["real_name"], model_name=model_name
        )
    )


@router.get("/message-history")
async def message_history(
    request: Request,
    thread_id: str | None = None,
    model_name: str | None = None,
    user: dict = Depends(verify_jwt_token),
) -> dict:
    """
    Parsed message history for a thread and model checkpoint.

    Args:
        request: Incoming request, used to build stored-image URLs.
        thread_id: Thread to query; defaults to JWT real_name.
        model_name: ModelEnum member whose checkpoint to read.
        user: JWT payload.

    Returns:
        Dict ``{thread_id, model_name, messages}``.

    Raises:
        HTTPException: 403 if a non-admin queries another thread.
    """
    return chat_service.get_history(
        thread_id,
        user,
        origin=str(request.base_url),
        model_name=model_name,
    )
