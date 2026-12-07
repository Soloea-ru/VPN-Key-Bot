"""Mini App API. HMAC initData обязателен. Публичный mint ключей и lookup-by-id удалены."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.collector import collector_loop
from app.routes_admin import router as admin_router
from app.routes_user import router as user_router
from bot.config import get_config
from bot.db import configure_engine, init_db
from bot.services.redact import install_redacting_filter

log = logging.getLogger(__name__)


def frontend_dir() -> Path:
    here = Path(__file__).resolve()
    for path in (here.parents[1] / "frontend", here.parents[2] / "frontend"):
        if (path / "index.html").is_file():
            return path
    return here.parents[2] / "frontend"


def _cors_origins() -> list[str]:
    origin = os.environ.get("APP_URL", "").strip().rstrip("/")
    if not origin or origin == "*":
        return []
    return [origin]


@asynccontextmanager
async def lifespan(app: FastAPI):
    install_redacting_filter()
    config = get_config()
    configure_engine(config.database_url)
    await init_db()
    task = asyncio.create_task(collector_loop(config), name="awg-traffic-collector")
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


def create_app() -> FastAPI:
    install_redacting_filter()
    application = FastAPI(
        title="VPN Mini App API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-Telegram-Init-Data"],
    )
    application.include_router(user_router)
    application.include_router(admin_router)

    @application.exception_handler(Exception)
    async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
        if isinstance(exc, HTTPException):
            return await http_exception_handler(request, exc)
        log.exception("unhandled error")
        return JSONResponse(status_code=500, content={"detail": "internal error"})

    @application.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": "invalid request"})

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    static = frontend_dir()

    @application.get("/")
    async def index() -> FileResponse:
        return FileResponse(static / "index.html")

    if static.is_dir():
        application.mount("/assets", StaticFiles(directory=static), name="assets")

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
