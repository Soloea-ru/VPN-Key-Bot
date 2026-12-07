# VPN-Key-Bot

Telegram Mini App с allowlist: выдаёт **один** пир AmneziaWG на пользователя. HTTP-выпуск без HMAC (`POST /api/create-key`, lookup по `telegram_id`) **удалён**.

- [Что это](#что-это)
- [Безопасность](#безопасность)
- [API Mini App](#api-mini-app)
- [Запуск](#запуск)
- [Переменные окружения](#переменные-окружения)
- [Обёртка awg (вариант B)](#обёртка-awg-вариант-b)
- [Что остаётся оператору](#что-остаётся-оператору)

## Что это

| Компонент | Роль |
| --------- | ---- |
| `frontend/` | Mini App «Карманный пропуск»: экраны, QR `.conf`, Chart.js; `api.js` — HMAC-клиент |
| `backend/` | FastAPI Mini App API + сборщик `awg show transfer` |
| `bot/` | aiogram: `/start`, MenuButton WebApp, пуш |
| `scripts/awg-peer.sh` | argv-обёртка `awg` (`shell=False`, без `showconf`) |
| `postgres` | пользователи, заявки, один пир, сэмплы трафика; порт 5432 на хост не публикуется |

Один пользователь — одно устройство (один ключ, `10.9.9.x` начиная с `.7`). Пиры installer `.2`–`.6` не трогаем.

## Безопасность

Compose — **вариант B**: non-root `USER 10001`, без `privileged`, без `network_mode: host`, без `cap_add: NET_ADMIN`, без bind всего `awg0.conf`.

- `ADMIN_TELEGRAM_ID` обязателен и разбирается как `int` при старте. Нет `/promote`, нет админа по `@username`.
- Личность Mini App — только HMAC-SHA256 `initData` (`secret = HMAC("WebAppData", BOT_TOKEN)`, `hmac.compare_digest`). Просроченный `auth_date` → 401. Query `tg_id` и fallback id `1` не читаются.
- SQLAlchemy `echo=False`. Только параметризованный ORM. В логах нет `PrivateKey`, `PresharedKey`, `HeaderProtectionKey`, `I1`, `BOT_TOKEN`, `DATABASE_URL`, сырого `initData`.
- Ошибки API: глухой `{"detail":"internal error"}`, не `str(e)`. `docs_url=None`, `redoc_url=None`, `openapi_url=None`.
- CORS = `APP_URL`, не `*`. Uvicorn `127.0.0.1:8000`. Порты `5432` и `8000` на WAN не публикуются.
- Issuer — единственная функция, которая возвращает conf. Один asyncio lock вокруг allocate-IP + `awg set`. Повторный выпуск при живом пире — отказ. Перевыпуск снимает старый пир.
- `awg` только через `scripts/awg-peer.sh` и `subprocess.run(..., shell=False)`.

Админ один раз жмёт `/start`, чтобы ЛС доходили. Числовой id — из `.env`, не из git.

## API Mini App

Все маршруты `/api/*` — после HMAC. Заголовок `X-Telegram-Init-Data`.

| Метод | Путь | Кто | Назначение |
| ----- | ---- | --- | ---------- |
| GET | `/api/me` | любой валидный initData | status; pending при первом заходе |
| GET | `/api/devices` | approved / admin | свой пир (0 или 1) |
| POST | `/api/devices` | approved / admin | выпустить, если активного ещё нет |
| GET | `/api/devices/conf` | владелец | текст `.conf` |
| POST | `/api/devices/reissue` | владелец | перевыпуск единственного пира |
| POST | `/api/devices/revoke` | владелец | снять пир |
| GET | `/api/admin/pending` | admin | заявки |
| POST | `/api/admin/approve` | admin | тело `{ "telegram_id": <цель> }` |
| POST | `/api/admin/deny` | admin | цель — int id |
| POST | `/api/admin/revoke` | admin | снять пир цели |
| GET | `/api/admin/users` | admin | счётчики |
| GET | `/api/admin/traffic` | admin | дельты rx/tx за 24 ч |
| GET | `/health` | — | без секретов, loopback |

Нет маршрутов: `create-key`, `user/{telegram_id}`, `key-status/{telegram_id}`, `available-ports`.

Клиент Mini App: `frontend/api.js` (`Telegram.WebApp.initData`) + экраны `frontend/app.js`.

GET `/` — HTML Mini App. GET `/health` — `{status: ok}`. Статика `/assets/*`.

## Экраны Mini App

Визуал только **Карманный пропуск**. Один пир на пользователя. Не «Пульт оператора», не «Сетка слотов».

| Экран | Кто | Что |
| ----- | --- | --- |
| Pending | заявка | штамп «Заявка отправлена»; без кнопки выпуска ключа |
| Denied / revoked | отказ | короткий штамп; повтор после кулдауна 24 ч |
| Заявки | админ | одна карточка; «Одобрить доступ» / «Отклонить» |
| Ваш пропуск | approved / админ | QR native `.conf`, скачать файл, перевыпуск, отзыв |
| Использование | только админ | KPI и Chart.js за 24 ч; квот нет |

QR рисуется из той же строки `.conf`, что и файл. Не `vpn://`. Импорт: iOS — Add a tunnel → Create from QR code; Android — Scan QR code / Import from file. Приложение AmneziaWG (`org.amnezia.awg`).

Личность только HMAC `initData`. Query `tg_id` и fallback id `1` не читаются. DOM — `textContent`, не `innerHTML`. `auth_date` старше `INITDATA_MAX_AGE_SECONDS` (86400) → 401.

## Запуск

```bash
cp .env.example .env
# заполните BOT_TOKEN, ADMIN_TELEGRAM_ID, POSTGRES_PASSWORD, DATABASE_URL, AWG_ENDPOINT, APP_URL
docker compose up --build -d
docker compose logs -f bot backend
```

Проверка, что секреты не зашиты в render Compose:

```bash
docker compose config | grep -E 'vpn_pass|5432:5432|8000:8000|NET_ADMIN|network_mode: host' && echo FAIL || echo OK
```

Локальные инварианты:

```bash
python -m unittest discover -s tests -v
```

## Переменные окружения

См. `.env.example` (только плейсхолдеры). `AWG_MAX_DEVICES=1`. `AWG_OBFUSCATION_FILE` — drop-in с `I1` и `HeaderProtectionKey` с живого сервера, без `PrivateKey`. Не коммитьте `.env`.

Клиентский `.conf` — compact native AmneziaWG 3.1: `Jc`/`S`/`H` с `awg show` (дефолты инвентаря, если show недоступен), пустые `I2`–`I5` не эмитим, `AllowedIPs` без `::/0`.

Если этот стек **когда-либо** крутился на публичном VPS со старым Compose (`vpn_pass`, `:5432`, `:8000`) — смените пароль Postgres и любые выпущенные UUID VLESS.

## Обёртка awg (вариант B)

На VPS (не этим PR):

1. Скопировать `scripts/awg-peer.sh` в `/usr/local/bin/awg-peer.sh` (`root:root`, `0755`).
2. Подключить `scripts/sudoers.bot-awg` через `visudo`: только `NOPASSWD` на этот путь.
3. Обфускацию `I1` / `HeaderProtectionKey` положить в drop-in (`AWG_OBFUSCATION_FILE`), **не** читать серверный `PrivateKey`.

Команды: `add` `remove` `save` `show` `show-transfer` `show-handshakes` `genkey` `pubkey` `genpsk`. `showconf` отвергается.

Подсеть клиентов: `10.9.9.7–254` (`.1` сервер, `.2`–`.6` installer).

Сборщик раз в `TRAFFIC_INTERVAL_SECONDS` пишет абсолютные rx/tx в `traffic_samples`. Для графиков — дельта; если счётчик уменьшился (рестарт `awg0`) — дельта 0. Пиры installer без строки бота помечаются как `operator`.

## Что остаётся оператору

Этот репозиторий **не** меняет живой VPS и **не** ходит в BotFather.

- **Файрвол:** с WAN только SSH с IP админа и UDP **39743**. Закрыть 5432, 8000, панель 3X-UI. То же на IPv6.
- **BotFather:** `/setjoingroups` off; Menu Button → `APP_URL`.
- **Текст пользователю:** один конфиг = одно устройство; revoke убивает пир на `awg0`, облако Telegram файл не стирает.
- **Связка контейнер → хостовый `awg0`:** обёртка + sudoers на хосте.

## Лицензия

MIT. Автор @soloea
