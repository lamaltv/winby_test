import logging
import requests
from telegram import Update
from telegram.ext import ContextTypes

from config import Config

# Логгер
logger = logging.getLogger(__name__)

def send_telegram_message_sync(chat_id, text):
    """Синхронная отправка сообщения через Telegram Bot API"""
    try:
        url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/sendMessage"
        payload = {
            'chat_id': chat_id,
            'text': text,
            'parse_mode': 'HTML'
        }

        response = requests.post(url, json=payload, timeout=10)
        response.raise_for_status()
        return True
    except Exception as e:
        logger.error(f"Failed to send Telegram message: {e}")
        return False

async def show_main_menu(bot, chat_id):
    """Главное меню с reply-кнопками"""
    from telegram import ReplyKeyboardMarkup, KeyboardButton

    keyboard = [
        [
            KeyboardButton('🎫 Мои билеты'),
            KeyboardButton('🎰 Активные розыгрыши')
        ],
        [
            KeyboardButton('🌐 Создать розыгрыш'),
            KeyboardButton('⚙️ Мои розыгрыши')
        ],
        [
            KeyboardButton('📢 Мои каналы'),
            KeyboardButton('📊 Статистика')
        ],
        [
            KeyboardButton('❓ Помощь'),
            KeyboardButton('📱 Мой профиль')
        ]
    ]

    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

    welcome_text = """🎪 *Главное меню*

*Участие:*
🎫 Мои билеты - посмотреть купленные билеты
🎰 Активные розыгрыши - участвовать в розыгрышах

*Создание:*
🌐 Создать розыгрыш - через веб-приложение
⚙️ Мои розыгрыши - управление созданными

*Настройки:*
📢 Мои каналы - управление каналами
📊 Статистика - ваша статистика

*Помощь:*
❓ Помощь - инструкции и справка
📱 Мой профиль - информация о профиле"""

    await bot.send_message(
        chat_id,
        welcome_text,
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def handle_hide(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Скрывает reply-клавиатуру"""
    from telegram import ReplyKeyboardRemove

    await update.message.reply_text(
        "⌨️ Клавиатура скрыта. Используйте /menu чтобы вернуть меню.",
        reply_markup=ReplyKeyboardRemove()
    )