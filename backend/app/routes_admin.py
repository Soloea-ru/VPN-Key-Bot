from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import VerifiedUser, require_admin
from app.awg_issuer import IssuerError, revoke_user
from bot.config import AppConfig, get_config
from bot.db import (
    get_user_for_update,
    list_pending_users,
    list_traffic_since,
    list_users,
    resolve_access_request,
    session_factory,
    update_status_if,
)
from bot.models import AwgPeer, User
from bot.services.notify import send_dm
from bot.services.traffic import delta_bytes

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin", tags=["admin"])


class TargetBody(BaseModel):
    telegram_id: int = Field(..., gt=0)


@asynccontextmanager
async def db_session() -> AsyncIterator[AsyncSession]:
    factory = session_factory()
    async with factory() as session:
        yield session


def _user_row(user: User) -> dict:
    return {
        "telegram_id": int(user.telegram_id),
        "username": user.username,
        "first_name": user.first_name,
        "status": user.status,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.get("/pending")
async def pending(
    _admin: Annotated[VerifiedUser, Depends(require_admin)],
) -> dict:
    async with db_session() as session:
        users = await list_pending_users(session)
        return {"requests": [_user_row(user) for user in users]}


@router.get("/users")
async def users(
    _admin: Annotated[VerifiedUser, Depends(require_admin)],
) -> dict:
    async with db_session() as session:
        result = await session.execute(select(User.status, func.count()).group_by(User.status))
        counts = {status: int(n) for status, n in result.all()}
        peer_count = await session.execute(
            select(func.count()).select_from(AwgPeer).where(AwgPeer.is_active.is_(True))
        )
        latest = await list_users(session)
        return {
            "counts": {
                name: counts.get(name, 0)
                for name in ("admin", "approved", "pending", "denied", "revoked")
            },
            "active_peers": int(peer_count.scalar_one() or 0),
            "users": [_user_row(user) for user in latest[:50]],
        }


async def _set_status(
    session: AsyncSession,
    *,
    target_id: int,
    expected: str,
    new_status: str,
    decided_by: int,
    revoke: bool,
    config: AppConfig,
) -> None:
    user = await get_user_for_update(session, target_id)
    if user is None or user.status != expected:
        raise HTTPException(status_code=409, detail="already processed")
    if revoke:
        try:
            await revoke_user(session, config, target_id)
        except IssuerError:
            await session.rollback()
            raise HTTPException(status_code=503, detail="unavailable") from None
    rowcount = await update_status_if(
        session, target_id, expected, new_status, decided_by=decided_by
    )
    if rowcount != 1:
        await session.rollback()
        raise HTTPException(status_code=409, detail="already processed")
    await resolve_access_request(session, target_id, new_status)
    await session.commit()


@router.post("/approve")
async def approve(
    body: TargetBody,
    admin: Annotated[VerifiedUser, Depends(require_admin)],
    config: AppConfig = Depends(get_config),
) -> dict:
    async with db_session() as session:
        await _set_status(
            session,
            target_id=int(body.telegram_id),
            expected="pending",
            new_status="approved",
            decided_by=admin.telegram_id,
            revoke=False,
            config=config,
        )
    await send_dm(
        config.bot_token,
        int(body.telegram_id),
        "Доступ выдан. Откройте приложение.",
    )
    return {"status": "approved", "telegram_id": int(body.telegram_id)}


@router.post("/deny")
async def deny(
    body: TargetBody,
    admin: Annotated[VerifiedUser, Depends(require_admin)],
    config: AppConfig = Depends(get_config),
) -> dict:
    async with db_session() as session:
        await _set_status(
            session,
            target_id=int(body.telegram_id),
            expected="pending",
            new_status="denied",
            decided_by=admin.telegram_id,
            revoke=False,
            config=config,
        )
    await send_dm(config.bot_token, int(body.telegram_id), "Доступ отклонён.")
    return {"status": "denied", "telegram_id": int(body.telegram_id)}


@router.post("/revoke")
async def revoke(
    body: TargetBody,
    admin: Annotated[VerifiedUser, Depends(require_admin)],
    config: AppConfig = Depends(get_config),
) -> dict:
    async with db_session() as session:
        await _set_status(
            session,
            target_id=int(body.telegram_id),
            expected="approved",
            new_status="revoked",
            decided_by=admin.telegram_id,
            revoke=True,
            config=config,
        )
    await send_dm(config.bot_token, int(body.telegram_id), "Доступ отозван.")
    return {"status": "revoked", "telegram_id": int(body.telegram_id)}


@router.get("/traffic")
async def traffic(
    _admin: Annotated[VerifiedUser, Depends(require_admin)],
) -> dict:
    since = datetime.utcnow() - timedelta(hours=24)
    async with db_session() as session:
        samples = await list_traffic_since(session, since)

    by_key: dict[str, list] = defaultdict(list)
    for sample in samples:
        key = sample.peer_public_key or f"id:{sample.id}"
        by_key[key].append(sample)

    totals_rx = 0
    totals_tx = 0
    series_bucket: dict[str, dict[str, int]] = defaultdict(lambda: {"rx": 0, "tx": 0})
    users_out: dict[int, dict] = {}
    operator_out: list[dict] = []

    for pub, rows in by_key.items():
        prev_rx: int | None = None
        prev_tx: int | None = None
        user_rx = 0
        user_tx = 0
        telegram_id = None
        for sample in rows:
            d_rx = delta_bytes(prev_rx, int(sample.rx_bytes))
            d_tx = delta_bytes(prev_tx, int(sample.tx_bytes))
            prev_rx = int(sample.rx_bytes)
            prev_tx = int(sample.tx_bytes)
            user_rx += d_rx
            user_tx += d_tx
            hour = sample.ts.replace(minute=0, second=0, microsecond=0).isoformat()
            series_bucket[hour]["rx"] += d_rx
            series_bucket[hour]["tx"] += d_tx
            if sample.telegram_id is not None:
                telegram_id = int(sample.telegram_id)
        totals_rx += user_rx
        totals_tx += user_tx
        if telegram_id is not None:
            slot = users_out.setdefault(
                telegram_id, {"telegram_id": telegram_id, "rx_delta": 0, "tx_delta": 0}
            )
            slot["rx_delta"] += user_rx
            slot["tx_delta"] += user_tx
        else:
            operator_out.append(
                {
                    "label": "operator",
                    "public_key_suffix": pub[-8:] if len(pub) >= 8 else pub,
                    "rx_delta": user_rx,
                    "tx_delta": user_tx,
                }
            )

    series = [
        {"ts": ts, "rx_delta": values["rx"], "tx_delta": values["tx"]}
        for ts, values in sorted(series_bucket.items())
    ]
    return {
        "window_hours": 24,
        "totals": {"rx_delta": totals_rx, "tx_delta": totals_tx},
        "series": series,
        "users": sorted(users_out.values(), key=lambda row: row["telegram_id"]),
        "operator": operator_out,
    }
