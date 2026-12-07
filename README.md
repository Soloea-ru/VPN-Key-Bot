# VPN-Key-Bot

Telegram-бот с allowlist: выдаёт пиры **AmneziaWG** в личку. Mini App 3X-UI и `POST /api/create-key` **удалены** — HTTP больше не выпускает ключи.

- [Что это](#что-это)
- [Безопасность](#безопасность)
- [Запуск](#запуск)
- [Переменные окружения](#переменные-окружения)
- [Обёртка awg (вариант B)](#обёртка-awg-вариант-b)
- [Что остаётся оператору](#что-остаётся-оператору)

## Что это

| Компонент | Роль |
| --------- | ---- |
| `bot/` | aiogram 3, long polling, единственный путь к `.conf` |
| `scripts/awg-peer.sh` | argv-обёртка `awg` (без `showconf`, без `shell=True`) |
| `postgres` | внутренняя сеть Compose, порт 5432 на хост не публикуется |
| `backend/` | заглушка health на `127.0.0.1` внутри контейнера, без lookup-by-id |

Пользовательский `telegram_id` всегда берётся из `from_user.id`. Чужой id — только в админских `approve:` / `/issue` / `/revoke` после проверки `ADMIN_TELEGRAM_ID`.

## Безопасность

Compose по умолчанию — **вариант B**: non-root `USER 10001`, без `privileged`, без `network_mode: host`, без `cap_add: NET_ADMIN`, без bind всего `awg0.conf`.

- `ADMIN_TELEGRAM_ID` обязателен и разбирается как `int` при старте; пустое/нечисловое значение — exit 1. Сравнение только int. Нет «первый `/start` = админ», нет `/promote`, нет админа по `@username`.
- SQLAlchemy `echo=False`. В логах нет `PrivateKey`, `PresharedKey`, `BOT_TOKEN`, `DATABASE_URL`, сырого `awg showconf`.
- Пароль Postgres только из `.env`, не `vpn_pass`. `BOT_TOKEN`, `ADMIN_TELEGRAM_ID`, `DATABASE_URL`, `AWG_ENDPOINT` обязательны в Compose.
- Дашборд/health не слушают `0.0.0.0` на хосте. Порты `5432` и `8000` на WAN не публикуются.
- Issuer — единственная функция, которая возвращает conf. Resend и `/issue` идут через него и перечитывают `status=approved`. Revoke сначала снимает пир с `awg`, затем затирает `conf_text` / ключи в БД.
- Host-net + `NET_ADMIN` — **не** продакшен-Compose. Если когда-нибудь понадобится для первого подъёма — это временное исключение, не этот файл.

Админ один раз жмёт `/start`, чтобы ЛС доходили. Числовой id всё равно из `.env`, не из этого сообщения. Id в git не кладём.

## Запуск

```bash
cp .env.example .env
# заполните BOT_TOKEN, ADMIN_TELEGRAM_ID, POSTGRES_PASSWORD, DATABASE_URL, AWG_ENDPOINT
docker compose up --build -d
docker compose logs -f bot
```

Проверка, что секреты не зашиты в render Compose:

```bash
docker compose config | grep -E 'vpn_pass|5432:5432|8000:8000|NET_ADMIN|network_mode: host' && echo FAIL || echo OK
```

Локальные инварианты:

```bash
python -m unittest discover -s tests -v
```

Не импортируйте `backend/app/main.py` «для health» бота. Health бота — `GET /health` на `127.0.0.1` внутри контейнера бота.

## Переменные окружения

См. `.env.example` (только плейсхолдеры). Спецсимволы пароля в `DATABASE_URL` нужно URL-кодировать. Не коммитьте `.env`.

Если этот стек **когда-либо** крутился на публичном VPS со старым Compose (`vpn_pass`, `:5432`, `:8000`) — смените пароль Postgres, пароль панели 3X-UI и любые выпущенные UUID VLESS.

## Обёртка awg (вариант B)

На VPS (не этим PR):

1. Скопировать `scripts/awg-peer.sh` в `/usr/local/bin/awg-peer.sh` (`root:root`, `0755`). Пользователь бота файл не пишет.
2. Подключить `scripts/sudoers.bot-awg` через `visudo`: только `NOPASSWD` на этот путь, без `/bin/bash`, без `awg`/`awg-quick`, без `ALL`.
3. Обфускацию клиента брать из `awg show` или урезанного drop-in, **не** читать серверный `PrivateKey` из `awg0.conf` в логи бота.

Команды обёртки: `add` `remove` `save` `show` `show-transfer` `genkey` `pubkey` `genpsk`. `showconf` отвергается.

PSK в обёртку идёт через stdin, не через argv (`ps`). AllowedIPs пира на сервере — `10.9.9.N/32`, не `0.0.0.0/0`. Подсеть клиентов: `10.9.9.7–254` (`.1` сервер, `.2–.6` installer).

## Что остаётся оператору

Этот репозиторий **не** меняет живой VPS и **не** ходит в BotFather.

- **Файрвол:** с WAN только SSH с IP админа и UDP **39743**. Закрыть 5432, 8000, панель 3X-UI, если торчит. То же на IPv6. Проверять туннель с сотовой, не только с LAN VPS.
- **BotFather:** `/setjoingroups` off (бот только в ЛС).
- **Текст пользователю:** не пересылать `.conf`; revoke убивает пир на `awg0`, облако Telegram файл не стирает.
- **Роль БД:** в v1 приложение владеет схемой (`create_all`). Выделенная DML-only роль без `SUPERUSER` — следующий шаг на VPS.
- **Связка контейнер → хостовый `awg0`:** без host-net процесс в контейнере сам не увидит интерфейс хоста. Нужна установленная на хосте обёртка + sudoers. Это не делается этим PR.

## Лицензия

MIT. Автор @soloea
