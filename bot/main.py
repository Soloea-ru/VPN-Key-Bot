from __future__ import annotations

import asyncio
import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import MenuButtonWebApp, WebAppInfo

from bot.config import AppConfig, load_config
from bot.db import configure_engine, init_db, open_access_request, save_admin_message_id, session_factory
from bot.handlers import admin, start, user
from bot.keyboards import request_keyboard
from bot.middlewares.access import AccessMiddleware
from bot.services.rate_limit import RateLimiter
from bot.services.redact import install_redacting_filter

log = logging.getLogger(__name__)


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path.rstrip("/") != "/health":
            self.send_response(404)
            self.end_headers()
            return
        body = b'{"status":"ok"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return


def start_health_server(host: str, port: int) -> ThreadingHTTPServer:
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError("health server must bind loopback")
    server = ThreadingHTTPServer((host, port), _HealthHandler)
    thread = Thread(target=server.serve_forever, name="health", daemon=True)
    thread.start()
    return server


async def admin_sender_loop(bot: Bot, limiter: RateLimiter, config: AppConfig) -> None:
    while True:
        chat_id, text, request_telegram_id = await limiter.admin_queue.get()
        try:
            markup = (
                request_keyboard(int(request_telegram_id))
                if request_telegram_id is not None
                else None
            )
            sent = await bot.send_message(chat_id, text, reply_markup=markup)
            if request_telegram_id is not None:
                factory = session_factory()
                async with factory() as session:
                    open_req = await open_access_request(session, int(request_telegram_id))
                    if open_req is not None:
                        await save_admin_message_id(session, open_req.id, sent.message_id)
                        await session.commit()
        except Exception:
            log.warning("admin notify failed")
        await asyncio.sleep(config.admin_message_interval)


async def run(config: AppConfig) -> None:
    os.umask(0o077)
    install_redacting_filter()
    configure_engine(config.database_url)
    await init_db()

    start_health_server(config.health_host, config.health_port)

    limiter = RateLimiter(
        new_requests_per_hour=config.new_requests_per_hour,
        denied_cooldown_hours=config.denied_cooldown_hours,
        reissue_cooldown_seconds=config.reissue_cooldown_seconds,
        admin_interval=config.admin_message_interval,
    )
    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=None),
    )
    if config.app_url:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="Открыть",
                web_app=WebAppInfo(url=config.app_url),
            )
        )
    dp = Dispatcher()
    dp["config"] = config
    dp["limiter"] = limiter
    dp.update.outer_middleware(AccessMiddleware(config))
    dp.include_router(start.router)
    dp.include_router(admin.router)
    dp.include_router(user.router)

    sender = asyncio.create_task(admin_sender_loop(bot, limiter, config))
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        sender.cancel()
        await bot.session.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    install_redacting_filter()
    config = load_config()
    asyncio.run(run(config))


if __name__ == "__main__":
    main()
