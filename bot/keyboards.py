from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    WebAppInfo,
)


def webapp_keyboard(app_url: str) -> ReplyKeyboardMarkup | None:
    url = (app_url or "").strip()
    if not url:
        return None
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Открыть пропуск", web_app=WebAppInfo(url=url))]],
        resize_keyboard=True,
    )


def user_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Получить ключ"), KeyboardButton(text="Мой конфиг")],
            [KeyboardButton(text="Мои устройства"), KeyboardButton(text="Помощь")],
        ],
        resize_keyboard=True,
    )


def admin_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Получить ключ"), KeyboardButton(text="Мой конфиг")],
            [KeyboardButton(text="/pending"), KeyboardButton(text="/users")],
        ],
        resize_keyboard=True,
    )


def request_keyboard(telegram_id: int) -> InlineKeyboardMarkup:
    tid = int(telegram_id)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Одобрить", callback_data=f"approve:{tid}"),
                InlineKeyboardButton(text="Отклонить", callback_data=f"deny:{tid}"),
            ]
        ]
    )


def remove_reply() -> ReplyKeyboardRemove:
    return ReplyKeyboardRemove()
