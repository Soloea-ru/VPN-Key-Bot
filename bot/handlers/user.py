from __future__ import annotations

from aiogram import F, Router
from aiogram.types import Message

from bot.config import AppConfig
from bot.keyboards import webapp_keyboard

router = Router(name="user")

HELP_TEXT = (
    "AmneziaWG: один конфиг = одно устройство (один пир).\n"
    "Ключ, QR и файл — только в Mini App. Не копируйте конфиг на другой телефон.\n"
    "Revoke убивает пир на awg0; история Telegram файл не стирает."
)

CHAT_MINT_HINT = (
    "Ключ выдаётся только в Mini App. Откройте пропуск из меню — "
    "чат больше не шлёт .conf, чтобы файл не осел в облаке Telegram."
)


@router.message(
    F.text.in_(
        {
            "Получить ключ",
            "Добавить устройство",
            "Мой конфиг",
            "Мои устройства",
            "Перевыпустить",
        }
    )
)
async def on_chat_key_buttons(message: Message, config: AppConfig) -> None:
    await message.answer(CHAT_MINT_HINT, reply_markup=webapp_keyboard(config.app_url))


@router.message(F.text == "Помощь")
async def on_help(message: Message) -> None:
    await message.answer(HELP_TEXT)
