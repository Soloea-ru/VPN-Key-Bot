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
from bot.services.obfuscation import extra_interface_lines, parse_server_public_key

log = logging.getLogger(__name__)

ISSUE_LOCK = asyncio.Lock()
ALLOWED_ISSUE_STATUSES = frozenset({"approved", "admin"})
MAX_PEERS_PER_USER = 1
RESERVED_INSTALLER_IPS = frozenset(
    {"10.9.9.1", "10.9.9.2", "10.9.9.3", "10.9.9.4", "10.9.9.5", "10.9.9.6"}
)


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


def _reserved_ips(config: AppConfig, live_ips: set[str], db_ips: set[str]) -> set[str]:
    return live_ips | db_ips | RESERVED_INSTALLER_IPS | {config.awg_server_address}


async def _allocate_ip(
    session: AsyncSession,
    config: AppConfig,
    preferred_ip: str | None = None,
) -> str:
    live_ips = parse_live_ips(awg_cli.show_iface(config))
    db_ips = await active_client_ips(session)
    reserved = _reserved_ips(config, live_ips, db_ips)
    if preferred_ip and preferred_ip not in reserved:
        from bot.services.awg_validate import is_client_ip

        if is_client_ip(preferred_ip):
            return preferred_ip
    ip = next_free_ip(reserved)
    if ip is None:
        raise IssuerError("pool_exhausted", "no free ip")
    return ip


def _server_pub_and_extras(config: AppConfig) -> tuple[str, list[str]]:
    show = ""
    try:
        show = awg_cli.show_iface(config)
    except awg_cli.AwgError:
        log.warning("awg show unavailable for obfuscation")
    pub = (config.awg_server_public_key or parse_server_public_key(show)).strip()
    extras = extra_interface_lines(config, show)
    return pub, extras


async def _issue_unlocked(
    session: AsyncSession,
    config: AppConfig,
    telegram_id: int,
    *,
    device_label: str | None = None,
    preferred_ip: str | None = None,
) -> str:
    user = await _user_for_update(session, telegram_id)
    if not _status_allows_issue(user, config, telegram_id):
        raise IssuerError("forbidden", "not approved")
    if await active_peer_count(session, telegram_id) >= MAX_PEERS_PER_USER:
        raise IssuerError("limit", "already has device")

    old_umask = os.umask(0o077)
    try:
        private_key = awg_cli.genkey(config)
        public_key = awg_cli.pubkey_from_private(config, private_key)
        psk = awg_cli.genpsk(config)
    finally:
        os.umask(old_umask)

    ip = await _allocate_ip(session, config, preferred_ip=preferred_ip)
    try:
        awg_cli.add_peer(config, public_key, ip, psk)
        awg_cli.save_iface(config)
    except awg_cli.AwgError as exc:
        raise IssuerError("awg_failed", "awg set failed") from exc

    server_pub, extras = _server_pub_and_extras(config)
    if not server_pub:
        raise IssuerError("awg_failed", "server public key missing")
    conf = render_client_conf(
        config=config,
        private_key=private_key,
        address=ip,
        psk=psk,
        extra_interface_lines=extras,
        server_public_key=server_pub,
    )
    peer = AwgPeer(
        telegram_id=telegram_id,
        slot=1,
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
    log.info("issued peer telegram_id=%s ip=%s", telegram_id, ip)
    return conf


async def _revoke_unlocked(
    session: AsyncSession,
    config: AppConfig,
    telegram_id: int,
) -> tuple[int, str | None]:
    peers = await list_active_peers(session, telegram_id)
    removed = 0
    last_ip: str | None = None
    for peer in peers:
        try:
            awg_cli.remove_peer(config, peer.client_public_key)
        except awg_cli.AwgError as exc:
            raise IssuerError("awg_failed", "awg remove failed") from exc
        last_ip = peer.client_ip
        peer.is_active = False
        peer.conf_text = ""
        peer.client_private_key = ""
        peer.preshared_key = None
        peer.revoked_at = datetime.utcnow()
        removed += 1
    if removed:
        try:
            awg_cli.save_iface(config)
        except awg_cli.AwgError as exc:
            raise IssuerError("awg_failed", "awg save failed") from exc
        log.info("revoked peers telegram_id=%s count=%s", telegram_id, removed)
    return removed, last_ip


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
        return await _issue_unlocked(
            session, config, telegram_id, device_label=device_label
        )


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


async def reissue_peer(
    session: AsyncSession,
    config: AppConfig,
    telegram_id: int,
    *,
    device_label: str | None = None,
) -> str:
    """Снять живой пир и выпустить новый ключ. IP сохраняем, если свободен."""
    telegram_id = int(telegram_id)
    async with ISSUE_LOCK:
        _removed, last_ip = await _revoke_unlocked(session, config, telegram_id)
        return await _issue_unlocked(
            session,
            config,
            telegram_id,
            device_label=device_label,
            preferred_ip=last_ip,
        )


async def revoke_user(
    session: AsyncSession,
    config: AppConfig,
    telegram_id: int,
) -> int:
    """Сначала awg, потом БД. При ошибке awg IP не освобождаем и не врём про успех."""
    telegram_id = int(telegram_id)
    async with ISSUE_LOCK:
        removed, _ip = await _revoke_unlocked(session, config, telegram_id)
        return removed


def server_status(config: AppConfig) -> str:
    from bot.services.status_summary import summarize_awg_show

    raw = awg_cli.show_iface(config)
    return summarize_awg_show(raw)
