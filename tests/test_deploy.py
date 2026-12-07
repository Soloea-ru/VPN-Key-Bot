from __future__ import annotations

import importlib.util
import os
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_PROXY_PATH = ROOT / "scripts" / "awg-peer-proxy.py"
_SPEC = importlib.util.spec_from_file_location("awg_peer_proxy", _PROXY_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_PROXY = importlib.util.module_from_spec(_SPEC)
sys.modules["awg_peer_proxy"] = _PROXY
_SPEC.loader.exec_module(_PROXY)


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _yaml_no_comments(text: str) -> str:
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    )


class ComposeDeployTests(unittest.TestCase):
    def test_stack_has_caddy_https_and_no_wan_db(self) -> None:
        compose = _read("docker-compose.yml")
        body = _yaml_no_comments(compose)
        self.assertIn("caddy:", body)
        self.assertIn("443:443", body)
        self.assertIn("80:80", body)
        self.assertNotIn("5432:5432", body)
        self.assertNotIn("8000:8000", body)
        self.assertNotIn("network_mode: host", body)
        self.assertNotIn("NET_ADMIN", body)
        self.assertNotIn("privileged:", body)
        self.assertNotIn("vpn_pass", body)
        for service in ("postgres:", "backend:", "bot:", "caddy:"):
            self.assertIn(service, body)
        self.assertEqual(body.count("restart: unless-stopped"), 4)

    def test_no_bootstrap_script(self) -> None:
        self.assertFalse((ROOT / "scripts" / "bootstrap-awg.sh").exists())
        install = _read("deploy/install-wrapper.sh")
        self.assertIn("bootstrap-awg.sh никогда не вызываем", install)


class SystemdTests(unittest.TestCase):
    def test_compose_unit_after_awg0(self) -> None:
        unit = _read("deploy/vpn-key-bot.service")
        self.assertIn("After=docker.service network-online.target awg-quick@awg0.service", unit)
        self.assertIn("Wants=network-online.target awg-quick@awg0.service", unit)
        self.assertIn("WantedBy=multi-user.target", unit)
        self.assertIn("docker compose up -d --remove-orphans", unit)
        self.assertNotIn("@reboot", unit)

    def test_proxy_unit_is_host_sudoers_path(self) -> None:
        unit = _read("deploy/awg-peer-proxy.service")
        self.assertIn("User=bot", unit)
        self.assertIn("Restart=unless-stopped", unit)
        self.assertIn("awg-quick@awg0.service", unit)


class EnvExampleTests(unittest.TestCase):
    def test_placeholders_and_https(self) -> None:
        example = _read(".env.example")
        self.assertIn("APP_URL=https://mini.example.com", example)
        self.assertIn("APP_HOST=mini.example.com", example)
        self.assertIn("AWG_MAX_DEVICES=1", example)
        self.assertNotIn("vpn_pass", example)
        self.assertNotIn("7434613118", example)
        self.assertNotIn("XUI_PASSWORD=admin", example)


class AwgProxyTests(unittest.TestCase):
    def test_sudo_argv_rejects_showconf_and_flags(self) -> None:
        argv = _PROXY.build_sudo_argv("/usr/local/bin/awg-peer.sh", ["show"])
        self.assertEqual(argv[0], "sudo")
        self.assertEqual(argv[2], "/usr/local/bin/awg-peer.sh")
        with self.assertRaises(_PROXY.ProxyError):
            _PROXY.build_sudo_argv("/usr/local/bin/awg-peer.sh", ["showconf"])
        with self.assertRaises(_PROXY.ProxyError):
            _PROXY.build_sudo_argv("/usr/local/bin/awg-peer.sh", ["add", "--help"])
        with self.assertRaises(_PROXY.ProxyError):
            _PROXY.build_sudo_argv("/tmp/awg-peer.sh", ["show"])

    def test_handle_request_invalid_json(self) -> None:
        with self.assertRaises(_PROXY.ProxyError):
            _PROXY.handle_request(b"not-json", "/usr/local/bin/awg-peer.sh")
        with self.assertRaises(_PROXY.ProxyError):
            _PROXY.handle_request(b'{"args":["showconf"]}', "/usr/local/bin/awg-peer.sh")

    def test_cli_uses_unix_socket(self) -> None:
        os.environ.update(
            {
                "BOT_TOKEN": "t",
                "ADMIN_TELEGRAM_ID": "1",
                "DATABASE_URL": "postgresql+asyncpg://u:p@localhost/db",
                "AWG_ENDPOINT": "203.0.113.1:39743",
            }
        )
        from bot.config import load_config
        from bot.services.awg_cli import AwgError, run_awg

        tmp = tempfile.mkdtemp()
        sock_path = str(Path(tmp) / "awg-peer.sock")
        ready = threading.Event()

        def _server() -> None:
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server.bind(sock_path)
            server.listen(1)
            ready.set()
            conn, _ = server.accept()
            with conn:
                conn.recv(65536)
                conn.sendall(b'{"code":0,"stdout":"ok-from-sock"}\n')
            server.close()

        thread = threading.Thread(target=_server, daemon=True)
        thread.start()
        self.assertTrue(ready.wait(2))
        previous = os.environ.get("AWG_PEER_SOCK")
        os.environ["AWG_PEER_SOCK"] = sock_path
        try:
            cfg = load_config()
            self.assertEqual(run_awg(cfg, ["show"]).strip(), "ok-from-sock")
            with self.assertRaises(AwgError):
                run_awg(cfg, ["showconf"])
        finally:
            if previous is None:
                os.environ.pop("AWG_PEER_SOCK", None)
            else:
                os.environ["AWG_PEER_SOCK"] = previous
            thread.join(2)
