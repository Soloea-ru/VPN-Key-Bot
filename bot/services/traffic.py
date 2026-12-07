"""Разбор `awg show transfer` / latest-handshakes и дельты счётчиков."""

from __future__ import annotations

from bot.services.awg_validate import is_wireguard_pubkey


def parse_transfer(stdout: str) -> list[tuple[str, int, int]]:
    rows: list[tuple[str, int, int]] = []
    for line in (stdout or "").splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        pub, rx_raw, tx_raw = parts[0], parts[1], parts[2]
        if not is_wireguard_pubkey(pub):
            continue
        try:
            rows.append((pub, int(rx_raw), int(tx_raw)))
        except ValueError:
            continue
    return rows


def parse_handshakes(stdout: str) -> dict[str, int]:
    found: dict[str, int] = {}
    for line in (stdout or "").splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        pub, ts_raw = parts[0], parts[1]
        if not is_wireguard_pubkey(pub):
            continue
        try:
            found[pub] = int(ts_raw)
        except ValueError:
            continue
    return found


def delta_bytes(previous: int | None, current: int) -> int:
    """Если счётчик уменьшился — рестарт awg0, дельта 0."""
    if previous is None:
        return 0
    if current < previous:
        return 0
    return int(current) - int(previous)
