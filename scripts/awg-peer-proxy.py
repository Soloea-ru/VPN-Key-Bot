#!/usr/bin/env python3
"""Хостовый UNIX-прокси к /usr/local/bin/awg-peer.sh через sudoers.

Контейнеры без host-net / NET_ADMIN / privileged пишут один JSON на соединение.
Процесс должен крутиться от пользователя bot (uid 10001): sudoers разрешает
только этот путь обёртки, не произвольный shell и не бинари awg.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
from collections.abc import Sequence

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
WRAPPER_DEFAULT = "/usr/local/bin/awg-peer.sh"
MAX_REQUEST_BYTES = 65536


class ProxyError(ValueError):
    """Невалидный запрос — без запуска обёртки."""


def build_sudo_argv(wrapper: str, args: Sequence[str]) -> list[str]:
    cmd = [str(part) for part in args]
    if not cmd or cmd[0] not in ALLOWED_CMDS or cmd[0] == "showconf":
        raise ProxyError("unsupported awg command")
    if any(part.startswith("-") for part in cmd[1:]):
        raise ProxyError("unsupported awg command")
    if os.path.normpath(wrapper) != WRAPPER_DEFAULT:
        raise ProxyError("unsupported wrapper")
    return ["sudo", "-n", WRAPPER_DEFAULT, *cmd]


def handle_request(raw: bytes, wrapper: str) -> dict[str, object]:
    if len(raw) > MAX_REQUEST_BYTES:
        raise ProxyError("request too large")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProxyError("invalid json") from exc
    if not isinstance(payload, dict):
        raise ProxyError("invalid json")
    args = payload.get("args")
    if not isinstance(args, list) or not all(isinstance(item, str) for item in args):
        raise ProxyError("invalid args")
    stdin = payload.get("stdin") or ""
    if not isinstance(stdin, str):
        raise ProxyError("invalid stdin")
    argv = build_sudo_argv(wrapper, args)
    try:
        completed = subprocess.run(
            argv,
            shell=False,
            check=False,
            capture_output=True,
            text=True,
            input=stdin,
            timeout=30,
            env={
                "PATH": "/usr/sbin:/usr/bin:/bin",
                "AWG_INTERFACE": os.environ.get("AWG_INTERFACE", "awg0"),
            },
        )
    except OSError:
        return {"code": 1, "stdout": "", "stderr": "wrapper failed to start"}
    except subprocess.TimeoutExpired:
        return {"code": 1, "stdout": "", "stderr": "wrapper timeout"}
    return {
        "code": int(completed.returncode),
        "stdout": completed.stdout or "",
        "stderr": "",
    }


def _serve(sock_path: str, wrapper: str) -> None:
    if os.path.exists(sock_path):
        os.unlink(sock_path)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(sock_path)
    os.chmod(sock_path, 0o660)
    server.listen(8)
    while True:
        conn, _ = server.accept()
        with conn:
            chunks: list[bytes] = []
            total = 0
            while True:
                piece = conn.recv(4096)
                if not piece:
                    break
                total += len(piece)
                if total > MAX_REQUEST_BYTES:
                    break
                chunks.append(piece)
            raw = b"".join(chunks).strip()
            try:
                reply = handle_request(raw, wrapper)
            except ProxyError:
                reply = {"code": 2, "stdout": "", "stderr": "unsupported"}
            conn.sendall(json.dumps(reply, separators=(",", ":")).encode("utf-8") + b"\n")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UNIX-прокси sudoers-обёртки awg")
    parser.add_argument("--socket", required=True)
    parser.add_argument("--wrapper", default=WRAPPER_DEFAULT)
    args = parser.parse_args(argv)
    try:
        build_sudo_argv(args.wrapper, ["show"])
    except ProxyError:
        print("wrapper path must be /usr/local/bin/awg-peer.sh", file=sys.stderr)
        return 2
    _serve(args.socket, args.wrapper)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
