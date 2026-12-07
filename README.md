# VPN-Key-Bot

Telegram Mini App с allowlist: выдаёт **один** пир AmneziaWG на пользователя. Живой `awg0` **не** переустанавливать: `scripts/bootstrap-awg.sh` **не запускать**. HTTP-выпуск без HMAC (`POST /api/create-key`, lookup по `telegram_id`) **удалён**.

- [Что это](#что-это)
- [Безопасность](#безопасность)
- [API Mini App](#api-mini-app)
- [Деплой на VPS](#деплой-на-vps)
- [Автостарт после reboot](#автостарт-после-reboot)
- [Обёртка awg (вариант B)](#обёртка-awg-вариант-b)
- [BotFather](#botfather)
- [Переменные окружения](#переменные-окружения)
- [Что остаётся оператору](#что-остаётся-оператору)

## Что это

| Компонент | Роль |
| --------- | ---- |
| `frontend/` | Mini App «Карманный пропуск»: экраны, QR `.conf`, Chart.js; `api.js` — HMAC-клиент |
| `backend/` | FastAPI Mini App API + сборщик `awg show transfer` |
| `bot/` | aiogram: `/start`, MenuButton WebApp, пуш |
| `caddy` | HTTPS **443** → backend, Let's Encrypt по `APP_HOST` |
| `scripts/awg-peer.sh` | argv-обёртка `awg` (`shell=False`, без `showconf`) |
| `postgres` | пользователи, заявки, один пир, сэмплы трафика; **5432 на хост не публикуется** |
| `deploy/vpn-key-bot.service` | `docker compose up -d` после reboot, `After=awg-quick@awg0` |

Стек: **bot + Postgres + FastAPI Mini App за Caddy :443**. Один пользователь — одно устройство (`10.9.9.x` с `.7`). Пиры installer `.2`–`.6` не трогаем.

## Безопасность

Compose — **вариант B**: non-root `USER 10001`, без `privileged`, без `network_mode: host`, без `cap_add: NET_ADMIN`, без bind всего `awg0.conf`.

- `ADMIN_TELEGRAM_ID` обязателен и разбирается как `int` при старте. Нет `/promote`, нет админа по `@username`.
- Личность Mini App — только HMAC-SHA256 `initData`. Просроченный `auth_date` → 401. Query `tg_id` и fallback id `1` не читаются.
- SQLAlchemy `echo=False`. В логах нет `PrivateKey`, `PresharedKey`, `HeaderProtectionKey`, `I1`, `BOT_TOKEN`, `DATABASE_URL`, сырого `initData`.
- Ошибки API: глухой `{"detail":"internal error"}`. `docs_url=None`. CORS = `APP_URL`, не `*`.
- Порты `5432` и `8000` на WAN не публикуются. Наружу только `80`/`443` у Caddy.
- Контейнер ходит в хостовый `awg` через UNIX-сокет и sudoers-обёртку, не через host-net.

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
| GET | `/health` | — | без секретов |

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

## Деплой на VPS

Клон по умолчанию: `/opt/vpn-key-bot`. **Не** запускать `bootstrap-awg.sh` — `awg-quick@awg0` уже enabled+active.

```bash
cp .env.example .env
# BOT_TOKEN, ADMIN_TELEGRAM_ID, POSTGRES_PASSWORD, DATABASE_URL
# AWG_ENDPOINT=80.71.236.36:39743
# APP_HOST / APP_URL — hostname с A-записью на 80.71.236.36 (не сырой IP для Let's Encrypt)

sudo systemctl enable --now docker
sudo systemctl enable awg-quick@awg0
sudo ./deploy/install-wrapper.sh

sudo systemctl start awg-peer-proxy
sudo systemctl enable --now vpn-key-bot
docker compose logs -f bot backend caddy
```

Проверка, что секреты и опасные publish не попали в render:

```bash
docker compose config | grep -E 'vpn_pass|5432:5432|8000:8000|NET_ADMIN|network_mode: host|privileged:' && echo FAIL || echo OK
```

Локальные инварианты:

```bash
python -m unittest discover -s tests -v
```

## Автостарт после reboot

Два слоя, оба обязательны:

1. У **всех** сервисов Compose `restart: unless-stopped` (явный `stop` не воскрешает контейнер).
2. systemd `vpn-key-bot.service`: `docker compose up -d`, `WantedBy=multi-user.target`, `After=docker.service network-online.target awg-quick@awg0.service`.

Не cron `@reboot`, не screen/tmux/nohup. Стек `pdf-tasks-bot` не трогаем.

После reboot:

```bash
systemctl is-enabled docker awg-quick@awg0 awg-peer-proxy vpn-key-bot
systemctl is-active awg-quick@awg0 awg-peer-proxy vpn-key-bot docker
docker compose ps    # postgres, bot, backend, caddy — Up; без ручного up
```

## Обёртка awg (вариант B)

Контейнер **не** получает `NET_ADMIN` и **не** в host-net. На хосте:

1. `/usr/local/bin/awg-peer.sh` (`root:root`, `0755`) — это делает `deploy/install-wrapper.sh`.
2. sudoers `scripts/sudoers.bot-awg`: пользователь `bot` (uid **10001**) — `NOPASSWD` **только** на этот путь, без `/bin/bash`, без `awg`/`awg-quick`, без `ALL`.
3. `awg-peer-proxy.service` слушает `/run/awg-peer/awg-peer.sock`; bot и backend монтируют каталог сокета.
4. Обфускацию `I1` / `HeaderProtectionKey` положить в drop-in (`AWG_OBFUSCATION_FILE`), **не** читать серверный `PrivateKey`.

Команды: `add` `remove` `save` `show` `show-transfer` `show-handshakes` `genkey` `pubkey` `genpsk`. `showconf` отвергается.

PSK идёт через stdin, не через argv. AllowedIPs пира на сервере — `10.9.9.N/32`. Клиентские IP: `10.9.9.7–254`.

Сборщик раз в `TRAFFIC_INTERVAL_SECONDS` пишет абсолютные rx/tx в `traffic_samples`. Для графиков — дельта; рестарт `awg0` → дельта 0. Пиры installer без строки бота — `operator`.

## BotFather

1. Токен в `.env` (`BOT_TOKEN`).
2. `/newapp` или Menu Button → URL `https://<APP_HOST>/`.
3. `/setjoingroups` off.
4. Webhook не обязателен: бот — long polling, Mini App — обычный HTTPS.

## Переменные окружения

См. `.env.example` (только плейсхолдеры). `AWG_MAX_DEVICES=1`. Спецсимволы пароля в `DATABASE_URL` нужно URL-кодировать. Не коммитьте `.env`. Id админа в git не кладём.

Клиентский `.conf` — compact native AmneziaWG 3.1: пустые `I2`–`I5` не эмитим, `AllowedIPs` без `::/0`.

Если стек **когда-либо** крутился со старым Compose (`vpn_pass`, `:5432`, `:8000`) — смените пароль Postgres и отзовите старые VLESS UUID.

## Что остаётся оператору

Этот репозиторий **не** меняет живой dataplane и **не** ходит в BotFather сам.

- **DNS:** A-запись `APP_HOST` на `80.71.236.36`. Публичного DNS у `soloeaserver.com` сейчас нет.
- **443 / MTProxy:** Mini App Telegram ждёт **443**. Не снимать MTProxy самовольно: отдельный hostname + Caddy/Tunnel, либо SNI.
- **Файрвол:** WAN — SSH админа, UDP **39743**, TCP 80/443. Закрыть 5432, 8000, панель 3X-UI. То же для IPv6.
- **Текст пользователю:** один конфиг = одно устройство; revoke убивает пир на `awg0`, облако Telegram файл не стирает.
- **Админ:** один раз `/start`, чтобы ЛС доходили.

## Лицензия

MIT. Автор @soloea
