from __future__ import annotations

import logging
import re

_SECRET_RE = re.compile(
    r"(PrivateKey\s*=\s*)\S+"
    r"|(PresharedKey\s*=\s*)\S+"
    r"|(vless://)\S+"
    r"|(postgresql\+asyncpg://)\S+"
    r"|(\bBOT_TOKEN=)\S+"
    r"|(\bDATABASE_URL=)\S+",
    re.IGNORECASE,
)


def redact(text: str) -> str:
    if not text:
        return text
    return _SECRET_RE.sub(lambda m: (m.group(1) or m.group(2) or m.group(3) or m.group(4) or m.group(5) or m.group(6) or "") + "[redacted]", text)


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = redact(str(record.msg))
            if record.args:
                if isinstance(record.args, dict):
                    record.args = {k: redact(str(v)) for k, v in record.args.items()}
                else:
                    record.args = tuple(redact(str(a)) for a in record.args)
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
