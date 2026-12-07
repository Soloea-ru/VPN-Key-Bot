from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot.config import ConfigError, load_admin_id, load_config
from bot.middlewares.access import decide_access
from bot.services.awg_cli import ALLOWED_CMDS, _argv
from bot.services.awg_validate import is_client_ip, is_wireguard_pubkey, require_telegram_id
from bot.services.callbacks import parse_admin_callback
from bot.services.html_safe import escape_user_text, format_request_card
from bot.services.ip_alloc import next_free_ip, parse_live_ips
from bot.services.issuer import MAX_PEERS_PER_USER
from bot.services.rate_limit import RateLimiter
from bot.services.redact import redact
from bot.services.status_summary import summarize_awg_show


def _clear_required_env() -> None:
    for key in (
        "BOT_TOKEN",
        "ADMIN_TELEGRAM_ID",
        "DATABASE_URL",
        "AWG_ENDPOINT",
    ):
        os.environ.pop(key, None)


class AdminIdTests(unittest.TestCase):
    def test_missing_fails_closed(self) -> None:
        with self.assertRaises(ConfigError):
            load_admin_id("")
        with self.assertRaises(ConfigError):
            load_admin_id("  ")

    def test_non_int_fails_closed(self) -> None:
        with self.assertRaises(ConfigError):
            load_admin_id("not-a-number")
        with self.assertRaises(ConfigError):
            load_admin_id("@admin")

    def test_int_ok_and_compared_as_int(self) -> None:
        self.assertEqual(load_admin_id("7434613118"), 7434613118)
        self.assertTrue(load_admin_id("42") == 42)

    def test_load_config_requires_secrets(self) -> None:
        _clear_required_env()
        os.environ["ADMIN_TELEGRAM_ID"] = "1"
        with self.assertRaises(ConfigError):
            load_config()
        os.environ["BOT_TOKEN"] = "token"
        os.environ["DATABASE_URL"] = "postgresql+asyncpg://u:p@localhost/db"
        with self.assertRaises(ConfigError):
            load_config()
        os.environ["AWG_ENDPOINT"] = "203.0.113.1:39743"
        cfg = load_config()
        self.assertIsInstance(cfg.admin_telegram_id, int)
        self.assertTrue(cfg.is_admin(1))
        self.assertFalse(cfg.is_admin(2))
        self.assertEqual(cfg.awg_max_devices, 1)


class CallbackTests(unittest.TestCase):
    def test_parses_action_and_int(self) -> None:
        self.assertEqual(parse_admin_callback("approve:123"), ("approve", 123))
        self.assertEqual(parse_admin_callback("deny:1"), ("deny", 1))
        self.assertEqual(parse_admin_callback("revoke:99"), ("revoke", 99))

    def test_rejects_prefix_collisions_and_non_int(self) -> None:
        self.assertIsNone(parse_admin_callback("approve_all:1"))
        self.assertIsNone(parse_admin_callback("approve"))
        self.assertIsNone(parse_admin_callback("approve:abc"))
        self.assertIsNone(parse_admin_callback("approve:1:extra"))
        self.assertIsNone(parse_admin_callback("promote:1"))


class AccessTests(unittest.TestCase):
    def test_ignores_groups(self) -> None:
        decision = decide_access(
            admin_id=1, user_id=1, chat_type="group", is_start=True, status=None
        )
        self.assertFalse(decision.allow)

    def test_start_allowed_for_unknown(self) -> None:
        decision = decide_access(
            admin_id=1, user_id=2, chat_type="private", is_start=True, status=None
        )
        self.assertTrue(decision.allow)

    def test_pending_blocked_except_start(self) -> None:
        decision = decide_access(
            admin_id=1, user_id=2, chat_type="private", is_start=False, status="pending"
        )
        self.assertFalse(decision.allow)

    def test_approved_and_admin_pass(self) -> None:
        self.assertTrue(
            decide_access(
                admin_id=1, user_id=2, chat_type="private", is_start=False, status="approved"
            ).allow
        )
        self.assertTrue(
            decide_access(
                admin_id=1, user_id=1, chat_type="private", is_start=False, status=None
            ).allow
        )


