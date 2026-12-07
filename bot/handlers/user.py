from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.types import BufferedInputFile, Message

from bot.config import AppConfig
from bot.db import session_factory
from bot.services.issuer import IssuerError, issue_slot, reissue_peer, resend_conf
from bot.services.rate_limit import RateLimiter

log = logging.getLogger(__name__)
router = Router(name="user")

HELP_TEXT = (
    "AmneziaWG: один конфиг = одно устройство (один пир).\n"
    "Не копируйте файл на другой телефон. Потерян телефон — перевыпустите ключ.\n"
    "Revoke убивает пир на awg0; история Telegram файл не стирает."
)


async def _deliver_conf(message: Message, conf: str) -> None:
    telegram_id = int(message.from_user.id)
    warning = (
        "Один конфиг = одно устройство. Не пересылайте файл: "
        "пересылка даёт доступ к VPN."
    )
    await message.answer(warning)
    document = BufferedInputFile(
        conf.encode("utf-8"), filename=f"awg-{telegram_id}.conf"
    )
    await message.answer_document(document, caption=warning)


@router.message(F.text.in_({"Получить ключ", "Добавить устройство"}))
async def on_get_key(message: Message, config: AppConfig, limiter: RateLimiter) -> None:
    if message.from_user is None:
        return
    telegram_id = int(message.from_user.id)
    factory = session_factory()
    async with factory() as session:
        try:
            conf = await issue_slot(session, config, telegram_id)
            await session.commit()
        except IssuerError as exc:
            await session.rollback()
            if exc.code == "limit":
                await message.answer(
                    "Уже есть ключ на одно устройство. Перевыпустите или отзовите текущий."
                )
                return
            if exc.code == "forbidden":
                await message.answer("Нет доступа.")
                return
            if exc.code == "pool_exhausted":
                await message.answer("Свободных адресов нет. Админ получит сигнал.")
            else:
                await message.answer("Не удалось выпустить ключ.")
            log.warning("issue failed telegram_id=%s code=%s", telegram_id, exc.code)
            if limiter.allow_issuer_alert():
                await limiter.admin_queue.put(
                    (config.admin_telegram_id, f"issuer error code={exc.code}", None)
                )
            return
    await _deliver_conf(message, conf)


@router.message(F.text.in_({"Мой конфиг", "Мои устройства"}))
async def on_resend(message: Message, config: AppConfig, limiter: RateLimiter) -> None:
    if message.from_user is None:
        return
    telegram_id = int(message.from_user.id)
    factory = session_factory()
    async with factory() as session:
        try:
            conf = await resend_conf(session, config, telegram_id)
        except IssuerError as exc:
            if exc.code == "forbidden":
                await message.answer("Нет доступа.")
                return
            if exc.code == "no_peer":
                await message.answer("Нет активного ключа. Нажмите «Получить ключ».")
                return
            log.warning("resend failed telegram_id=%s code=%s", telegram_id, exc.code)
            if limiter.allow_issuer_alert():
                await limiter.admin_queue.put(
                    (config.admin_telegram_id, f"issuer error code={exc.code}", None)
                )
            await message.answer("Не удалось отправить конфиг.")
            return
    await _deliver_conf(message, conf)


@router.message(F.text == "Перевыпустить")
async def on_reissue(message: Message, config: AppConfig, limiter: RateLimiter) -> None:
    if message.from_user is None:
        return
    telegram_id = int(message.from_user.id)
    if not limiter.allow_reissue(telegram_id):
        await message.answer("Слишком часто. Подождите и повторите.")
        return
    factory = session_factory()
    async with factory() as session:
        try:
            conf = await reissue_peer(session, config, telegram_id)
            await session.commit()
        except IssuerError as exc:
            await session.rollback()
            if exc.code == "forbidden":
                await message.answer("Нет доступа.")
                return
            log.warning("reissue failed telegram_id=%s code=%s", telegram_id, exc.code)
            if limiter.allow_issuer_alert():
                await limiter.admin_queue.put(
                    (config.admin_telegram_id, f"issuer error code={exc.code}", None)
                )
            await message.answer("Не удалось перевыпустить ключ.")
            return
    await _deliver_conf(message, conf)


@router.message(F.text == "Помощь")
async def on_help(message: Message) -> None:
    await message.answer(HELP_TEXT)
