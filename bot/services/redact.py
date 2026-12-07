from __future__ import annotations

import logging
import re

_SECRET_RE = re.compile(
    r"(PrivateKey\s*=\s*)\S+"
    r"|(PresharedKey\s*=\s*)\S+"
    r"|(HeaderProtectionKey\s*=\s*)\S+"
    r"|(I1\s*=\s*)\S+"
    r"|(vless://)\S+"
    r"|(postgresql\+asyncpg://)\S+"
    r"|(\bBOT_TOKEN=)\S+"
    r"|(\bDATABASE_URL=)\S+"
    r"|(X-Telegram-Init-Data:\s*)\S+"
    r"|(https://api\.telegram\.org/bot)[^/\s]+"
    r"|(\bhash=)[0-9a-fA-F]{64}"
    r"|(Authorization:\s*Bearer\s+)\S+",
    re.IGNORECASE,
)


def redact(text: str) -> str:
    if not text:
        return text

    def _sub(match: re.Match[str]) -> str:
        prefix = next((group for group in match.groups() if group), "")
        return prefix + "[redacted]"

    return _SECRET_RE.sub(_sub, text)


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            if isinstance(record.msg, str):
                record.msg = redact(record.msg)
            if record.args:
                if isinstance(record.args, dict):
                    record.args = {
                        k: redact(v) if isinstance(v, str) else v
                        for k, v in record.args.items()
                    }
                else:
                    record.args = tuple(
                        redact(a) if isinstance(a, str) else a for a in record.args
                    )
        except Exception:
            return True
        return True


def install_redacting_filter() -> None:
    handler_filter = RedactingFilter()
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(level=logging.INFO)
    for handler in logging.getLogger().handlers:
        handler.addFilter(handler_filter)
    logging.getLogger("aiogram").addFilter(handler_filter)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
