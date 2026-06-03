import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    #Database
    DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql+asyncpg://vpn_user:vpn_pass@postgres:5432/vpn_db')

    #3X-UI
    XUI_URL = os.getenv('XUI_URL', 'http://localhost:54321')
    XUI_API_TOKEN = os.getenv('XUI_API_TOKEN', '')
    XUI_USERNAME = os.getenv('XUI_USERNAME', 'admin')
    XUI_PASSWORD = os.getenv('XUI_PASSWORD', 'admin')

    #Telegram
    BOT_TOKEN = os.getenv('BOT_TOKEN', '')

    #APP
    APP_URL = os.getenv('APP_URL', 'http://localhost:8000')

    # Port range
    MIN_PORT = int(os.getenv('MIN_PORT', '10'))
    MAX_PORT = int(os.getenv('MAX_PORT', '2000'))