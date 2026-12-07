"""Пуш в Telegram без ключей в тексте. URL с токеном не логируем."""

from __future__ import annotations

import logging

import httpx

log = logging.getLogger(__name__)


async def send_dm(bot_token: str, chat_id: int, text: str) -> bool:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                url,
                json={"chat_id": int(chat_id), "text": text},
            )
    except httpx.HTTPError:
        log.warning("telegram notify failed chat_id=%s", int(chat_id))
        return False
    if response.status_code >= 400:
        log.warning("telegram notify status=%s chat_id=%s", response.status_code, int(chat_id))
        return False
    return True
