import logging
import mysql
from telegram import InlineKeyboardMarkup, InlineKeyboardButton

from database import db

# Логгер
logger = logging.getLogger(__name__)

class ChannelManager:
    @staticmethod
    def get_user_channels(user_id):
        """Получает каналы пользователя"""
        conn = db.get_connection()
        if not conn:
            return []

        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute('''
                    SELECT * FROM channels 
                    WHERE user_id = %s 
                    ORDER BY created_at DESC
                ''', (user_id,))
            return cursor.fetchall()
        except Exception as e:
            logger.error(f"Error getting user channels: {e}")
            return []
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def add_channel(user_id, channel_id, channel_name, channel_username):
        """Добавляет канал пользователя"""
        conn = db.get_connection()
        if not conn:
            return False

        cursor = conn.cursor()
        try:
            cursor.execute('''
                    INSERT INTO channels (user_id, channel_id, channel_name, channel_username)
                    VALUES (%s, %s, %s, %s)
                ''', (user_id, channel_id, channel_name, channel_username))
            conn.commit()
            return True
        except mysql.connector.IntegrityError:
            # Канал уже существует
            return True
        except Exception as e:
            logger.error(f"Error adding channel: {e}")
            conn.rollback()
            return False
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def remove_channel(user_id, channel_id):
        """Удаляет канал пользователя"""
        conn = db.get_connection()
        if not conn:
            return False

        cursor = conn.cursor()
        try:
            cursor.execute('''
                    DELETE FROM channels 
                    WHERE user_id = %s AND channel_id = %s
                ''', (user_id, channel_id))
            conn.commit()
            return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"Error removing channel: {e}")
            conn.rollback()
            return False
        finally:
            cursor.close()
            conn.close()

async def show_channels_list(query, context, user):
    """Показывает список каналов пользователя"""
    channels = ChannelManager.get_user_channels(user['id'])

    if not channels:
        keyboard = [
            [InlineKeyboardButton("➕ Добавить канал", callback_data="add_channel_info")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.edit_message_text(
            "📢 <b>Управление каналами</b>\n\n"
            "У вас пока нет добавленных каналов.\n\n"
            "Чтобы добавить канал:\n"
            "1. Добавьте бота в канал как администратора\n"
            "2. Дайте боту права на отправку сообщений\n"
            "3. Нажмите кнопку ниже для добавления",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    else:
        text = "📢 <b>Ваши каналы:</b>\n\n"
        for channel in channels:
            text += f"📺 {channel['channel_name']}\n"
            if channel['channel_username']:
                text += f"   @{channel['channel_username']}\n"
            text += f"   ID: {channel['channel_id']}\n\n"

        keyboard = [
                       [
                           InlineKeyboardButton("➕ Добавить канал", callback_data="add_channel_info"),
                           InlineKeyboardButton("🔄 Обновить список", callback_data="refresh_channels")
                       ]
                   ] + [
                       [
                           InlineKeyboardButton(
                               f"❌ Удалить {channel['channel_name']}",
                               callback_data=f"remove_channel_{channel['channel_id']}"
                           )
                       ]
                       for channel in channels
                   ]

        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(text, reply_markup=reply_markup, parse_mode='HTML')