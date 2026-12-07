from __future__ import annotations

import html


def escape_user_text(value: str | None) -> str:
    if not value:
        return "-"
    return html.escape(str(value), quote=True)


def format_request_card(
    telegram_id: int,
    username: str | None,
    first_name: str | None,
) -> str:
    """Карточка заявки. Числовой id — первая строка. parse_mode=None."""
    uname = username or "-"
    fname = first_name or "-"
    return f"{int(telegram_id)}\nusername: {uname}\nname: {fname}"
