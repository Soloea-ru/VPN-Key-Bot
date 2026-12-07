from __future__ import annotations

from bot.config import AppConfig


def render_client_conf(
    *,
    config: AppConfig,
    private_key: str,
    address: str,
    psk: str,
    extra_interface_lines: list[str] | None = None,
) -> str:
    """Компактный клиентский conf. Серверный PrivateKey сюда не попадает."""
    lines = [
        "[Interface]",
        f"PrivateKey = {private_key}",
        f"Address = {address}/32",
        f"DNS = {config.awg_dns}",
        f"MTU = {config.awg_mtu}",
    ]
    for extra in extra_interface_lines or []:
        extra = extra.strip()
        if extra and not extra.lower().startswith("privatekey"):
            lines.append(extra)
    lines.extend(
        [
            "",
            "[Peer]",
            f"PublicKey = {config.awg_server_public_key}",
            f"PresharedKey = {psk}",
            f"Endpoint = {config.awg_endpoint}",
            "AllowedIPs = 0.0.0.0/0",
            "PersistentKeepalive = 25",
        ]
    )
    return "\n".join(lines) + "\n"
