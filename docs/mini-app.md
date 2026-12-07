# Mini App «Карманный пропуск»

Русский интерфейс. Один пользователь — одно устройство (один пир AmneziaWG). Визуал только Карманный пропуск: не «Пульт оператора» и не «Сетка слотов».

## Экраны

| Экран | Кто видит | Поведение |
| --- | --- | --- |
| Pending | `pending` | Штамп «Заявка отправлена». Нет кнопки выпуска ключа. CTA «Понятно». |
| Denied / revoked | отказ | Короткий штамп. Повторная заявка после кулдауна 24 ч. |
| Заявки | `ADMIN_TELEGRAM_ID` | Одна карточка — один человек. «Одобрить доступ» / «Отклонить». Копирайт: одно устройство. |
| Ваш пропуск | `approved` / админ | Штамп «Доступ открыт». QR native `.conf`, файл `.conf`, перевыпуск, отзыв. Без полоски слотов. |
| Использование | только админ | KPI rx/tx за 24 ч, Chart.js, одна строка на пользователя. Квот нет. |

Чат: `/start`, постоянная MenuButton WebApp, пуш «заявка / доступ выдан / отказ». Одобрение — в Mini App.

## QR и импорт

QR рисуется на canvas из **той же** строки `.conf`, что и файл. Не `vpn://`, не JSON AmneziaVPN.

- iOS: Add a tunnel → Create from QR code, либо Поделиться → AmneziaWG.
- Android: `+` → Scan QR code, либо Import from file or archive.
- Опционально: «Отправить файл в чат» (`sendDocument`).

## API (после HMAC)

Заголовок `X-Telegram-Init-Data`. Query `tg_id` игнорируется и не читается. OpenAPI `/docs` выключен.

| Метод | Путь | Кто |
| --- | --- | --- |
| GET | `/api/me` | любой валидный initData |
| GET/POST | `/api/devices` | approved / admin |
| GET | `/api/devices/conf` | владелец |
| POST | `/api/devices/reissue` | владелец |
| POST | `/api/devices/revoke` | владелец |
| GET | `/api/admin/pending` | admin |
| POST | `/api/admin/approve` | admin, тело `{ "telegram_id": <int> }` |
| POST | `/api/admin/deny` | admin |
| POST | `/api/admin/revoke` | admin |
| GET | `/api/admin/users` | admin |
| GET | `/api/admin/traffic` | admin, ряды для Chart.js |

`GET /health` — без секретов, loopback.

`auth_date` старше `INITDATA_MAX_AGE_SECONDS` (по умолчанию 86400) → 401. 500 клиенту — `{ "detail": "internal error" }`. 422 — `{ "detail": "invalid request" }`.

GET `/` отдаёт `frontend/index.html`. Статика — `/assets/*`. OpenAPI `/docs` выключен (`docs_url=None`). DOM только через `textContent` / `createElement`, не `innerHTML`. Query `tg_id` не читается.
