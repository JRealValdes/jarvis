"""Chat, session, and history use cases."""

from fastapi import HTTPException

from jarvis.agents.session import (
    ask_jarvis,
    check_individual_session_cache_exists,
    get_message_history,
    reset_session,
)
from jarvis.api.errors import ForbiddenError
from jarvis.api.schemas.chat import AskInput, ThreadIdPayload
from jarvis.core.config import DEFAULT_MODEL
from jarvis.core.enums import ModelEnum
from jarvis.domain.tasks.thread_ids import (
    is_task_chat_thread,
    is_task_run_thread,
    parse_task_id_from_thread,
)
from jarvis.infrastructure.images import ImageAttachmentError, VisionNotSupportedError
from jarvis.infrastructure.images.store import absolutize_stored_image_urls
from jarvis.infrastructure.persistence.tasks.repository import get_task_for_owner


class ChatService:
    """Orchestrates Jarvis conversations via the API."""

    def _resolve_model(self, model_name: str | None) -> ModelEnum:
        """
        Map a ``model_name`` string to ``ModelEnum``.

        Args:
            model_name: Enum member name, or None for the configured default.

        Returns:
            Resolved model.

        Raises:
            HTTPException: 400 when the name is not a known ``ModelEnum`` member.
        """
        name = (model_name or DEFAULT_MODEL.name).strip() or DEFAULT_MODEL.name
        try:
            return ModelEnum[name]
        except KeyError as exc:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown model_name: {name}",
            ) from exc

    async def ask(self, input_data: AskInput, user: dict, *, origin: str = "") -> dict:
        """
        Send a message to Jarvis on the API event loop.

        Args:
            input_data: Message, optional images, model, and optional thread_id.
            user: Decoded JWT claims.
            origin: Scheme, host, and port the client used for this request.

        Returns:
            Dict ``{response: list[str]}``. Stored image paths use ``origin``.

        Raises:
            HTTPException: 400 when the turn is empty or an image is rejected.
            ForbiddenError: If the user cannot access the requested thread.
        """
        message = input_data.message or ""
        if not message.strip() and not input_data.images:
            raise HTTPException(status_code=400, detail="Message cannot be empty.")
        model_enum = self._resolve_model(input_data.model_name)
        thread_id = self._resolve_thread_id(
            input_data.thread_id, user, action="ask"
        )
        images = [item.model_dump() for item in input_data.images]
        try:
            answer = await ask_jarvis(
                message,
                model_enum,
                thread_id,
                user_info=user,
                images=images or None,
            )
        except (ImageAttachmentError, VisionNotSupportedError) as exc:
            raise HTTPException(status_code=400, detail=exc.message) from exc
        return {
            "response": [
                absolutize_stored_image_urls(item, origin)
                if isinstance(item, str)
                else item
                for item in answer
            ]
        }

    def reset_session_for_user(
        self, payload: ThreadIdPayload | None, user: dict
    ) -> dict:
        """
        Reset session cache for the given thread or the current user.

        Args:
            payload: Optional thread_id and model_name.
            user: Decoded JWT claims.

        Returns:
            Dict ``{status, message, model_name}``.

        Raises:
            ForbiddenError: If a non-admin resets another thread.
            HTTPException: 400 on unknown model_name.
        """
        thread_id = payload.thread_id if payload else None
        model_name = payload.model_name if payload else None
        thread_id = self._resolve_thread_id(thread_id, user, action="reset")
        model = self._resolve_model(model_name)
        reset_session(thread_id, model)
        return {
            "status": "ok",
            "message": "Memory reset",
            "model_name": model.name,
        }

    def individual_cache_status(
        self, real_name: str, *, model_name: str | None = None
    ) -> dict[str, object]:
        """
        Report whether a session is cached for a real_name and model.

        Args:
            real_name: User identifier.
            model_name: ModelEnum member name; defaults to configured default.

        Returns:
            Dict ``{exists: bool, model_name: str}``.

        Raises:
            HTTPException: 400 on unknown model_name.
        """
        model = self._resolve_model(model_name)
        return {
            "exists": check_individual_session_cache_exists(real_name, model),
            "model_name": model.name,
        }

    def get_history(
        self,
        thread_id: str | None,
        user: dict,
        *,
        origin: str = "",
        model_name: str | None = None,
    ) -> dict:
        """
        Return parsed message history for a thread and model checkpoint.

        Args:
            thread_id: Explicit thread or None to use JWT real_name.
            user: Decoded JWT claims.
            origin: Scheme, host, and port the client used for this request.
            model_name: ModelEnum member whose checkpoint to read.

        Returns:
            Dict ``{thread_id, model_name, messages}``. Stored image paths use
            ``origin``.

        Raises:
            ForbiddenError: If a non-admin queries another thread.
            HTTPException: 400 on unknown model_name.
        """
        thread_id = self._resolve_thread_id(thread_id, user, action="read")
        model = self._resolve_model(model_name)
        history = get_message_history(thread_id, model)
        messages = []
        for item in history:
            if isinstance(item, dict) and isinstance(item.get("content"), str):
                copied = dict(item)
                copied["content"] = absolutize_stored_image_urls(
                    item["content"], origin
                )
                messages.append(copied)
            else:
                messages.append(item)
        return {
            "thread_id": thread_id,
            "model_name": model.name,
            "messages": messages,
        }

    def _owns_task_thread(self, thread_id: str, user: dict) -> bool:
        """
        Return True when ``thread_id`` is a task chat owned by ``user``.

        Scratch ``task-run:`` threads are never client-accessible.

        Args:
            thread_id: Candidate thread.
            user: Decoded JWT claims.

        Returns:
            True when the user may access this task chat thread.
        """
        if is_task_run_thread(thread_id):
            return False
        if not is_task_chat_thread(thread_id):
            return False
        task_id = parse_task_id_from_thread(thread_id)
        if not task_id:
            return False
        return get_task_for_owner(task_id, user["real_name"]) is not None

    def _resolve_thread_id(
        self, thread_id: str | None, user: dict, *, action: str
    ) -> str:
        """
        Resolve thread_id and enforce ownership for foreign threads.

        Owners may use their main chat (``real_name``) and their periodic
        task chat threads (``task:{id}``). Admins may access any thread.
        Clients cannot reset task chats (schedule lifecycle owns resets).

        Args:
            thread_id: Requested thread or None.
            user: Decoded JWT claims.
            action: ``ask``, ``reset``, or ``read`` (affects error copy / rules).

        Returns:
            Effective thread_id.

        Raises:
            ForbiddenError: If the user cannot access the thread.
        """
        if not thread_id:
            return user["real_name"]
        if thread_id == user["real_name"]:
            return thread_id
        if user.get("admin", False):
            return thread_id
        if self._owns_task_thread(thread_id, user):
            if action == "reset":
                raise ForbiddenError(
                    "Task conversations reset on the next scheduled run; "
                    "manual reset is not allowed."
                )
            return thread_id
        if action == "reset":
            detail = "You do not have permission to reset other users' memory."
        elif action == "ask":
            detail = "You do not have permission to use this conversation thread."
        else:
            detail = "You do not have permission to view other users' history."
        raise ForbiddenError(detail)


chat_service = ChatService()
