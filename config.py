import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Токен бота
    BOT_TOKEN = os.getenv('BOT_TOKEN')
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN environment variable is required")

    BOT_USERNAME = os.getenv('BOT_USERNAME') or "winby_test_bot"
    # Настройки MySQL
    MYSQL_HOST = os.getenv('MYSQL_HOST', 'k99371jr.beget.tech')
    MYSQL_USER = os.getenv('MYSQL_USER', 'k99371jr_db')
    MYSQL_PASSWORD = os.getenv('MYSQL_PASSWORD', 'bmK4ok13')
    MYSQL_DATABASE = os.getenv('MYSQL_DATABASE', 'k99371jr_db')

    # Webhook настройки
    WEBHOOK_URL = os.getenv('WEBHOOK_URL', 'https://reservedly-crucial-cisco.cloudpub.ru')

    # ID канала для хранения медиа
    MEDIA_CHANNEL_ID = os.getenv('MEDIA_CHANNEL_ID', '-1003177186152')
    ADMIN_CHAT_ID = "6410437196"  # Замените на реальный ID