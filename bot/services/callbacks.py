from __future__ import annotations

import re

CALLBACK_RE = re.compile(r"^(approve|deny|revoke):(\d+)$")


def parse_admin_callback(data: str | None) -> tuple[str, int] | None:
    """Только action + int id. Не startswith('approve') — не пересекается с approve_all."""
    if not data:
        return None
    match = CALLBACK_RE.fullmatch(data)
    if not match:
        return None
    return match.group(1), int(match.group(2))
