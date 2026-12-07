from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.awg_issuer import IssuerError, issue_slot, reissue_peer, resend_conf, revoke_user
from app.auth import VerifiedUser, current_user
from bot.config import AppConfig, get_config
from bot.db import (
    denied_cooldown_active,
    ensure_user_from_initdata,
    get_user,
    list_active_peers,
    session_factory,
)
from bot.services.html_safe import format_request_card
from bot.services.notify import send_dm

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["user"])

ALLOWED_DEVICE_STATUSES = frozenset({"approved", "admin"})


@asynccontextmanager
async def db_session() -> AsyncIterator[AsyncSession]:
    factory = session_factory()
    async with factory() as session:
        yield session


def _filename(telegram_id: int, label: str | None) -> str:
    if label and all(ch.isalnum() or ch in "-_." for ch in label):
        return f"{label}.conf"
    return f"awg-{int(telegram_id)}.conf"


def _user_payload(user, verified: VerifiedUser) -> dict:
    return {
        "telegram_id": int(verified.telegram_id),
        "status": user.status,
        "username": user.username,
        "first_name": user.first_name,
        "is_admin": verified.is_admin,
    }


def _http_for_issuer(exc: IssuerError) -> HTTPException:
    if exc.code == "forbidden":
        return HTTPException(status_code=403, detail="forbidden")
    if exc.code == "limit":
        return HTTPException(status_code=409, detail="already has device")
    if exc.code == "no_peer":
        return HTTPException(status_code=404, detail="no device")
    return HTTPException(status_code=503, detail="unavailable")


async def _require_device_status(session: AsyncSession, verified: VerifiedUser) -> None:
    if verified.is_admin:
        return
    user = await get_user(session, verified.telegram_id)
    if user is None or user.status not in ALLOWED_DEVICE_STATUSES:
        raise HTTPException(status_code=403, detail="forbidden")


@router.get("/me")
async def me(
    verified: Annotated[VerifiedUser, Depends(current_user)],
    config: AppConfig = Depends(get_config),
) -> dict:
    async with db_session() as session:
        user, created = await ensure_user_from_initdata(
            session,
            telegram_id=verified.telegram_id,
            username=verified.username,
            first_name=verified.first_name,
            is_admin=verified.is_admin,
        )
        await session.commit()
        cooldown = denied_cooldown_active(user, config.denied_cooldown_hours)
        payload = _user_payload(user, verified)
        payload["denied_cooldown"] = cooldown
    if created:
        card = format_request_card(verified.telegram_id, verified.username, verified.first_name)
        await send_dm(config.bot_token, config.admin_telegram_id, "Новая заявка\n" + card)
    return payload


@router.get("/devices")
async def devices(
    verified: Annotated[VerifiedUser, Depends(current_user)],
) -> dict:
    async with db_session() as session:
        await _require_device_status(session, verified)
        peers = await list_active_peers(session, verified.telegram_id)
        if not peers:
            return {"device": None}
        peer = peers[0]
        return {
            "device": {
                "label": peer.device_label,
                "created_at": peer.created_at.isoformat() if peer.created_at else None,
                "filename": _filename(verified.telegram_id, peer.device_label),
                "has_conf": bool(peer.conf_text),
            }
        }


@router.post("/devices")
async def create_device(
    verified: Annotated[VerifiedUser, Depends(current_user)],
    config: AppConfig = Depends(get_config),
) -> dict:
    async with db_session() as session:
        await _require_device_status(session, verified)
        try:
            conf = await issue_slot(session, config, verified.telegram_id)
            await session.commit()
        except IssuerError as exc:
            await session.rollback()
            log.warning("issue failed telegram_id=%s code=%s", verified.telegram_id, exc.code)
            raise _http_for_issuer(exc) from None
    return {
        "filename": _filename(verified.telegram_id, None),
        "conf": conf,
    }


@router.get("/devices/conf")
async def device_conf(
    verified: Annotated[VerifiedUser, Depends(current_user)],
    config: AppConfig = Depends(get_config),
) -> dict:
    async with db_session() as session:
        await _require_device_status(session, verified)
        try:
            conf = await resend_conf(session, config, verified.telegram_id)
        except IssuerError as exc:
            raise _http_for_issuer(exc) from None
        peers = await list_active_peers(session, verified.telegram_id)
        label = peers[0].device_label if peers else None
    return {"filename": _filename(verified.telegram_id, label), "conf": conf}


@router.post("/devices/reissue")
async def device_reissue(
    verified: Annotated[VerifiedUser, Depends(current_user)],
    config: AppConfig = Depends(get_config),
) -> dict:
    async with db_session() as session:
        await _require_device_status(session, verified)
        try:
            conf = await reissue_peer(session, config, verified.telegram_id)
            await session.commit()
        except IssuerError as exc:
            await session.rollback()
            log.warning("reissue failed telegram_id=%s code=%s", verified.telegram_id, exc.code)
            raise _http_for_issuer(exc) from None
    return {"filename": _filename(verified.telegram_id, None), "conf": conf}


@router.post("/devices/revoke")
async def device_revoke(
    verified: Annotated[VerifiedUser, Depends(current_user)],
    config: AppConfig = Depends(get_config),
) -> dict:
    async with db_session() as session:
        await _require_device_status(session, verified)
        try:
            removed = await revoke_user(session, config, verified.telegram_id)
            await session.commit()
        except IssuerError as exc:
            await session.rollback()
            log.warning("revoke failed telegram_id=%s code=%s", verified.telegram_id, exc.code)
            raise _http_for_issuer(exc) from None
    return {"revoked": int(removed)}
