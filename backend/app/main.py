"""Админский дашборд-заглушка. Нет выпуска ключей и нет lookup-by-id."""

from fastapi import FastAPI

app = FastAPI(
    title="VPN admin dashboard",
    description="Только health. Выпуск ключей — в Telegram-боте, не здесь.",
    version="0.2.0",
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/")
async def root() -> dict[str, str]:
    return {"status": "ok", "service": "admin-dashboard"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
