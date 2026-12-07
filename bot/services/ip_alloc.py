from __future__ import annotations

import re

from bot.services.awg_validate import is_client_ip

_ALLOWED_IP_RE = re.compile(r"10\.9\.9\.(\d+)")


def parse_live_ips(awg_show_stdout: str) -> set[str]:
    found: set[str] = set()
    for match in _ALLOWED_IP_RE.finditer(awg_show_stdout or ""):
        ip = f"10.9.9.{int(match.group(1))}"
        found.add(ip)
    return found


def next_free_ip(used: set[str]) -> str | None:
    for octet in range(7, 255):
        candidate = f"10.9.9.{octet}"
        if candidate not in used and is_client_ip(candidate):
            return candidate
    return None
