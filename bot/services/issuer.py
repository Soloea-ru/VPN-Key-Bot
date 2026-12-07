from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import AppConfig
from bot.db import active_client_ips, active_peer_count, list_active_peers
from bot.models import AwgPeer, User
from bot.services import awg_cli
from bot.services.conf import render_client_conf
from bot.services.ip_alloc import next_free_ip, parse_live_ips

log = logging.getLogger(__name__)

ISSUE_LOCK = asyncio.Lock()
ALLOWED_ISSUE_STATUSES = frozenset({"approved", "admin"})


class IssuerError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


async def _user_for_update(session: AsyncSession, telegram_id: int) -> User | None:
    result = await session.execute(
        select(User).where(User.telegram_id == int(telegram_id)).with_for_update()
    )
    return result.scalar_one_or_none()


def _status_allows_issue(user: User | None, config: AppConfig, telegram_id: int) -> bool:
    if config.is_admin(telegram_id):
        return True
    return bool(user and user.status in ALLOWED_ISSUE_STATUSES)


async def issue_slot(
    session: AsyncSession,
    config: AppConfig,
    telegram_id: int,
    *,
    device_label: str | None = None,
) -> str:
    """Единственный путь, который возвращает conf. Resend и /issue зовут это."""
    telegram_id = int(telegram_id)
    async with ISSUE_LOCK:
        user = await _user_for_update(session, telegram_id)
        if not _status_allows_issue(user, config, telegram_id):
            raise IssuerError("forbidden", "not approved")
        if await active_peer_count(session, telegram_id) >= config.awg_max_devices:
            raise IssuerError("limit", "device limit")

        old_umask = os.umask(0o077)
        try:
            private_key = awg_cli.genkey(config)
            public_key = awg_cli.pubkey_from_private(config, private_key)
            psk = awg_cli.genpsk(config)
        finally:
            os.umask(old_umask)

        live_ips = parse_live_ips(awg_cli.show_iface(config))
        db_ips = await active_client_ips(session)
        reserved = live_ips | db_ips | {
            config.awg_server_address,
            "10.9.9.1",
            "10.9.9.2",
            "10.9.9.3",
            "10.9.9.4",
            "10.9.9.5",
            "10.9.9.6",
        }
        ip = next_free_ip(reserved)
        if ip is None:
            raise IssuerError("pool_exhausted", "no free ip")

        try:
            awg_cli.add_peer(config, public_key, ip, psk)
            awg_cli.save_iface(config)
        except awg_cli.AwgError as exc:
            raise IssuerError("awg_failed", "awg set failed") from exc

        conf = render_client_conf(
            config=config,
            private_key=private_key,
            address=ip,
            psk=psk,
        )
        used_slots = {p.slot for p in await list_active_peers(session, telegram_id)}
        slot = next(
            (s for s in range(1, config.awg_max_devices + 1) if s not in used_slots),
            None,
        )
        if slot is None:
            raise IssuerError("limit", "device limit")
        peer = AwgPeer(
            telegram_id=telegram_id,
            slot=slot,
            device_label=device_label,
            client_public_key=public_key,
            client_private_key=private_key,
            preshared_key=psk,
            client_ip=ip,
            conf_text=conf,
            is_active=True,
        )
        session.add(peer)
        await session.flush()
        log.info("issued peer telegram_id=%s ip=%s pubkey=%s", telegram_id, ip, public_key)
        return conf


async def resend_conf(
    session: AsyncSession,
    config: AppConfig,
    telegram_id: int,
    slot: int | None = None,
) -> str:
    telegram_id = int(telegram_id)
    async with ISSUE_LOCK:
        user = await _user_for_update(session, telegram_id)
        if not _status_allows_issue(user, config, telegram_id):
            raise IssuerError("forbidden", "not approved")
        peers = await list_active_peers(session, telegram_id)
        if not peers:
            raise IssuerError("no_peer", "no active peer")
        peer = peers[0] if slot is None else next((p for p in peers if p.slot == slot), None)
        if peer is None or not peer.is_active:
            raise IssuerError("no_peer", "no active peer")
        return peer.conf_text


async def revoke_user(
    session: AsyncSession,
    config: AppConfig,
    telegram_id: int,
) -> int:
    """Сначала awg, потом БД. При ошибке awg IP не освобождаем и не врём про успех."""
    telegram_id = int(telegram_id)
    async with ISSUE_LOCK:
        peers = await list_active_peers(session, telegram_id)
        removed = 0
        for peer in peers:
            try:
                awg_cli.remove_peer(config, peer.client_public_key)
            except awg_cli.AwgError as exc:
                raise IssuerError("awg_failed", "awg remove failed") from exc
            peer.is_active = False
            peer.conf_text = ""
            peer.client_private_key = ""
            peer.preshared_key = ""
            peer.revoked_at = datetime.utcnow()
            removed += 1
        try:
            awg_cli.save_iface(config)
        except awg_cli.AwgError as exc:
            raise IssuerError("awg_failed", "awg save failed") from exc
        log.info("revoked peers telegram_id=%s count=%s", telegram_id, removed)
        return removed


def server_status(config: AppConfig) -> str:
    from bot.services.status_summary import summarize_awg_show

    raw = awg_cli.show_iface(config)
    return summarize_awg_show(raw)
