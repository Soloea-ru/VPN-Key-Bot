import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # No baked-in DB or panel passwords. Missing env must fail closed.
    DATABASE_URL = os.getenv("DATABASE_URL", "")

    XUI_URL = os.getenv("XUI_URL", "")
    XUI_API_TOKEN = os.getenv("XUI_API_TOKEN", "")
    XUI_USERNAME = os.getenv("XUI_USERNAME", "")
    XUI_PASSWORD = os.getenv("XUI_PASSWORD", "")

    BOT_TOKEN = os.getenv("BOT_TOKEN", "")
    API_AUTH_TOKEN = os.getenv("API_AUTH_TOKEN", "")

    APP_URL = os.getenv("APP_URL", "")

    MIN_PORT = int(os.getenv("MIN_PORT", "23"))
    MAX_PORT = int(os.getenv("MAX_PORT", "2000"))

    EXCLUDED_PORTS = {443}

    @classmethod
    def get_allowed_ports(cls):
        allowed = []
        for port in range(cls.MIN_PORT, cls.MAX_PORT + 1):
            if port not in cls.EXCLUDED_PORTS:
                allowed.append(port)
        return allowed

    @classmethod
    def is_port_allowed(cls, port):
        return cls.MIN_PORT <= port <= cls.MAX_PORT and port not in cls.EXCLUDED_PORTS
