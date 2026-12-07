"""Каждые N секунд: awg show transfer → PostgreSQL. Дельты считаются на чтении."""

from __future__ import annotations

import asyncio
import logging

from bot.config import AppConfig
from bot.db import add_traffic_sample, get_peer_by_public_key, session_factory
from bot.services import awg_cli
from bot.services.traffic import parse_handshakes, parse_transfer

log = logging.getLogger(__name__)


async def collect_once(config: AppConfig) -> int:
    try:
        transfer_out = awg_cli.show_transfer(config)
    except awg_cli.AwgError:
        log.warning("traffic collect skipped: transfer failed")
        return 0
    handshake_out = ""
    try:
        handshake_out = awg_cli.show_handshakes(config)
    except awg_cli.AwgError:
        handshake_out = ""
    handshakes = parse_handshakes(handshake_out)
    rows = parse_transfer(transfer_out)
    if not rows:
        return 0
    factory = session_factory()
    stored = 0
    async with factory() as session:
        for pub, rx_bytes, tx_bytes in rows:
            peer = await get_peer_by_public_key(session, pub)
            await add_traffic_sample(
                session,
                peer_id=peer.id if peer is not None else None,
                telegram_id=peer.telegram_id if peer is not None else None,
                peer_public_key=pub,
                rx_bytes=rx_bytes,
                tx_bytes=tx_bytes,
                handshake_unix=handshakes.get(pub),
            )
            stored += 1
        await session.commit()
    return stored


async def collector_loop(config: AppConfig) -> None:
    interval = max(15, int(config.traffic_interval or 60))
    while True:
        try:
            await collect_once(config)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("traffic collect failed")
        await asyncio.sleep(interval)
