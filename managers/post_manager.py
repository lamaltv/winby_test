import logging

from config import Config
from database import db

from .telegram_sync_manager import TelegramSyncManager

# Логгер
logger = logging.getLogger(__name__)

class RafflePostManager:
    @staticmethod
    def create_raffle_post(raffle_id):
        """Создает пост для розыгрыша"""
        conn = db.get_connection()
        if not conn:
            return None

        cursor = conn.cursor(dictionary=True)
        try:
            # Получаем полную информацию о розыгрыше
            cursor.execute('''
                    SELECT r.*, u.telegram_id, u.username
                    FROM raffles r
                    JOIN users u ON r.user_id = u.id
                    WHERE r.id = %s
                ''', (raffle_id,))

            raffle = cursor.fetchone()
            if not raffle:
                return None

            # Получаем призы
            cursor.execute('''
                    SELECT place, prize_name, prize_description
                    FROM prizes 
                    WHERE raffle_id = %s 
                    ORDER BY place
                ''', (raffle_id,))
            prizes = cursor.fetchall()

            # Формируем текст поста
            post_text = RafflePostManager.format_post_text(raffle, prizes)
            return post_text

        except Exception as e:
            logger.error(f"Error creating raffle post: {e}")
            return None
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def format_post_text(raffle, prizes):
        """Форматирует красивый текст поста для розыгрыша"""

        # Эмодзи и разделители
        emoji = "🎉"
        separator = "┅┅┅┅┅┅┅┅┅┅┅┅┅┅"

        text = f"{emoji} <b>РОЗЫГРЫШ</b> {emoji}\n"
        text += f"{separator}\n\n"

        # Заголовок и описание
        text += f"<b>🏆 {raffle['title']}</b>\n\n"
        text += f"📝 {raffle['description']}\n\n"

        # Призы (красивое оформление)
        if prizes:
            text += f"<b>🎁 ПРИЗЫ:</b>\n"
            for prize in prizes:
                if prize['place'] == 1:
                    text += f"🥇 <b>1 место:</b> {prize['prize_name']}\n"
                elif prize['place'] == 2:
                    text += f"🥈 <b>2 место:</b> {prize['prize_name']}\n"
                elif prize['place'] == 3:
                    text += f"🥉 <b>3 место:</b> {prize['prize_name']}\n"
                else:
                    text += f"🎯 <b>{prize['place']} место:</b> {prize['prize_name']}\n"

                if prize['prize_description']:
                    text += f"   📦 {prize['prize_description']}\n"
            text += "\n"

        # Информация о билетах
        text += f"<b>📊 ИНФОРМАЦИЯ:</b>\n"

        if raffle['max_tickets']:
            text += f"🎫 Всего билетов: <b>{raffle['max_tickets']}</b>\n"

        # Цена билета
        ticket_price = raffle.get('ticket_price', 0)
        if ticket_price and float(ticket_price) > 0:
            text += f"💰 Цена билета: <b>{ticket_price} руб.</b>\n"
        else:
            text += f"💰 Участие: <b>БЕСПЛАТНО</b>\n"

        # Даты
        if raffle['start_date']:
            start_date = raffle['start_date'].strftime('%d.%m.%Y в %H:%M')
            text += f"⏰ Начало: <b>{start_date}</b>\n"

        if raffle['end_date']:
            end_date = raffle['end_date'].strftime('%d.%m.%Y в %H:%M')
            text += f"⏰ Завершение: <b>{end_date}</b>\n"

        # Призык к действию
        text += f"\n{separator}\n"
        text += f"👇 <i>Нажмите кнопки ниже для участия!</i>\n\n"

        # Хештеги
        text += f"#розыгрыш #конкурс #призы #подарок"

        return text



    @staticmethod
    def send_raffle_to_channel_sync(raffle_id, channel_id):
        """Синхронная отправка розыгрыша в канал (немедленная)"""
        try:
            logger.info(f"🚀 IMMEDIATE SEND: Raffle {raffle_id} to channel {channel_id}")

            # Получаем информацию о розыгрыше
            conn = db.get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute('''
                SELECT r.*, u.telegram_id as owner_telegram_id
                FROM raffles r
                JOIN users u ON r.user_id = u.id
                WHERE r.id = %s
            ''', (raffle_id,))
            raffle = cursor.fetchone()

            if not raffle:
                logger.error(f"Raffle {raffle_id} not found")
                return False

            # Получаем призы
            cursor.execute('''
                SELECT place, prize_name, prize_description
                FROM prizes 
                WHERE raffle_id = %s 
                ORDER BY place
            ''', (raffle_id,))
            prizes = cursor.fetchall()
            cursor.close()
            conn.close()

            # Создаем клавиатуру
            bot_username = Config.BOT_USERNAME
            keyboard = {
                'inline_keyboard': [[
                    {
                        'text': '🎫 УЧАСТВОВАТЬ',
                        'url': f'https://t.me/{bot_username}?start=raffle_{raffle_id}'
                    },
                    {
                        'text': 'ℹ️ ПОДРОБНЕЕ',
                        'url': f'https://t.me/{bot_username}?start=details_{raffle_id}'
                    }
                ]]
            }

            # Создаем текст поста
            post_text = RafflePostManager.format_post_text(raffle, prizes)

            # Отправляем медиа с подписью
            media_file_id = raffle.get('media_file_id')

            if media_file_id and (media_file_id.startswith('AgAC') or media_file_id.startswith('BAAC')):
                try:
                    if raffle['media_type'] == 'photo':
                        success = TelegramSyncManager.send_photo_to_channel(
                            chat_id=channel_id,
                            photo_file_id=media_file_id,
                            caption=post_text,
                            reply_markup=keyboard
                        )
                    else:
                        success = TelegramSyncManager.send_video_to_channel(
                            chat_id=channel_id,
                            video_file_id=media_file_id,
                            caption=post_text,
                            reply_markup=keyboard
                        )

                    if success:
                        logger.info(f"✅ IMMEDIATE: Media sent to {channel_id}")
                        return True
                    else:
                        # Fallback - текстовое сообщение
                        logger.warning(f"🔄 IMMEDIATE: Media failed, falling back to text for {channel_id}")
                        return TelegramSyncManager.send_message_to_channel(
                            chat_id=channel_id,
                            text=post_text,
                            reply_markup=keyboard
                        )

                except Exception as e:
                    logger.error(f"❌ IMMEDIATE: Error sending media to {channel_id}: {e}")
                    # Fallback - текстовое сообщение
                    return TelegramSyncManager.send_message_to_channel(
                        chat_id=channel_id,
                        text=post_text,
                        reply_markup=keyboard
                    )
            else:
                # Если нет медиа, отправляем только текст
                logger.info(f"📝 IMMEDIATE: Sending text-only to {channel_id}")
                return TelegramSyncManager.send_message_to_channel(
                    chat_id=channel_id,
                    text=post_text,
                    reply_markup=keyboard
                )

        except Exception as e:
            logger.error(f"💥 IMMEDIATE: Error in send_raffle_to_channel_sync: {e}")
            return False

    @staticmethod
    async def send_text_post(application, raffle_id, channel_id, post_text, reply_markup):
        """Отправляет текстовый пост если нет медиа"""
        try:
            message = await application.bot.send_message(
                chat_id=channel_id,
                text=post_text,
                reply_markup=reply_markup,
                parse_mode='HTML'
            )

            # Закрепляем текстовый пост
            try:
                await application.bot.pin_chat_message(channel_id, message.message_id)
            except Exception as e:
                logger.warning(f"Не удалось закрепить текстовый пост: {e}")

            logger.info(f"📝 Текстовый пост отправлен в канал {channel_id}")
            return True
        except Exception as e:
            logger.error(f"Error sending text post: {e}")
            return False

    @staticmethod
    def send_scheduled_post_to_channel(raffle_id, channel_id, post_text):
        """Отправляет запланированный пост в канал"""
        try:
            # Получаем информацию о розыгрыше
            conn = db.get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute('SELECT * FROM raffles WHERE id = %s', (raffle_id,))
            raffle = cursor.fetchone()
            cursor.close()
            conn.close()

            if not raffle:
                logger.error(f"Raffle {raffle_id} not found")
                return False

            # Создаем клавиатуру
            bot_username = Config.BOT_USERNAME
            keyboard = {
                'inline_keyboard': [[
                    {
                        'text': '🎫 УЧАСТВОВАТЬ',
                        'url': f'https://t.me/{bot_username}?start=raffle_{raffle_id}'
                    },
                    {
                        'text': 'ℹ️ ПОДРОБНЕЕ',
                        'url': f'https://t.me/{bot_username}?start=details_{raffle_id}'
                    }
                ]]
            }

            # Отправляем медиа с подписью
            media_file_id = raffle.get('media_file_id')
            if media_file_id and (media_file_id.startswith('AgAC') or media_file_id.startswith('BAAC')):
                try:
                    if raffle['media_type'] == 'photo':
                        success = TelegramSyncManager.send_photo_to_channel(
                            chat_id=channel_id,
                            photo_file_id=media_file_id,
                            caption=post_text,
                            reply_markup=keyboard
                        )
                    else:
                        success = TelegramSyncManager.send_video_to_channel(
                            chat_id=channel_id,
                            video_file_id=media_file_id,
                            caption=post_text,
                            reply_markup=keyboard
                        )

                    if success:
                        return True
                    else:
                        # Fallback - текстовое сообщение
                        return TelegramSyncManager.send_message_to_channel(
                            chat_id=channel_id,
                            text=post_text,
                            reply_markup=keyboard
                        )

                except Exception as e:
                    logger.error(f"Error sending media in scheduled post: {e}")
                    return TelegramSyncManager.send_message_to_channel(
                        chat_id=channel_id,
                        text=post_text,
                        reply_markup=keyboard
                    )
            else:
                # Если нет медиа, отправляем только текст
                return TelegramSyncManager.send_message_to_channel(
                    chat_id=channel_id,
                    text=post_text,
                    reply_markup=keyboard
                )

        except Exception as e:
            logger.error(f"Error in send_scheduled_post_to_channel: {e}")
            return False