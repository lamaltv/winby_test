import logging

from flask import Flask, request

from telegram import Update
from config import Config

# Логгер
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config.from_object(Config)

@app.route('/' + Config.BOT_TOKEN, methods=['POST'])
async def webhook():
    """Обработка вебхуков от Telegram"""
    try:
        json_string = await request.get_json()
        update = Update.de_json(json_string, application.bot)
        await application.process_update(update)
        return ''
    except Exception as e:
        logger.error(f"Webhook error: {e}")
        return 'OK'