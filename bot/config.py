"""Конфиг процесса. Падаем при старте, если обязательные поля пусты или невалидны."""

from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigError(SystemExit):
    """Невалидный конфиг — процесс должен завершиться с кодом 1."""


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"{name} is required")
    return value


def load_admin_id(raw: str | None = None) -> int:
    source = os.environ.get("ADMIN_TELEGRAM_ID", "") if raw is None else raw
    if source is None or not str(source).strip():
        raise ConfigError("ADMIN_TELEGRAM_ID is required")
    try:
        admin_id = int(str(source).strip())
    except ValueError as exc:
        raise ConfigError("ADMIN_TELEGRAM_ID must be int") from exc
    if admin_id <= 0:
        raise ConfigError("ADMIN_TELEGRAM_ID must be a positive int")
    return admin_id


@dataclass(frozen=True)
class AppConfig:
    bot_token: str
    admin_telegram_id: int
    database_url: str
    awg_endpoint: str
    awg_interface: str
    awg_subnet: str
    awg_server_address: str
    awg_dns: str
    awg_mtu: int
    awg_max_devices: int
    awg_server_public_key: str
    awg_peer_wrapper: str
    awg_peer_sock: str
    awg_use_sudo: bool
    awg_obfuscation_file: str
    app_url: str
    initdata_max_age: int
    traffic_interval: int
    health_host: str
    health_port: int
    new_requests_per_hour: int
    denied_cooldown_hours: int
    reissue_cooldown_seconds: int
    admin_message_interval: float
    callback_cache_time: int

    def is_admin(self, user_id: int) -> bool:
        return int(user_id) == self.admin_telegram_id

    def cors_origins(self) -> list[str]:
        origin = (self.app_url or "").strip().rstrip("/")
        if not origin or origin == "*":
            return []
        return [origin]


_loaded: AppConfig | None = None


def load_config() -> AppConfig:
    admin_id = load_admin_id()
    mtu = int(os.environ.get("AWG_MTU", "1280") or "1280")
    max_devices = int(os.environ.get("AWG_MAX_DEVICES", "1") or "1")
    if max_devices != 1:
        max_devices = 1
    use_sudo_raw = os.environ.get("AWG_USE_SUDO", "1").strip().lower()
    app_url = os.environ.get("APP_URL", "").strip()
    if app_url == "*":
        app_url = ""
    return AppConfig(
        bot_token=_require("BOT_TOKEN"),
        admin_telegram_id=admin_id,
        database_url=_require("DATABASE_URL"),
        awg_endpoint=_require("AWG_ENDPOINT"),
        awg_interface=os.environ.get("AWG_INTERFACE", "awg0").strip() or "awg0",
        awg_subnet=os.environ.get("AWG_SUBNET", "10.9.9.0/24").strip() or "10.9.9.0/24",
        awg_server_address=os.environ.get("AWG_SERVER_ADDRESS", "10.9.9.1").strip()
        or "10.9.9.1",
        awg_dns=os.environ.get("AWG_DNS", "1.1.1.1, 8.8.8.8").strip()
        or "1.1.1.1, 8.8.8.8",
        awg_mtu=mtu,
        awg_max_devices=max_devices,
        awg_server_public_key=os.environ.get("AWG_SERVER_PUBLIC_KEY", "").strip(),
        awg_peer_wrapper=os.environ.get("AWG_PEER_WRAPPER", "/usr/local/bin/awg-peer.sh").strip()
        or "/usr/local/bin/awg-peer.sh",
        awg_peer_sock=os.environ.get("AWG_PEER_SOCK", "").strip(),
        awg_use_sudo=use_sudo_raw not in {"0", "false", "no"},
        awg_obfuscation_file=os.environ.get("AWG_OBFUSCATION_FILE", "").strip(),
        app_url=app_url,
        initdata_max_age=int(os.environ.get("INITDATA_MAX_AGE_SECONDS", "86400") or "86400"),
        traffic_interval=int(os.environ.get("TRAFFIC_INTERVAL_SECONDS", "60") or "60"),
        health_host=os.environ.get("HEALTH_HOST", "127.0.0.1").strip() or "127.0.0.1",
        health_port=int(os.environ.get("HEALTH_PORT", "8080") or "8080"),
        new_requests_per_hour=int(os.environ.get("NEW_REQUESTS_PER_HOUR", "20") or "20"),
        denied_cooldown_hours=int(os.environ.get("DENIED_COOLDOWN_HOURS", "24") or "24"),
        reissue_cooldown_seconds=int(os.environ.get("REISSUE_COOLDOWN_SECONDS", "300") or "300"),
        admin_message_interval=float(os.environ.get("ADMIN_MESSAGE_INTERVAL", "3") or "3"),
        callback_cache_time=int(os.environ.get("CALLBACK_CACHE_TIME", "1") or "1"),
    )


def get_config() -> AppConfig:
    global _loaded
    if _loaded is None:
        _loaded = load_config()
    return _loaded


def reset_config() -> None:
    global _loaded
    _loaded = None
