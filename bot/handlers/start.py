from __future__ import annotations

import logging

from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from bot.config import AppConfig
from bot.db import (
    denied_cooldown_active,
    get_user,
    insert_pending,
    session_factory,
    upsert_admin,
)
from bot.keyboards import webapp_keyboard
from bot.services.html_safe import format_request_card
from bot.services.rate_limit import RateLimiter

log = logging.getLogger(__name__)
router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(message: Message, config: AppConfig, limiter: RateLimiter) -> None:
    if message.from_user is None or message.chat.type != "private":
        return
    telegram_id = int(message.from_user.id)
    username = message.from_user.username
    first_name = message.from_user.first_name

    if config.is_admin(telegram_id):
        factory = session_factory()
        async with factory() as session:
            await upsert_admin(session, telegram_id, username, first_name)
            await session.commit()
        await message.answer(
            "Вы админ. Откройте Mini App из меню. Id берётся из .env, не из этого сообщения.",
            reply_markup=webapp_keyboard(config.app_url),
        )
        return

    factory = session_factory()
    async with factory() as session:
        user = await get_user(session, telegram_id)
        if user is None:
            if not limiter.allow_new_request():
                log.info("new request dropped telegram_id=%s", telegram_id)
                dropped = limiter.take_digest()
                if dropped:
                    await limiter.admin_queue.put(
                        (
                            config.admin_telegram_id,
                            f"+{dropped} заявок отброшено, откройте /pending",
                            None,
                        )
                    )
                return
            await insert_pending(session, telegram_id, username, first_name)
            await session.commit()
            await message.answer(
                "Заявка отправлена админу. Доступ ещё не выдан. Статус — в Mini App.",
                reply_markup=webapp_keyboard(config.app_url),
            )
            card = format_request_card(telegram_id, username, first_name)
            await limiter.admin_queue.put((config.admin_telegram_id, card, telegram_id))
            return

        if user.status == "pending":
            await message.answer(
                "Доступ ещё не выдан. Статус — в Mini App.",
                reply_markup=webapp_keyboard(config.app_url),
            )
            return
        if user.status == "approved":
            await message.answer(
                "Доступ уже есть. Откройте Mini App — там QR и файл .conf.",
                reply_markup=webapp_keyboard(config.app_url),
            )
            return
        if user.status == "denied":
            if denied_cooldown_active(user, limiter.denied_cooldown_hours):
                await message.answer(
                    "Доступ отклонён. Попробуйте позже.",
                    reply_markup=webapp_keyboard(config.app_url),
                )
                return
            user.status = "pending"
            user.decided_at = None
            await session.commit()
            await message.answer(
                "Заявка отправлена админу. Статус — в Mini App.",
                reply_markup=webapp_keyboard(config.app_url),
            )
            card = format_request_card(telegram_id, username, first_name)
            await limiter.admin_queue.put((config.admin_telegram_id, card, telegram_id))
            return
        if user.status == "revoked":
            await message.answer(
                "Доступ отозван.",
                reply_markup=webapp_keyboard(config.app_url),
            )
            return
