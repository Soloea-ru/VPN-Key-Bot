# VPN Telegram Bot with 3X-UI

Telegram бот с Mini App для управления VPN ключами через панель 3X-UI.
Поддерживает порты **10-2000**, протокол **Vless + Reality**, базу данных **PostgreSQL**.

- [Компоненты](#компоненты)
- [Технологии](#технологии)
- [Установка](#установка)
- [Настройка](#настройка)
- [Запуск](#запуск)
- [API Endpoints](#api-endpoints)
- [Переменные окружения](#переменные-окружения)
- [Структура проекта](#структура-проекта)
- [Лицензия](#лицензия)

## Компоненты:
- **Telegram Bot** - открывает Mini App, обрабатывает команды
- **Fast API Backend** - REST API для управления ключами
- **PostgreSQL** - хранение пользователей и ключей
- **3X-UI** - управление VLESS + Reality подключениями

---

## Технологии

| Компонент | Технология | Версия |
| --------- | ---------- | ------ |
| Backend | FastAPI | 0.136.3 |
| Bot | Aiogram | 3.28.2 |
| Database | PostgreSQL | 15 |
| ORM | SQLAlchemy | 2.0.50 |
| HTTP Client | httpx | 0.28.1 |
| Container | Docker | 24+ |
| | | |

---

## Установка 

### 1. Клонирование репозитория

```bash

git clone http://github.com/
cd vpn-telegram-bot

```

### 2. Настройка переменных окружения

Скопируйте пример конфигурации

```bash

cp .env.example .env

```

Отредактируйте **.env** (см.раздел Переменные окружения)

### 3. Запуск через Docker

```bash

docker-compose up --build -d

```

### 4. Проверка работы

```bash

# Проверить статус контейнеров
docker-compose ps

# Посмотреть логи
docker-compose logs -f

# API доступно по адресу
curl http://localhost:8000/

```

## Настройка

### 3X-UI Panel

1. Установите 3X-UI на сервер
2. Создайте API токен: **Settings** -> **Security** -> **API Token**
3. Убедитесь, что порты 10-2000 открыты

### Telegram Bot

1. Создайте бота у @BotFather
2. Получите **BOT_TOKEN**
3. Настройте WebApp URL: /setdomain -> https://your-domain.com

## Запуск 

### Локальная разработка (без Docker)

```bash

# Создать виртуальное окружение
python -m venv venv
source venv/bin/activate # Linux/Mac
venv\Scripts\activate    # Windows

# Установить зависимости
pip install -r backend/requirements.txt
pip install -r bot/requtirements.txt

# Запустить бэкенд
cd backend
uvicorn app.main:app --reload --port 8000

# Запустить бота (в другом треминале)
cd bot
python bot.py

```

### Production (Docker)

```bash

# Собрать и запустить
docker-compose up --build -d

# Остановить
docker-compose down

# Перезапустить
docker-compose restart

# Просмотр логов
docker-compose logs -f backend
docker-compose logs -f bot

```

## API Endpoints

| Метод | Enpoint | Описание |
| ----- | ------- | -------- |
| GET | / | Проверка работы API |
| GET | /api/user/{telegram_id} | Информация о пользователе |
| GET | /api/create-key | Создать VPN ключ |
| GET | /api/available-ports | Список свободных портов |
| GET | /api/port-status | Статистика портов |
| GET | /api/key-status/{telegram_id} | Статус ключей |

### Пример запроса на создание ключа

```bash

curl -X POST http://localhost:8000/api/create-key \
    - H "Content-Type: application/json" \
    -d '{"telegram_id": 123456789, "days": 30, "traffic_gb": 100}'

```

### Пример ответа

```json

{
    "success": true,
    "message": "VPN ключ создан на порту 443",
    "connection_string": "vless://uuid@server.com:443?...",
    "port": 443,
    "expires_at": "2025-01-15T12:00:00"
}

```

## Переменные окружения

## Структура проекта

```

vpn-telegram-bot/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py          # FastAPI endpoints
│   │   ├── models.py        # SQLAlchemy models
│   │   ├── database.py      # Database operations
│   │   ├── xui_api.py       # 3X-UI API client
│   │   └── config.py        # Configuration
│   ├── Dockerfile
│   └── requirements.txt
├── bot/
│   ├── bot.py               # Telegram bot
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── index.html           # Mini App
│   ├── style.css            # Styles
│   └── app.js               # Frontend logic
├── docker-compose.yml
├── .env
├── .gitignore
└── README.md

```

## Лицензия

MIT License

## Автор

@soloea

```

## Создаем `.env.example` (шаблон без секретов)

### Файл: `C:\vpn-bot\.env.example`

```env
# Database
DATABASE_URL=postgresql+asyncpg://vpn_user:vpn_pass@postgres:5432/vpn_db

# 3X-UI Panel
XUI_URL=http://your-server-ip:54321
XUI_API_TOKEN=your_api_token_here
XUI_USERNAME=admin
XUI_PASSWORD=your_password

# Telegram Bot
BOT_TOKEN=your_bot_token_from_botfather

# App URL
APP_URL=http://localhost:8000

# Port Range
MIN_PORT=10
MAX_PORT=2000

```