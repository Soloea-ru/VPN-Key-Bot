from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

TOKEN = "test-bot-token"
ADMIN_ID = 42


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
    os.environ["AWG_ENDPOINT"] = "203.0.113.1:39743"
    os.environ["APP_URL"] = "https://mini.example"


class VerifyInitDataTests(unittest.TestCase):
    def test_accepts_valid_and_rejects_bad(self) -> None:
        from app.auth import AuthError, verify_init_data

        now = 1_700_000_000
        payload = verify_init_data(
            _init_data(99, auth_date=now), TOKEN, max_age=86400, now=now
        )
        self.assertEqual(payload["telegram_id"], 99)
        with self.assertRaises(AuthError):
            verify_init_data("", TOKEN, max_age=86400, now=now)
        with self.assertRaises(AuthError):
            verify_init_data(_init_data(99, auth_date=now) + "x", TOKEN, max_age=86400, now=now)
        with self.assertRaises(AuthError):
            verify_init_data(_init_data(99, auth_date=now - 10_000), TOKEN, max_age=60, now=now)


class MiniAppApiTests(unittest.TestCase):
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

    def test_docs_disabled_and_health_ok(self) -> None:
        self.assertIsNone(self.app.docs_url)
        self.assertIsNone(self.app.redoc_url)
        self.assertIsNone(self.app.openapi_url)
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/docs").status_code, 404)
        self.assertEqual(self.client.get("/openapi.json").status_code, 404)
        self.assertNotIn("admin-dashboard", self.client.get("/").text)

    def test_missing_initdata_is_401(self) -> None:
        response = self.client.get("/api/me")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "unauthorized"})

    def test_query_tg_id_does_not_authenticate(self) -> None:
        response = self.client.get("/api/me?tg_id=1")
        self.assertEqual(response.status_code, 401)
        response = self.client.get("/api/devices?tg_id=1")
        self.assertEqual(response.status_code, 401)

    def test_bad_hash_is_401(self) -> None:
        headers = {"X-Telegram-Init-Data": _init_data(7) + "00"}
        response = self.client.get("/api/me", headers=headers)
        self.assertEqual(response.status_code, 401)

    def test_create_key_gone(self) -> None:
        response = self.client.post("/api/create-key", json={"telegram_id": 1})
        self.assertEqual(response.status_code, 404)

    def test_lookup_by_id_gone(self) -> None:
        response = self.client.get("/api/user/1")
        self.assertEqual(response.status_code, 404)

    def test_generic_500_hides_exception(self) -> None:
        from contextlib import asynccontextmanager
        from unittest.mock import patch

        from app.auth import VerifiedUser, current_user

        def fake_user() -> VerifiedUser:
            return VerifiedUser(
                telegram_id=7, username="ann", first_name="Ann", is_admin=False
            )

        @asynccontextmanager
        async def boom():
            raise RuntimeError("SQLSTATE 28P01 password for vpn_user")
            yield

        self.app.dependency_overrides.clear()
        self.app.dependency_overrides[current_user] = fake_user
        try:
            with patch("app.routes_user.db_session", boom):
                headers = {"X-Telegram-Init-Data": _init_data(7)}
                response = self.client.get("/api/me", headers=headers)
            self.assertEqual(response.status_code, 500)
            body = response.text
            self.assertIn("internal error", body)
            self.assertNotIn("SQLSTATE", body)
            self.assertNotIn("vpn_user", body)
            self.assertNotIn("password", body)
        finally:
            self.app.dependency_overrides.clear()

    def test_non_admin_traffic_403(self) -> None:
        headers = {"X-Telegram-Init-Data": _init_data(7)}
        response = self.client.get("/api/admin/traffic", headers=headers)
        self.assertEqual(response.status_code, 403)

    def test_cors_not_star(self) -> None:
        from app.main import _cors_origins

        os.environ["APP_URL"] = "*"
        self.assertEqual(_cors_origins(), [])
        os.environ["APP_URL"] = "https://mini.example"
        self.assertEqual(_cors_origins(), ["https://mini.example"])


if __name__ == "__main__":
    unittest.main()