class AwgValidateTests(unittest.TestCase):
    def test_pubkey_and_ip(self) -> None:
        self.assertTrue(is_wireguard_pubkey("A" * 43 + "="))
        self.assertFalse(is_wireguard_pubkey("short="))
        self.assertTrue(is_client_ip("10.9.9.7"))
        self.assertTrue(is_client_ip("10.9.9.254"))
        self.assertFalse(is_client_ip("10.9.9.1"))
        self.assertFalse(is_client_ip("10.9.9.6"))
        self.assertFalse(is_client_ip("10.8.0.7"))
        self.assertEqual(require_telegram_id("12"), 12)
        with self.assertRaises(ValueError):
            require_telegram_id("n/a")

    def test_wrapper_argv_never_shell_and_no_showconf(self) -> None:
        os.environ.update(
            {
                "BOT_TOKEN": "t",
                "ADMIN_TELEGRAM_ID": "1",
                "DATABASE_URL": "postgresql+asyncpg://u:p@localhost/db",
                "AWG_ENDPOINT": "203.0.113.1:39743",
            }
        )
        cfg = load_config()
        argv = _argv(cfg, ["add", "A" * 43 + "=", "10.9.9.7"])
        self.assertEqual(argv[0], "sudo")
        self.assertNotIn("showconf", ALLOWED_CMDS)
        from bot.services.awg_cli import AwgError

        with self.assertRaises(AwgError):
            _argv(cfg, ["showconf"])


class IpAllocTests(unittest.TestCase):
    def test_skips_reserved_and_used(self) -> None:
        used = parse_live_ips("allowed ips: 10.9.9.7/32\nallowed ips: 10.9.9.8/32")
        used.update({"10.9.9.1", "10.9.9.2", "10.9.9.3", "10.9.9.4", "10.9.9.5", "10.9.9.6"})
        self.assertEqual(next_free_ip(used), "10.9.9.9")

    def test_exhausted_returns_none(self) -> None:
        used = {f"10.9.9.{n}" for n in range(7, 255)}
        self.assertIsNone(next_free_ip(used))

    def test_one_peer_per_user(self) -> None:
        self.assertEqual(MAX_PEERS_PER_USER, 1)


class HtmlAndLogTests(unittest.TestCase):
    def test_id_is_first_line(self) -> None:
        card = format_request_card(123, "<b>x</b>", "Ann")
        self.assertTrue(card.startswith("123\n"))
        self.assertIn("<b>x</b>", card)

    def test_escape(self) -> None:
        self.assertIn("&lt;", escape_user_text("<script>"))

    def test_redact_secrets(self) -> None:
        text = (
            "PrivateKey = abc\nPresharedKey = def\nHeaderProtectionKey = hdr\n"
            "I1 = camouflage\npostgresql+asyncpg://u:p@h/db\nBOT_TOKEN=zzz\n"
            "https://api.telegram.org/bot111:SECRET/sendMessage"
        )
        redacted = redact(text)
        self.assertNotIn("abc", redacted)
        self.assertNotIn("zzz", redacted)
        self.assertNotIn("hdr", redacted)
        self.assertNotIn("camouflage", redacted)
        self.assertNotIn("SECRET", redacted)
        self.assertIn("[redacted]", redacted)

    def test_awg_summary_omits_endpoint(self) -> None:
        raw = (
            "interface: awg0\n"
            "peer: abcd\n"
            "  endpoint: 198.51.100.9:12345\n"
            "  latest handshake: 3 seconds ago\n"
        )
        summary = summarize_awg_show(raw)
        self.assertNotIn("198.51.100.9", summary)
        self.assertIn("пиров: 1", summary)


class RateLimitTests(unittest.TestCase):
    def test_caps_new_requests_and_one_digest(self) -> None:
        limiter = RateLimiter(
            new_requests_per_hour=2,
            denied_cooldown_hours=24,
            reissue_cooldown_seconds=60,
            admin_interval=3,
        )
        self.assertTrue(limiter.allow_new_request())
        self.assertTrue(limiter.allow_new_request())
        self.assertFalse(limiter.allow_new_request())
        self.assertFalse(limiter.allow_new_request())
        first = limiter.take_digest()
        second = limiter.take_digest()
        self.assertEqual(first, 2)
        self.assertEqual(second, 0)


