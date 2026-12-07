from __future__ import annotations

from bot.config import AppConfig


def render_client_conf(
    *,
    config: AppConfig,
    private_key: str,
    address: str,
    psk: str | None,
    extra_interface_lines: list[str] | None = None,
    server_public_key: str | None = None,
) -> str:
    """Компактный native AmneziaWG 3.1. Пустые I2–I5 не эмитим. PrivateKey сервера сюда не попадает."""
    pub = (server_public_key or config.awg_server_public_key or "").strip()
    lines = [
        "[Interface]",
        f"PrivateKey = {private_key}",
        f"Address = {address}/32",
        f"DNS = {config.awg_dns}",
        f"MTU = {config.awg_mtu}",
    ]
    skip_prefixes = ("privatekey", "address", "dns", "mtu", "i2", "i3", "i4", "i5")
    for extra in extra_interface_lines or []:
        extra = extra.strip()
        if not extra:
            continue
        lowered = extra.lower()
        if any(lowered.startswith(prefix) for prefix in skip_prefixes):
            continue
        if lowered.startswith("i2") or re_is_empty_i(extra):
            continue
        lines.append(extra)
    peer_lines = [
        "",
        "[Peer]",
        f"PublicKey = {pub}",
    ]
    if psk:
        peer_lines.append(f"PresharedKey = {psk}")
    peer_lines.extend(
        [
            f"Endpoint = {config.awg_endpoint}",
            "AllowedIPs = 0.0.0.0/0",
            "PersistentKeepalive = 25",
        ]
    )
    lines.extend(peer_lines)
    return "\n".join(lines) + "\n"


def re_is_empty_i(line: str) -> bool:
    stripped = line.strip()
    if len(stripped) >= 2 and stripped[0] in "Ii" and stripped[1] in "2345":
        rest = stripped[2:].lstrip()
        return rest == "" or rest.startswith("=") and not rest.lstrip("=").strip()
    return False
