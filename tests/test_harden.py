"""Harden-and-test: HMAC без initData, approve→issue, revoke/reissue без reuse IP/ключа."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import time
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

TOKEN = "test-bot-token"
ADMIN_ID = 42
USER_ID = 7
PUB_OLD = "B" * 43 + "="
PUB_NEW = "C" * 43 + "="
PUB_OTHER = "D" * 43 + "="

API_UNAUTH_CASES = (
    ("GET", "/api/me", None),
    ("GET", "/api/devices", None),
    ("POST", "/api/devices", None),
    ("GET", "/api/devices/conf", None),
    ("POST", "/api/devices/reissue", None),
    ("POST", "/api/devices/revoke", None),
    ("GET", "/api/admin/pending", None),
    ("POST", "/api/admin/approve", {"telegram_id": USER_ID}),
    ("POST", "/api/admin/deny", {"telegram_id": USER_ID}),
    ("POST", "/api/admin/revoke", {"telegram_id": USER_ID}),
    ("GET", "/api/admin/users", None),
    ("GET", "/api/admin/traffic", None),
)


def _init_data(user_id: int, *, auth_date: int | None = None, token: str = TOKEN) -> str:
    user = json.dumps(
        {"id": int(user_id), "first_name": "Ann", "username": "ann"},
        separators=(",", ":"),
    )
    fields = {
        "auth_date": str(auth_date if auth_date is not None else int(time.time())),
        "query_id": "AAE",
        "user": user,
    }
    data_check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode("utf-8"), hashlib.sha256).digest()
    digest = hmac.new(secret, data_check.encode("utf-8"), hashlib.sha256).hexdigest()
    return urlencode({**fields, "hash": digest})


def _set_env() -> None:
    os.environ["BOT_TOKEN"] = TOKEN
    os.environ["ADMIN_TELEGRAM_ID"] = str(ADMIN_ID)
    os.environ["DATABASE_URL"] = "postgresql+asyncpg://u:p@localhost/db"
    os.environ["AWG_ENDPOINT"] = "80.71.236.36:39743"
    os.environ["APP_URL"] = "https://mini.example"
    os.environ["AWG_SERVER_PUBLIC_KEY"] = "TzjhCEv6/J5w2E6VLO34CgeFvwT8JiAYvJPjOvTrSh4="


def _headers(user_id: int) -> dict[str, str]:
    return {"X-Telegram-Init-Data": _init_data(user_id)}


class DummySession:
    def __init__(self) -> None:
        self.added: list = []

    def add(self, obj) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None


class FakePeer:
    def __init__(self, **kwargs) -> None:
        self.telegram_id = int(kwargs.get("telegram_id", USER_ID))
        self.slot = 1
        self.device_label = kwargs.get("device_label")
        self.client_public_key = kwargs.get("pub", PUB_OLD)
        self.client_private_key = kwargs.get("priv", "old-priv")
        self.preshared_key = kwargs.get("psk", "old-psk")
        self.client_ip = kwargs.get("ip", "10.9.9.7")
        self.conf_text = kwargs.get("conf", "PrivateKey = old-priv\n")
        self.is_active = kwargs.get("is_active", True)
        self.revoked_at = None
        self.created_at = None


class FakeUserRow:
    def __init__(self, status: str, telegram_id: int = USER_ID) -> None:
        self.status = status
        self.username = "ann"
        self.first_name = "Ann"
        self.telegram_id = telegram_id
        self.created_at = None


@asynccontextmanager
async def _fake_db():
    yield DummySession()


class SourceAndLogTests(unittest.TestCase):
    def _read(self, rel: str) -> str:
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_redact_covers_conf_initdata_and_bot_url(self) -> None:
        from bot.services.redact import redact

        blob = (
            "PrivateKey = secretpriv\n"
            "PresharedKey = secretpsk\n"
            "HeaderProtectionKey = hdrmaterial\n"
            "I1 = camouflage-blob\n"
            "X-Telegram-Init-Data: query_id=AAE&hash=0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef\n"
            "https://api.telegram.org/bot123456:AAEsecretTOKEN/sendMessage\n"
            "Authorization: Bearer leaked-bearer\n"
        )
        out = redact(blob)
        self.assertNotIn("secretpriv", out)
        self.assertNotIn("secretpsk", out)
        self.assertNotIn("hdrmaterial", out)
        self.assertNotIn("camouflage-blob", out)
        self.assertNotIn("AAEsecretTOKEN", out)
        self.assertNotIn("leaked-bearer", out)
        self.assertIn("[redacted]", out)

    def test_caddy_drops_request_headers(self) -> None:
        caddy = self._read("deploy/Caddyfile")
        self.assertIn("request>headers delete", caddy)
        self.assertIn("Тела запросов и заголовок initData в лог не пишем", caddy)

    def test_uvicorn_no_access_log(self) -> None:
        docker = self._read("backend/Dockerfile")
        self.assertIn("--no-access-log", docker)
        instructions = "\n".join(
            line for line in docker.splitlines() if not line.lstrip().startswith("#")
        )
        self.assertNotIn("EXPOSE 8000", instructions)

    def test_chat_does_not_mint_conf(self) -> None:
        admin = self._read("bot/handlers/admin.py")
        user = self._read("bot/handlers/user.py")
        self.assertNotIn("user_keyboard", admin)
        self.assertNotIn("BufferedInputFile", admin)
        self.assertNotIn("issue_slot", admin)
        self.assertIn("Откройте приложение.", admin)
        self.assertNotIn("issue_slot", user)
        self.assertNotIn("reissue_peer", user)
        self.assertNotIn("BufferedInputFile", user)
        self.assertIn("только в Mini App", user)
        auth = self._read("backend/app/auth.py")
        self.assertIn("Depends(get_config)", auth)
        self.assertNotIn("config: AppConfig | None = None", auth)

    def test_echo_false_and_no_vpn_pass(self) -> None:
        self.assertIn("echo=False", self._read("bot/db.py"))
        self.assertNotIn("vpn_pass", self._read("docker-compose.yml"))
        self.assertNotIn("vpn_pass", self._read(".env.example"))
        self.assertNotIn("7434613118", self._read(".env.example"))

    def test_qr_is_native_conf_not_vpn(self) -> None:
        js = self._read("frontend/app.js")
        self.assertIn('qrcode(0, "M")', js)
        self.assertIn("не vpn://", js)
        self.assertIn("Create from QR code", js)
        self.assertIn("Scan QR code", js)
        self.assertNotIn("vpn://", self._read("bot/services/conf.py"))


class HmacRejectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        _set_env()
        from bot.config import reset_config

        reset_config()
        from fastapi.testclient import TestClient

        from app.main import app

        cls.app = app
        try:
            cls.client = TestClient(app, lifespan="off", raise_server_exceptions=False)
        except TypeError:
            cls.client = TestClient(app, raise_server_exceptions=False)

    def test_every_api_route_401_without_initdata(self) -> None:
        for method, path, body in API_UNAUTH_CASES:
            if method == "GET":
                response = self.client.get(path)
            else:
                response = self.client.post(path, json=body)
            self.assertEqual(response.status_code, 401, path)
            self.assertEqual(response.json(), {"detail": "unauthorized"})
            self.assertNotIn("SQLSTATE", response.text)
            self.assertNotIn(TOKEN, response.text)

    def test_empty_header_and_query_tg_id_still_401(self) -> None:
        response = self.client.get("/api/me", headers={"X-Telegram-Init-Data": ""})
        self.assertEqual(response.status_code, 401)
        response = self.client.post("/api/devices?tg_id=1")
        self.assertEqual(response.status_code, 401)
        response = self.client.post(
            "/api/devices?tg_id=1",
            json={"telegram_id": 1},
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("bot_token", response.text)
        self.assertNotIn("database_url", response.text)
        response = self.client.post(
            "/api/admin/approve?tg_id=1",
            json={"telegram_id": 1},
        )
        self.assertEqual(response.status_code, 401)

    def test_non_admin_cannot_approve(self) -> None:
        response = self.client.post(
            "/api/admin/approve",
            json={"telegram_id": USER_ID},
            headers=_headers(USER_ID),
        )
        self.assertEqual(response.status_code, 403)


class ApproveIssueHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        _set_env()
        from bot.config import reset_config

        reset_config()
        from fastapi.testclient import TestClient

        from app.main import app

        cls.app = app
        try:
            cls.client = TestClient(app, lifespan="off", raise_server_exceptions=False)
        except TypeError:
            cls.client = TestClient(app, raise_server_exceptions=False)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()

    def test_pending_cannot_issue(self) -> None:
        from app.auth import VerifiedUser, current_user

        self.app.dependency_overrides[current_user] = lambda: VerifiedUser(
            telegram_id=USER_ID, username="ann", first_name="Ann", is_admin=False
        )
        with (
            patch("app.routes_user.db_session", _fake_db),
            patch(
                "app.routes_user.get_user",
                AsyncMock(return_value=FakeUserRow("pending")),
            ),
        ):
            response = self.client.post("/api/devices", headers=_headers(USER_ID))
        self.assertEqual(response.status_code, 403)

    def test_approve_then_issue_returns_native_conf(self) -> None:
        from app.auth import VerifiedUser, current_user, require_admin

        conf = (
            "[Interface]\n"
            "PrivateKey = client-priv\n"
            "Address = 10.9.9.7/32\n"
            "[Peer]\n"
            "Endpoint = 80.71.236.36:39743\n"
        )

        self.app.dependency_overrides[require_admin] = lambda: VerifiedUser(
            telegram_id=ADMIN_ID, username="admin", first_name="Aleksey", is_admin=True
        )
        with (
            patch("app.routes_admin.db_session", _fake_db),
            patch("app.routes_admin._set_status", AsyncMock()),
            patch("app.routes_admin.send_dm", AsyncMock(return_value=True)),
        ):
            approved = self.client.post(
                "/api/admin/approve",
                json={"telegram_id": USER_ID},
                headers=_headers(ADMIN_ID),
            )
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.json()["status"], "approved")
        self.assertNotIn("PrivateKey", approved.text)

        self.app.dependency_overrides[current_user] = lambda: VerifiedUser(
            telegram_id=USER_ID, username="ann", first_name="Ann", is_admin=False
        )
        with (
            patch("app.routes_user.db_session", _fake_db),
            patch(
                "app.routes_user.get_user",
                AsyncMock(return_value=FakeUserRow("approved")),
            ),
            patch("app.routes_user.issue_slot", AsyncMock(return_value=conf)),
        ):
            issued = self.client.post("/api/devices", headers=_headers(USER_ID))
        self.assertEqual(issued.status_code, 200)
        body = issued.json()
        self.assertIn("PrivateKey", body["conf"])
        self.assertNotIn("vpn://", body["conf"])
        self.assertIn("10.9.9.7", body["conf"])

    def test_second_issue_while_active_is_409(self) -> None:
        from app.auth import VerifiedUser, current_user
        from bot.services.issuer import IssuerError

        self.app.dependency_overrides[current_user] = lambda: VerifiedUser(
            telegram_id=USER_ID, username="ann", first_name="Ann", is_admin=False
        )
        with (
            patch("app.routes_user.db_session", _fake_db),
            patch(
                "app.routes_user.get_user",
                AsyncMock(return_value=FakeUserRow("approved")),
            ),
            patch(
                "app.routes_user.issue_slot",
                AsyncMock(side_effect=IssuerError("limit", "already has device")),
            ),
        ):
            response = self.client.post("/api/devices", headers=_headers(USER_ID))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {"detail": "already has device"})


class IssuerReuseTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        _set_env()
        from bot.config import load_config, reset_config

        reset_config()
        self.config = load_config()

    def _cli(self, *, show: str = "", genkey: str = "new-priv", pub: str = PUB_NEW, psk: str = "new-psk"):
        cli = MagicMock()
        cli.show_iface.return_value = show
        cli.genkey.return_value = genkey
        cli.pubkey_from_private.return_value = pub
        cli.genpsk.return_value = psk
        cli.add_peer.return_value = None
        cli.remove_peer.return_value = None
        cli.save_iface.return_value = None
        return cli

    async def test_issue_skips_installer_and_live_ips(self) -> None:
        from bot.services.issuer import issue_slot

        session = DummySession()
        user = SimpleNamespace(status="approved", telegram_id=USER_ID)
        cli = self._cli(show="allowed ips: 10.9.9.7/32\nallowed ips: 10.9.9.8/32")
        with (
            patch("bot.services.issuer._user_for_update", AsyncMock(return_value=user)),
            patch("bot.services.issuer.active_peer_count", AsyncMock(return_value=0)),
            patch("bot.services.issuer.active_client_ips", AsyncMock(return_value=set())),
            patch("bot.services.issuer.awg_cli", cli),
        ):
            conf = await issue_slot(session, self.config, USER_ID)
        ip = cli.add_peer.call_args[0][2]
        self.assertEqual(ip, "10.9.9.9")
        self.assertNotIn(ip, {"10.9.9.1", "10.9.9.2", "10.9.9.3", "10.9.9.4", "10.9.9.5", "10.9.9.6"})
        self.assertEqual(cli.add_peer.call_args[0][1], PUB_NEW)
        self.assertIn("PrivateKey = new-priv", conf)
        self.assertNotIn("vpn://", conf)
        self.assertEqual(session.added[0].client_ip, "10.9.9.9")

    async def test_reissue_new_keys_same_ip_when_free(self) -> None:
        from bot.services.issuer import reissue_peer

        old = FakePeer()
        session = DummySession()
        user = SimpleNamespace(status="approved", telegram_id=USER_ID)

        async def list_peers(_session, _tid):
            return [old] if old.is_active else []

        async def peer_count(_session, _tid):
            return 1 if old.is_active else 0

        async def db_ips(_session):
            return {old.client_ip} if old.is_active else set()

        cli = self._cli(show="")
        with (
            patch("bot.services.issuer._user_for_update", AsyncMock(return_value=user)),
            patch("bot.services.issuer.list_active_peers", side_effect=list_peers),
            patch("bot.services.issuer.active_peer_count", side_effect=peer_count),
            patch("bot.services.issuer.active_client_ips", side_effect=db_ips),
            patch("bot.services.issuer.awg_cli", cli),
        ):
            conf = await reissue_peer(session, self.config, USER_ID)

        self.assertFalse(old.is_active)
        self.assertEqual(old.conf_text, "")
        self.assertEqual(old.client_private_key, "")
        self.assertIsNone(old.preshared_key)
        self.assertEqual(old.client_public_key, PUB_OLD)
        new = session.added[0]
        self.assertEqual(new.client_public_key, PUB_NEW)
        self.assertNotEqual(new.client_private_key, "old-priv")
        self.assertEqual(new.client_ip, "10.9.9.7")
        self.assertIn("PrivateKey = new-priv", conf)
        cli.remove_peer.assert_called()
        self.assertEqual(cli.remove_peer.call_args[0][1], PUB_OLD)
        self.assertEqual(cli.add_peer.call_args[0][1], PUB_NEW)
        self.assertEqual(cli.add_peer.call_args[0][2], "10.9.9.7")

    async def test_reissue_does_not_reuse_still_live_ip(self) -> None:
        from bot.services.issuer import reissue_peer

        old = FakePeer(ip="10.9.9.7")
        session = DummySession()
        user = SimpleNamespace(status="approved", telegram_id=USER_ID)

        async def list_peers(_session, _tid):
            return [old] if old.is_active else []

        async def peer_count(_session, _tid):
            return 1 if old.is_active else 0

        async def db_ips(_session):
            return {old.client_ip} if old.is_active else set()

        cli = self._cli(show="allowed ips: 10.9.9.7/32")
        with (
            patch("bot.services.issuer._user_for_update", AsyncMock(return_value=user)),
            patch("bot.services.issuer.list_active_peers", side_effect=list_peers),
            patch("bot.services.issuer.active_peer_count", side_effect=peer_count),
            patch("bot.services.issuer.active_client_ips", side_effect=db_ips),
            patch("bot.services.issuer.awg_cli", cli),
        ):
            await reissue_peer(session, self.config, USER_ID)

        self.assertEqual(cli.add_peer.call_args[0][2], "10.9.9.8")
        self.assertNotEqual(session.added[0].client_public_key, PUB_OLD)

    async def test_revoke_wipes_secrets_then_other_user_can_take_ip(self) -> None:
        from bot.services.issuer import issue_slot, revoke_user

        old = FakePeer(telegram_id=USER_ID, ip="10.9.9.7")
        session = DummySession()
        approved = SimpleNamespace(status="approved", telegram_id=8)

        async def list_peers(_session, tid):
            if int(tid) == USER_ID and old.is_active:
                return [old]
            return []

        async def peer_count(_session, tid):
            if int(tid) == USER_ID and old.is_active:
                return 1
            return 0

        async def db_ips(_session):
            return {old.client_ip} if old.is_active else set()

        cli = self._cli(show="", pub=PUB_OTHER, genkey="other-priv")
        with (
            patch("bot.services.issuer._user_for_update", AsyncMock(return_value=approved)),
            patch("bot.services.issuer.list_active_peers", side_effect=list_peers),
            patch("bot.services.issuer.active_peer_count", side_effect=peer_count),
            patch("bot.services.issuer.active_client_ips", side_effect=db_ips),
            patch("bot.services.issuer.awg_cli", cli),
        ):
            removed = await revoke_user(session, self.config, USER_ID)
            self.assertEqual(removed, 1)
            self.assertEqual(old.conf_text, "")
            self.assertEqual(old.client_private_key, "")
            self.assertIsNone(old.preshared_key)
            conf = await issue_slot(session, self.config, 8)

        self.assertEqual(cli.add_peer.call_args[0][2], "10.9.9.7")
        self.assertEqual(session.added[0].telegram_id, 8)
        self.assertEqual(session.added[0].client_public_key, PUB_OTHER)
        self.assertIn("PrivateKey = other-priv", conf)

    async def test_preferred_installer_ip_is_rejected(self) -> None:
        from bot.services.issuer import _allocate_ip

        session = DummySession()
        cli = self._cli(show="")
        with (
            patch("bot.services.issuer.active_client_ips", AsyncMock(return_value=set())),
            patch("bot.services.issuer.awg_cli", cli),
        ):
            ip = await _allocate_ip(session, self.config, preferred_ip="10.9.9.2")
        self.assertEqual(ip, "10.9.9.7")


if __name__ == "__main__":
    unittest.main()
