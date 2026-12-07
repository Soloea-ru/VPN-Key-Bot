# ""
# main.py - API сервер для VPN Telegram Mini App

# Что делает этот файл:
# 1. Запускает FastAPI веб-сервер
# 2. Обрабатывает запросы от фронтенда (Mini App)
# 3. Создает VPN ключи через 3X-UI
# 4. Возвращает информацию о пользователях и ключах

# Эндпоинты (URL):
# - GET  /                           - Проверка работы API
# - GET  /api/user/{telegram_id}     - Информация о пользователе
# - POST /api/create-key             - Создать новый VPN ключ
# - GET  /api/available-ports        - Список свободных портов
# - GET  /api/port-status            - Статистика по портам
# - GET  /api/key-status/{telegram_id} - Статус ключей пользователя
# """

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
import hmac

from app.database import(
    init_db, get_or_create_user, get_user_keys, create_vpn_key_record, get_used_ports, get_available_port
)
from app.xui_api import XUIApi
from app.config import Config

app = FastAPI(
    title="VPN Bot API",
    description="API для управления VPN ключами через Telegram Mini App",
    version="1.0.0"
)

# CORS is not "*". The Mini App path is unauthenticated and should not be
# reachable from arbitrary browsers. Empty APP_URL means no browser origins.
_cors_origins = [Config.APP_URL] if Config.APP_URL else []
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


def _bearer_matches(presented: str, expected: str) -> bool:
    if not presented or not expected:
        return False
    if len(presented) != len(expected):
        return False
    return hmac.compare_digest(presented, expected)


