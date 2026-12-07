from __future__ import annotations

import json
import logging
import os
import socket
import subprocess
from collections.abc import Sequence

from bot.config import AppConfig
from bot.services.awg_validate import is_client_ip, is_wireguard_pubkey

log = logging.getLogger(__name__)

ALLOWED_CMDS = frozenset(
    {
        "add",
        "remove",
        "save",
        "show",
        "show-transfer",
        "show-handshakes",
        "genkey",
        "pubkey",
        "genpsk",
    }
)


class AwgError(RuntimeError):
    pass


def _argv(config: AppConfig, args: Sequence[str]) -> list[str]:
    wrapper = config.awg_peer_wrapper
    cmd = list(args)
    if not cmd or cmd[0] not in ALLOWED_CMDS:
        raise AwgError("unsupported awg command")
    if cmd[0] == "showconf":
        raise AwgError("showconf is forbidden")
    if config.awg_use_sudo:
        return ["sudo", "-n", wrapper, *cmd]
    return [wrapper, *cmd]


def _run_via_sock(
    sock_path: str,
    args: Sequence[str],
    *,
    input_text: str | None = None,
    timeout: int = 30,
) -> str:
    payload = json.dumps(
        {"args": list(args), "stdin": input_text or ""},
        separators=(",", ":"),
    ).encode("utf-8")
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(sock_path)
        sock.sendall(payload + b"\n")
        sock.shutdown(socket.SHUT_WR)
        chunks: list[bytes] = []
        while True:
            piece = sock.recv(65536)
            if not piece:
                break
            chunks.append(piece)
    except OSError as exc:
        raise AwgError("awg wrapper failed to start") from exc
    finally:
        sock.close()
    try:
        reply = json.loads(b"".join(chunks).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AwgError("awg wrapper failed") from exc
    if not isinstance(reply, dict) or reply.get("code") != 0:
        log.warning("awg wrapper failed cmd=%s code=%s", args[0] if args else "", reply.get("code") if isinstance(reply, dict) else "")
        raise AwgError("awg wrapper failed")
    return str(reply.get("stdout") or "")


def run_awg(
    config: AppConfig,
    args: Sequence[str],
    *,
    input_text: str | None = None,
    timeout: int = 30,
) -> str:
    _argv(config, args)
    log.info("awg wrapper cmd=%s", args[0] if args else "")
    if config.awg_peer_sock:
        return _run_via_sock(
            config.awg_peer_sock,
            args,
            input_text=input_text,
            timeout=timeout,
        )
    argv = _argv(config, args)
    try:
        completed = subprocess.run(
            argv,
            shell=False,
            check=False,
            capture_output=True,
            text=True,
            input=input_text,
            timeout=timeout,
            env={**os.environ, "AWG_INTERFACE": config.awg_interface},
        )
    except OSError as exc:
        raise AwgError("awg wrapper failed to start") from exc
    if completed.returncode != 0:
        log.warning("awg wrapper failed cmd=%s code=%s", args[0], completed.returncode)
        raise AwgError("awg wrapper failed")
    return completed.stdout or ""


def add_peer(config: AppConfig, pubkey: str, ip: str, psk: str) -> None:
    if not is_wireguard_pubkey(pubkey):
        raise AwgError("invalid pubkey")
    if not is_client_ip(ip):
        raise AwgError("invalid ip")
    run_awg(config, ["add", pubkey, ip], input_text=psk)


def remove_peer(config: AppConfig, pubkey: str) -> None:
    if not is_wireguard_pubkey(pubkey):
        raise AwgError("invalid pubkey")
    run_awg(config, ["remove", pubkey])


def save_iface(config: AppConfig) -> None:
    run_awg(config, ["save"])


def show_iface(config: AppConfig) -> str:
    return run_awg(config, ["show"])


def show_transfer(config: AppConfig) -> str:
    return run_awg(config, ["show-transfer"])


def show_handshakes(config: AppConfig) -> str:
    return run_awg(config, ["show-handshakes"])


def genkey(config: AppConfig) -> str:
    return run_awg(config, ["genkey"]).strip()


def pubkey_from_private(config: AppConfig, private_key: str) -> str:
    return run_awg(config, ["pubkey"], input_text=private_key).strip()


def genpsk(config: AppConfig) -> str:
    return run_awg(config, ["genpsk"]).strip()