class SourceInvariantTests(unittest.TestCase):
    def _read(self, rel: str) -> str:
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_no_create_key_or_lookup(self) -> None:
        main = self._read("backend/app/main.py")
        self.assertNotIn("/api/create-key", main)
        self.assertNotIn("/api/user/", main)
        self.assertNotIn("0.0.0.0", main)
        self.assertIn("docs_url=None", main)
        api_js = self._read("frontend/api.js")
        self.assertNotIn("urlParams", api_js)
        self.assertNotIn("searchParams", api_js)
        self.assertNotIn("|| 1", api_js)
        self.assertNotIn("innerHTML", api_js)
        self.assertIn("X-Telegram-Init-Data", api_js)
        self.assertIn("Telegram.WebApp.initData", api_js)

    def test_sql_is_parameterized(self) -> None:
        hits: list[str] = []
        needles = ('text(f"', "text(f'", 'execute(f"', "execute(f'", "text(f'''")
        for path in ROOT.rglob("*.py"):
            if ".git" in path.parts or "venv" in path.parts or "tests" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            for needle in needles:
                if needle in text:
                    hits.append(f"{path}:{needle}")
        self.assertEqual(hits, [])
        models = self._read("bot/models.py")
        self.assertIn("TrafficSample", models)
        self.assertIn("uq_awg_peers_active_user", models)
        self.assertIn("class AwgPeer", models)
        self.assertNotIn("VPNKey", models)
        self.assertNotIn("vpn_keys", models)

    def test_compose_variant_b(self) -> None:
        compose = self._read("docker-compose.yml")
        yaml_body = "\n".join(
            line for line in compose.splitlines() if not line.lstrip().startswith("#")
        )
        self.assertNotIn("vpn_pass", yaml_body)
        self.assertNotIn("5432:5432", yaml_body)
        self.assertNotIn("8000:8000", yaml_body)
        self.assertNotIn("network_mode: host", yaml_body)
        self.assertNotIn("NET_ADMIN", yaml_body)
        self.assertNotIn("privileged:", yaml_body)
        self.assertIn("POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD in .env}", yaml_body)
        self.assertIn('user: "10001:10001"', yaml_body)
        self.assertIn("replicas: 1", yaml_body)
        self.assertIn("AWG_MAX_DEVICES: ${AWG_MAX_DEVICES:-1}", yaml_body)
        self.assertIn("443:443", yaml_body)
        self.assertIn("80:80", yaml_body)
        self.assertNotIn("5432:5432", yaml_body)
        self.assertNotIn("8000:8000", yaml_body)

    def test_no_shell_true(self) -> None:
        hits = []
        for path in ROOT.rglob("*.py"):
            if ".git" in path.parts or "venv" in path.parts or "tests" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            if "shell=True" in text:
                hits.append(str(path))
        self.assertEqual(hits, [])

    def test_echo_false_in_bot_db(self) -> None:
        self.assertIn("echo=False", self._read("bot/db.py"))
        self.assertNotIn("echo=True", self._read("bot/db.py"))

    def test_wrapper_rejects_showconf(self) -> None:
        script = ROOT / "scripts" / "awg-peer.sh"
        completed = subprocess.run(
            ["bash", str(script), "showconf"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(completed.returncode, 0)
        bad_add = subprocess.run(
            ["bash", str(script), "add", "not-a-key", "10.9.9.7"],
            check=False,
            capture_output=True,
            text=True,
            input="psk\n",
        )
        self.assertEqual(bad_add.returncode, 2)
        reserved_ip = subprocess.run(
            ["bash", str(script), "add", "A" * 43 + "=", "10.9.9.1"],
            check=False,
            capture_output=True,
            text=True,
            input="psk\n",
        )
        self.assertEqual(reserved_ip.returncode, 2)

    def test_sudoers_is_path_only(self) -> None:
        text = self._read("scripts/sudoers.bot-awg")
        self.assertIn("NOPASSWD: /usr/local/bin/awg-peer.sh", text)
        self.assertNotIn("ALL=(root) NOPASSWD: ALL", text)
        self.assertNotIn("/bin/bash", text)

    def test_env_example_has_no_vpn_pass_or_admin_defaults(self) -> None:
        example = self._read(".env.example")
        self.assertNotIn("vpn_pass", example)
        self.assertNotIn("XUI_PASSWORD=admin", example)
        self.assertNotIn("7434613118", example)


class HealthBindTests(unittest.TestCase):
    def test_health_rejects_non_loopback(self) -> None:
        from bot.main import start_health_server

        with self.assertRaises(RuntimeError):
            start_health_server("0.0.0.0", 8099)

    def test_health_loopback(self) -> None:
        from bot.main import start_health_server
        import urllib.request

        server = start_health_server("127.0.0.1", 0)
        port = server.server_address[1]
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn(b"ok", resp.read())
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
