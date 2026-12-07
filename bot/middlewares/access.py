from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.enums import ChatType
from aiogram.types import TelegramObject, Update

from bot.config import AppConfig
from bot.db import get_user, session_factory


@dataclass(frozen=True)
class AccessDecision:
    allow: bool
    notice: str | None = None


def is_start_command(text: str | None) -> bool:
    if not text:
        return False
    command = text.split()[0].split("@", 1)[0]
    return command == "/start"


def decide_access(
    *,
    admin_id: int,
    user_id: int | None,
    chat_type: str | None,
    is_start: bool,
    status: str | None,
) -> AccessDecision:
    if chat_type and chat_type != ChatType.PRIVATE and chat_type != "private":
        return AccessDecision(False, None)
    if user_id is None:
        return AccessDecision(False, None)
    if is_start:
        return AccessDecision(True)
    if int(user_id) == int(admin_id):
        return AccessDecision(True)
    if status in {"approved", "admin"}:
        return AccessDecision(True)
    if status == "pending":
        return AccessDecision(False, "Доступ ещё не выдан. Админ получит заявку.")
    if status == "denied":
        return AccessDecision(False, "Доступ отклонён.")
    if status == "revoked":
        return AccessDecision(False, "Доступ отозван.")
    return AccessDecision(False, "Нажмите /start, чтобы отправить заявку.")


class AccessMiddleware(BaseMiddleware):
    def __init__(self, config: AppConfig) -> None:
        self.config = config

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        update = event if isinstance(event, Update) else data.get("event_update")
        message = getattr(update, "message", None) or getattr(update, "edited_message", None)
        callback = getattr(update, "callback_query", None)

        chat = None
        user = None
        is_start = False
        if message is not None:
            chat = message.chat
            user = message.from_user
            is_start = is_start_command(message.text)
        elif callback is not None:
            user = callback.from_user
            chat = callback.message.chat if callback.message else None

        chat_type = chat.type if chat is not None else None
        user_id = user.id if user is not None else None
        status = None
        if user_id is not None and not is_start and user_id != self.config.admin_telegram_id:
            factory = session_factory()
            async with factory() as session:
                row = await get_user(session, user_id)
                status = row.status if row else None

        decision = decide_access(
            admin_id=self.config.admin_telegram_id,
            user_id=user_id,
            chat_type=chat_type,
            is_start=is_start,
            status=status,
        )
        if not decision.allow:
            if decision.notice:
                bot = data.get("bot")
                if callback is not None:
                    await callback.answer("нет доступа", show_alert=False)
                elif message is not None and bot is not None:
                    await message.answer(decision.notice)
            return None
        return await handler(event, data)
