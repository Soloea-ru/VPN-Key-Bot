import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Database
    DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql+asyncpg://vpn_user:vpn_pass@postgres:5432/vpn_db')
    
    # 3X-UI
    XUI_URL = os.getenv('XUI_URL', 'http://localhost:54321')
    XUI_API_TOKEN = os.getenv('XUI_API_TOKEN', '')
    XUI_USERNAME = os.getenv('XUI_USERNAME', 'admin')
    XUI_PASSWORD = os.getenv('XUI_PASSWORD', 'admin')
    
    # Telegram
    BOT_TOKEN = os.getenv('BOT_TOKEN', '')
    
    # App
    APP_URL = os.getenv('APP_URL', 'http://localhost:8000')
    
    # Порты VPN
    MIN_PORT = int(os.getenv('MIN_PORT', '23'))  
    MAX_PORT = int(os.getenv('MAX_PORT', '2000'))
    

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