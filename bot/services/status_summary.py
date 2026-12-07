from __future__ import annotations

import re

_ENDPOINT_RE = re.compile(r"endpoint:\s*\S+", re.IGNORECASE)
_ALLOWED_RE = re.compile(r"allowed ips:\s*\S+", re.IGNORECASE)


def summarize_awg_show(raw: str) -> str:
    """Интерфейс, число пиров, возраст handshake. Без endpoint телефонов."""
    if not raw:
        return "интерфейс: нет данных"
    lines = raw.splitlines()
    iface = "awg0"
    peer_count = 0
    latest = "нет"
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("interface:"):
            iface = stripped.split(":", 1)[1].strip() or iface
        if stripped.startswith("peer:"):
            peer_count += 1
        if stripped.startswith("latest handshake:"):
            latest = stripped.split(":", 1)[1].strip() or latest
    return f"интерфейс: {iface}\nпиров: {peer_count}\nпоследний handshake: {latest}"


def redact_awg_stdout(raw: str) -> str:
    text = _ENDPOINT_RE.sub("endpoint: [redacted]", raw or "")
    text = _ALLOWED_RE.sub("allowed ips: [redacted]", text)
    return text