async def require_api_auth(authorization: Optional[str] = Header(None)):
    """Fail closed: no token configured means the API does not mint or list keys."""
    expected = Config.API_AUTH_TOKEN
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="API disabled until API_AUTH_TOKEN is set",
        )
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Unauthorized")
    presented = authorization[len("Bearer "):].strip()
    if not _bearer_matches(presented, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")

# Создаем экземпляр для работы с 3X-UI
xui_api=XUIApi()

# ===== Модели для Запросов/ответов =====

class KeyRequest(BaseModel):
    """Запрос на создание ключа"""
    telegram_id: int
    days: int = 30
    traffic_gb: float = 100.0

class KeyResponce(BaseModel):
    """Ответ при создании ключа"""
    success: bool
    message: str
    connection_string: Optional[str] = None
    port: Optional[int] = int
    expires_at: Optional[datetime] = None

# Запуск при старте

@app.on_event("startup")
async def startup_event():
    if not Config.DATABASE_URL:
        raise RuntimeError("DATABASE_URL is required")
    await init_db()

# ===== ЭНДПОИНТЫ API =====

@app.get("/")
async def root():
    """Liveness only — no port map, no secrets."""
    return {"status": "ok"}

@app.get("/api/user/{telegram_id}")
async def get_user_info(telegram_id: int, _: None = Depends(require_api_auth)):
    """Получить информацию о пользователе и его ключах"""
    user = await get_or_create_user(telegram_id)
    keys = await get_user_keys(telegram_id)

    return {
        "user": {
            "telegram id": user.telegram_id,
            "username": user.username,
            "created_at": user.created_at
        },
        "active_keys": len([k for k in keys if k.is_active]),
        "keys": [
            {
                "port": k.port,
                "expires_at": k.expires_at,
                "traffic_limit_gb": k.traffic_limit_gb,
                "is_active": k.is_active
            }
            for k in keys
        ]
    }


@app.post("/api/create-key", response_model=KeyResponce)
async def create_key(request: KeyRequest, _: None = Depends(require_api_auth)):
    """Создать новый VPN ключ"""
    try:
        available_port = await get_available_port()

        if not available_port:
            raise HTTPException(
                status_code=400,
                detail=f"Нет свободных портов в диапазоне {Config.MIN_PORT}-{Config.MAX_PORT}"
            )
        
        # Создаем email для клиента
        email = f"user_{request.telegram_id}_{int(datetime.now().timestamp())}"

        # Создаем клиента в 3X-UI
        result = await xui_api.create_client(
            port=available_port,
            email=email,
            traffic_limit_gb=request.traffic_gb,
            expiry_days=request.days
        )

        if not result:
            raise HTTPException(status_code=500, detail="Ошибка создания ключа в 3X-UI")
        
        # Формируем VLESS ссылку
        server_address = Config.XUI_URL.replace('http://', '').replace('https://', '').split(':')[0]

        connection_string = (
            f"vless://{result['uuid']}@{server_address}:{available_port}"
            f"?flow=xtls-rprx-vision&encryption=none&security=reality"
            f"&sni=www.amazon.com&fp=chrome&type=tcp"
            f"#VPN_KEY_{available_port}"
        )

        # Сохраняем в базу данных
        vpn_key = await create_vpn_key_record(
            telegram_id=request.telegram_id,
            port=available_port,
            email=email,
            uuid=result['uuid'],
            days=request.days,
            traffic_limit_gb=request.traffic_gb,
            connection_string=connection_string
        )

        return KeyResponce(
            success=True,
            message=f"VPN ключ создан на порту {available_port}",
            connection_string=connection_string,
            port=available_port,
            expires_at=vpn_key.expires_at
        )
    
    except HTTPException:
        raise

    except Exception:
        raise HTTPException(status_code=500, detail="Key creation failed")
    
@app.get("/api/available-ports")
async def get_available_ports_list(_: None = Depends(require_api_auth)):
    """Получить список первых 20 свободных портов"""
    used_ports = await get_used_ports()
    used_set = set(used_ports)
    
    available = []
    for port in range(Config.MIN_PORT, Config.MAX_PORT + 1):
        if Config.is_port_allowed(port) and port not in used_set:
            available.append(port)
            if len(available) >= 20:
                break
    
    total_allowed = len([p for p in range(Config.MIN_PORT, Config.MAX_PORT + 1) if Config.is_port_allowed(p)])
    total_available = total_allowed - len([p for p in used_set if Config.is_port_allowed(p)])
    
    return {
        "min_port": Config.MIN_PORT,
        "max_port": Config.MAX_PORT,
        "excluded_ports": list(Config.EXCLUDED_PORTS),
        "total_allowed_ports": total_allowed,
        "total_available": total_available,
        "available_ports": available
    }

@app.get("/api/port-status")
async def get_port_status(_: None = Depends(require_api_auth)):
    """Статистика использования портов (с учётом исключённых)"""
    used_ports = await get_used_ports()
    used_set = set(used_ports)
    
    total_allowed = 0
    used_allowed = 0
    
    for port in range(Config.MIN_PORT, Config.MAX_PORT + 1):
        if Config.is_port_allowed(port):
            total_allowed += 1
            if port in used_set:
                used_allowed += 1
    
    return {
        "port_range": f"{Config.MIN_PORT}-{Config.MAX_PORT} (excluding 1-22, 443)",
        "excluded_ports": list(Config.EXCLUDED_PORTS),
        "total_allowed_ports": total_allowed,
        "used_ports": used_allowed,
        "available_ports": total_allowed - used_allowed,
        "usage_percentage": round((used_allowed / total_allowed) * 100, 2) if total_allowed > 0 else 0
    }


@app.get("/api/key-status/{telegram_id}")
async def check_key_status(telegram_id: int, _: None = Depends(require_api_auth)):
    """Проверить статус ключей пользователя"""
    keys = await get_user_keys(telegram_id)

    return {
        "has_active_keys": any(k.is_active for k in keys),
        "keys": [
            {
            "port": k.port,
            "espires_in_days": (k.expires_at - datetime.now()).days if k.is_active else 0,
            "is_active": k.is_active
            }
            for k in keys
        ]
    }

# ===== ЗАПУСК (для отладки) =====

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000, reload=True)