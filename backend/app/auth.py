"""HMAC-SHA256 Telegram WebApp initData. Личность только из verified user.id."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass
from typing import Annotated
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException, Request

from bot.config import AppConfig, get_config

log = logging.getLogger(__name__)

INIT_DATA_HEADER = "X-Telegram-Init-Data"


class AuthError(Exception):
    pass


@dataclass(frozen=True)
class VerifiedUser:
    telegram_id: int
    username: str | None
    first_name: str | None
    is_admin: bool


def _data_check_string(fields: dict[str, str]) -> str:
    return "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))


def verify_init_data(
    init_data: str,
    bot_token: str,
    *,
    max_age: int,
    now: int | None = None,
) -> dict:
    if not init_data or not str(init_data).strip():
        raise AuthError("missing")
    try:
        pairs = dict(parse_qsl(init_data, strict_parsing=False, keep_blank_values=True))
    except ValueError as exc:
        raise AuthError("malformed") from exc
    received_hash = pairs.pop("hash", "")
    if not received_hash:
        raise AuthError("malformed")
    secret = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    computed = hmac.new(
        secret, _data_check_string(pairs).encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(computed, received_hash):
        raise AuthError("bad_hash")
    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError as exc:
        raise AuthError("stale") from exc
    stamp = int(now if now is not None else time.time())
    if auth_date <= 0 or stamp - auth_date > int(max_age) or auth_date > stamp + 60:
        raise AuthError("stale")
    raw_user = pairs.get("user") or ""
    try:
        user = json.loads(raw_user)
    except json.JSONDecodeError as exc:
        raise AuthError("malformed") from exc
    if not isinstance(user, dict) or "id" not in user:
        raise AuthError("malformed")
    try:
        telegram_id = int(user["id"])
    except (TypeError, ValueError) as exc:
        raise AuthError("malformed") from exc
    if telegram_id <= 0:
        raise AuthError("malformed")
    return {
        "telegram_id": telegram_id,
        "username": user.get("username"),
        "first_name": user.get("first_name"),
    }


def current_user(
    request: Request,
    config: Annotated[AppConfig, Depends(get_config)],
    x_telegram_init_data: Annotated[str | None, Header()] = None,
) -> VerifiedUser:
    """HMAC до любой БД. Query tg_id / fallback id=1 не читаем. AppConfig не из тела."""
    if "tg_id" in request.query_params:
        log.info("ignored query tg_id")
    cfg = config
    try:
        payload = verify_init_data(
            x_telegram_init_data or "",
            cfg.bot_token,
            max_age=cfg.initdata_max_age,
        )
    except AuthError:
        log.info("initData rejected")
        raise HTTPException(status_code=401, detail="unauthorized") from None
    telegram_id = int(payload["telegram_id"])
    username = payload.get("username")
    first_name = payload.get("first_name")
    return VerifiedUser(
        telegram_id=telegram_id,
        username=str(username) if username else None,
        first_name=str(first_name) if first_name else None,
        is_admin=cfg.is_admin(telegram_id),
    )


def require_admin(user: Annotated[VerifiedUser, Depends(current_user)]) -> VerifiedUser:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    return user
