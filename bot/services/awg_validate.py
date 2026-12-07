from __future__ import annotations

import re

PUBKEY_RE = re.compile(r"^[A-Za-z0-9+/]{42,44}=$")
IP_RE = re.compile(r"^10\.9\.9\.(\d+)$")


def is_wireguard_pubkey(value: str) -> bool:
    return bool(PUBKEY_RE.fullmatch(value or ""))


def is_client_ip(value: str) -> bool:
    match = IP_RE.fullmatch(value or "")
    if not match:
        return False
    octet = int(match.group(1))
    return 7 <= octet <= 254


def require_telegram_id(value: object) -> int:
    return int(value)
