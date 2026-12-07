from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))


class FrontendInvariantTests(unittest.TestCase):
    def test_pocket_pass_no_slots_or_tg_id(self) -> None:
        js = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
        api_js = (ROOT / "frontend" / "api.js").read_text(encoding="utf-8")
        html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
        combined = js + api_js + html
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("innerHTML", api_js)
        self.assertNotIn("tg_id", js)
        self.assertNotIn("tg_id", html)
        self.assertNotIn("urlParams", js)
        self.assertNotIn("initDataUnsafe", js)
        self.assertNotIn("create-key", combined)
        self.assertNotIn("2 из 3", combined)
        self.assertNotIn(".slots", css)
        self.assertNotIn("slot-grid", combined)
        self.assertNotIn("operator-deck", combined)
        self.assertIn("одно устройство", js)
        self.assertIn("native .conf", js)
        self.assertIn("Chart", js)
        self.assertIn("vpnMiniAppApi", js)
        self.assertIn("X-Telegram-Init-Data", api_js)
        self.assertTrue((ROOT / "frontend" / "vendor" / "qrcode.min.js").is_file())
        self.assertTrue((ROOT / "frontend" / "vendor" / "chart.umd.min.js").is_file())


class StaticMiniAppTests(unittest.TestCase):
    def test_index_served_without_lookup(self) -> None:
        main = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn("docs_url=None", main)
        self.assertIn("redoc_url=None", main)
        self.assertIn("openapi_url=None", main)
        self.assertIn("FileResponse", main)
        self.assertIn("/assets", main)
        self.assertIn("invalid request", main)
        self.assertNotIn("/api/create-key", main)
        self.assertNotIn("0.0.0.0", main)

    def test_root_serves_pocket_pass_html(self) -> None:
        import os

        os.environ.setdefault("BOT_TOKEN", "test-bot-token")
        os.environ.setdefault("ADMIN_TELEGRAM_ID", "42")
        os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        os.environ.setdefault("AWG_ENDPOINT", "203.0.113.1:39743")
        os.environ.setdefault("APP_URL", "https://mini.example")
        from bot.config import reset_config

        reset_config()
        from fastapi.testclient import TestClient

        from app.main import app

        try:
            client = TestClient(app, lifespan="off", raise_server_exceptions=False)
        except TypeError:
            client = TestClient(app, raise_server_exceptions=False)
        res = client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/html", res.headers.get("content-type", ""))
        self.assertIn("AmneziaWG", res.text)
        self.assertNotIn("tg_id", res.text)
        self.assertNotIn("innerHTML", res.text)
        self.assertEqual(client.get("/docs").status_code, 404)
        js = client.get("/assets/app.js")
        self.assertEqual(js.status_code, 200)
        self.assertNotIn("innerHTML", js.text)
        self.assertNotIn("tg_id", js.text)


if __name__ == "__main__":
    unittest.main()
