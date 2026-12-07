from __future__ import annotations

import logging

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from sqlalchemy import func, select

from bot.config import AppConfig
from bot.db import (
    get_user_for_update,
    list_pending_users,
    open_access_request,
    resolve_access_request,
    save_admin_message_id,
    session_factory,
    update_status_if,
)
from bot.keyboards import remove_reply, request_keyboard, webapp_keyboard
from bot.models import User
from bot.services.awg_cli import AwgError
from bot.services.callbacks import parse_admin_callback
from bot.services.html_safe import format_request_card
from bot.services.issuer import IssuerError, revoke_user, server_status

log = logging.getLogger(__name__)
router = Router(name="admin")

EXPECTED_STATUS = {
    "approve": "pending",
    "deny": "pending",
    "revoke": "approved",
}
NEW_STATUS = {
    "approve": "approved",
    "deny": "denied",
    "revoke": "revoked",
}


def _is_admin(user_id: int | None, config: AppConfig) -> bool:
    return user_id is not None and config.is_admin(int(user_id))


async def _strip_keyboard(callback: CallbackQuery) -> None:
    if callback.message is None:
        return
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        log.info("could not strip inline keyboard")


@router.callback_query()
async def on_admin_callback(callback: CallbackQuery, config: AppConfig) -> None:
    if callback.from_user is None or not config.is_admin(int(callback.from_user.id)):
        await callback.answer("нет прав", cache_time=config.callback_cache_time)
        return
    parsed = parse_admin_callback(callback.data)
    if parsed is None:
        await callback.answer("некорректные данные", cache_time=config.callback_cache_time)
        return
    action, target_id = parsed
    expected = EXPECTED_STATUS[action]
    new_status = NEW_STATUS[action]
    factory = session_factory()
    async with factory() as session:
        user = await get_user_for_update(session, target_id)
        if user is None or user.status != expected:
            await session.rollback()
            await _strip_keyboard(callback)
            await callback.answer("уже обработано", cache_time=config.callback_cache_time)
            return
        if action == "revoke":
            try:
                await revoke_user(session, config, target_id)
            except IssuerError:
                await session.rollback()
                await callback.answer("awg не снят, статус не меняли", show_alert=True)
                return
        rowcount = await update_status_if(
            session,
            target_id,
            expected,
            new_status,
            decided_by=int(callback.from_user.id),
        )
        if rowcount != 1:
            await session.rollback()
            await _strip_keyboard(callback)
            await callback.answer("уже обработано", cache_time=config.callback_cache_time)
            return
        request = await resolve_access_request(session, target_id, new_status)
        if callback.message is not None and request is not None:
            await save_admin_message_id(session, request.id, callback.message.message_id)
        await session.commit()

    await _strip_keyboard(callback)
    bot = callback.bot
    if action == "approve":
        await bot.send_message(
            target_id,
            "Доступ выдан. Откройте приложение.",
            reply_markup=webapp_keyboard(config.app_url),
        )
    elif action in {"deny", "revoke"}:
        notice = "Доступ отклонён." if action == "deny" else "Доступ отозван."
        try:
            await bot.send_message(target_id, notice, reply_markup=remove_reply())
        except Exception:
            log.info("could not notify user telegram_id=%s", target_id)
    await callback.answer("готово", cache_time=config.callback_cache_time)


@router.message(Command("pending"))
async def cmd_pending(message: Message, config: AppConfig) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return
    factory = session_factory()
    async with factory() as session:
        pending = await list_pending_users(session)
        if not pending:
            await message.answer("Нет заявок.")
            return
        for user in pending:
            open_req = await open_access_request(session, user.telegram_id)
            if open_req is not None and open_req.admin_message_id:
                try:
                    await message.bot.edit_message_reply_markup(
                        chat_id=config.admin_telegram_id,
                        message_id=int(open_req.admin_message_id),
                        reply_markup=None,
                    )
                except Exception:
                    log.info("old pending keyboard already gone id=%s", user.telegram_id)
            card = format_request_card(user.telegram_id, user.username, user.first_name)
            sent = await message.answer(card, reply_markup=request_keyboard(user.telegram_id))
            if open_req is not None:
                await save_admin_message_id(session, open_req.id, sent.message_id)
        await session.commit()


@router.message(Command("users"))
async def cmd_users(message: Message, config: AppConfig) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return
    factory = session_factory()
    async with factory() as session:
        result = await session.execute(select(User.status, func.count()).group_by(User.status))
        counts = {status: n for status, n in result.all()}
    lines = [
        f"{name}: {counts.get(name, 0)}"
        for name in ("approved", "pending", "denied", "revoked", "admin")
    ]
    await message.answer("\n".join(lines))


@router.message(Command("revoke"))
async def cmd_revoke(message: Message, config: AppConfig) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return
    parts = (message.text or "").split()
    if len(parts) != 2:
        await message.answer("Использование: /revoke <telegram_id>")
        return
    try:
        target_id = int(parts[1])
    except ValueError:
        await message.answer("Только числовой telegram_id, не @username.")
        return
    factory = session_factory()
    async with factory() as session:
        try:
            await revoke_user(session, config, target_id)
        except IssuerError:
            await session.rollback()
            await message.answer("awg не снят, статус не меняли.")
            return
        rowcount = await update_status_if(
            session, target_id, "approved", "revoked", decided_by=int(message.from_user.id)
        )
        if rowcount != 1:
            await session.rollback()
            await message.answer("Пользователь не в статусе approved.")
            return
        await session.commit()
    try:
        await message.bot.send_message(target_id, "Доступ отозван.", reply_markup=remove_reply())
    except Exception:
        pass
    await message.answer(f"Отозван {target_id}.")


@router.message(Command("issue"))
async def cmd_issue(message: Message, config: AppConfig) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return
    await message.answer(
        "Выпуск ключа только в Mini App после HMAC. "
        "Документ в чат не отправляем: файл остаётся в облаке Telegram."
    )


@router.message(Command("admin"))
async def cmd_admin(message: Message, config: AppConfig) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return
    try:
        text = server_status(config)
    except AwgError:
        text = "интерфейс: недоступен"
    await message.answer(text)


@router.message(Command("dashboard"))
async def cmd_dashboard(message: Message, config: AppConfig) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return
    await message.answer(
        "Дашборд «Использование» — экран Mini App админа. Порт 8000 на WAN не публикуется."
    )
