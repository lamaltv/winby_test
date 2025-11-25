import os
import json
import requests
import tempfile
import logging
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter
from config import Config

logger = logging.getLogger(__name__)

class TelegramSyncManager:
    @staticmethod
    def create_session_with_retry():
        """Создает сессию с повторными попытками и увеличенным таймаутом"""
        session = requests.Session()

        # Настройки повторных попыток
        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )

        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("http://", adapter)
        session.mount("https://", adapter)

        return session

    @staticmethod
    def upload_media_to_storage(media_file, media_type):
        """Синхронная загрузка медиа в storage-канал и получение file_id"""
        try:
            media_channel_id = Config.MEDIA_CHANNEL_ID

            if not media_channel_id:
                logger.error("MEDIA_CHANNEL_ID not configured")
                return None

            # Сохраняем файл временно
            with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(media_file.filename)[1]) as tmp_file:
                media_file.save(tmp_file.name)
                tmp_path = tmp_file.name

            file_id = None
            message_id = None

            # Отправляем в storage-канал БЕЗ ПОДПИСИ
            try:
                url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/"

                if media_type == 'photo':
                    url += "sendPhoto"
                    with open(tmp_path, 'rb') as photo:
                        files = {'photo': photo}
                        response = requests.post(url, files=files, data={
                            'chat_id': media_channel_id
                        }, timeout=60)
                else:  # video
                    url += "sendVideo"
                    with open(tmp_path, 'rb') as video:
                        files = {'video': video}
                        response = requests.post(url, files=files, data={
                            'chat_id': media_channel_id,
                            'supports_streaming': True
                        }, timeout=120)

                response.raise_for_status()
                result = response.json()

                if result['ok']:
                    message = result['result']
                    message_id = message['message_id']

                    if media_type == 'photo':
                        file_id = message['photo'][-1]['file_id']  # Берем самое качественное фото
                        logger.info(f"Photo uploaded successfully. File_id: {file_id}")
                    else:  # video
                        file_id = message['video']['file_id']
                        logger.info(f"Video uploaded successfully. File_id: {file_id}")

                    logger.info(f"Media uploaded to storage, file_id: {file_id}, message_id: {message_id}")
                    return file_id, message_id

            except Exception as e:
                logger.error(f"Error uploading media to storage: {e}")
                file_id = f"local_{os.path.basename(tmp_path)}"
                message_id = None

            # Удаляем временный файл
            try:
                os.unlink(tmp_path)
            except Exception as e:
                logger.warning(f"Could not delete temp file: {e}")

            return file_id, message_id

        except Exception as e:
            logger.error(f"Error in upload_media_to_storage: {e}")
            return None, None

    @staticmethod
    def send_photo_to_channel(chat_id, photo_file_id, caption, reply_markup=None):
        """Синхронная отправка фото в канал"""
        try:
            url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/sendPhoto"

            # Логируем данные для отладки
            logger.info(f"Sending photo to channel {chat_id}")
            logger.info(f"Photo file_id: {photo_file_id}")
            logger.info(f"Caption length: {len(caption) if caption else 0}")

            payload = {
                'chat_id': chat_id,
                'photo': photo_file_id,
                'parse_mode': 'HTML'
            }

            # Добавляем caption только если он есть и не слишком длинный
            if caption:
                # Обрезаем caption если слишком длинный (максимум 1024 символа для Telegram)
                if len(caption) > 1024:
                    caption = caption[:1020] + "..."
                payload['caption'] = caption

            if reply_markup:
                payload['reply_markup'] = json.dumps(reply_markup)

            session = TelegramSyncManager.create_session_with_retry()
            response = session.post(url, json=payload, timeout=60)

            # Логируем ответ
            logger.info(f"Response status: {response.status_code}")
            logger.info(f"Response text: {response.text}")

            response.raise_for_status()
            result = response.json()

            if result.get('ok'):
                logger.info(f"✅ Photo sent to channel {chat_id}")
                return True
            else:
                logger.error(f"❌ Telegram API error: {result.get('description')}")
                return False

        except Exception as e:
            logger.error(f"Error sending photo to channel {chat_id}: {e}")
            return False

    @staticmethod
    def send_video_to_channel(chat_id, video_file_id, caption, reply_markup=None):
        """Синхронная отправка видео в канал"""
        try:
            url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/sendVideo"

            payload = {
                'chat_id': chat_id,
                'video': video_file_id,
                'caption': caption,
                'parse_mode': 'HTML',
                'supports_streaming': True
            }

            if reply_markup:
                # reply_markup уже словарь, не нужно преобразовывать
                payload['reply_markup'] = json.dumps(reply_markup)

            session = TelegramSyncManager.create_session_with_retry()
            response = session.post(url, json=payload, timeout=120)
            response.raise_for_status()
            logger.info(f"Video sent to channel {chat_id}")
            return True

        except Exception as e:
            logger.error(f"Error sending video to channel {chat_id}: {e}")
            return False

    @staticmethod
    def send_message_to_channel(chat_id, text, reply_markup=None):
        """Синхронная отправка текстового сообщения в канал"""
        try:
            url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/sendMessage"

            # Логируем текст для отладки
            logger.info(f"📤 Sending message to {chat_id}, length: {len(text)}")
            logger.info(f"📤 Text sample: {text[:50]}...")
            logger.info(f"📤 Contains emoji: {'🎉' in text}")

            payload = {
                'chat_id': chat_id,
                'text': text,
                'parse_mode': 'HTML'  # Важно: HTML для форматирования
            }

            if reply_markup:
                payload['reply_markup'] = json.dumps(reply_markup, ensure_ascii=False)  # ensure_ascii=False для emoji

            session = TelegramSyncManager.create_session_with_retry()
            response = session.post(url, json=payload, timeout=30)

            logger.info(f"📤 Response status: {response.status_code}")

            response.raise_for_status()
            result = response.json()

            if result.get('ok'):
                logger.info(f"✅ Message sent to channel {chat_id}")
                return True
            else:
                logger.error(f"❌ Telegram API error: {result.get('description')}")
                return False

        except Exception as e:
            logger.error(f"❌ Error sending message to channel {chat_id}: {e}")
            return False

    @staticmethod
    def pin_chat_message(chat_id, message_id):
        """Синхронное закрепление сообщения"""
        try:
            url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/pinChatMessage"

            payload = {
                'chat_id': chat_id,
                'message_id': message_id
            }

            response = requests.post(url, json=payload, timeout=10)
            response.raise_for_status()
            logger.info(f"Message {message_id} pinned in channel {chat_id}")
            return True

        except Exception as e:
            logger.error(f"Error pinning message in channel {chat_id}: {e}")
            return False

    @staticmethod
    def check_bot_permissions(chat_id):
        """Проверяет права бота в канале/чате"""
        try:
            url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/getChat"
            payload = {
                'chat_id': chat_id
            }

            session = TelegramSyncManager.create_session_with_retry()
            response = session.post(url, json=payload, timeout=10)
            response.raise_for_status()
            result = response.json()

            if result['ok']:
                # Для каналов проверяем что бот администратор
                chat = result['result']
                if chat.get('type') == 'channel':
                    # Получаем информацию об администраторах
                    url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/getChatAdministrators"
                    admin_response = session.post(url, json={'chat_id': chat_id}, timeout=10)
                    admin_response.raise_for_status()
                    admins_result = admin_response.json()

                    if admins_result['ok']:
                        bot_username = Config.BOT_USERNAME
                        for admin in admins_result['result']:
                            if admin['user']['username'] == bot_username:
                                # Проверяем что бот может отправлять сообщения
                                can_post = admin.get('can_post_messages', False)
                                can_edit = admin.get('can_edit_messages', False)
                                logger.info(
                                    f"Bot permissions in channel {chat_id}: can_post={can_post}, can_edit={can_edit}")
                                return can_post and can_edit

                # Для групп и других чатов возвращаем True (упрощенно)
                return True

            return False

        except Exception as e:
            logger.error(f"Error checking bot permissions for {chat_id}: {e}")
            return False

    @staticmethod
    def get_bot_info():
        """Получает информацию о боте"""
        try:
            url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/getMe"
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            result = response.json()

            if result['ok']:
                bot_info = result['result']
                Config.BOT_USERNAME = bot_info['username']  # Сохраняем username
                logger.info(f"Bot info: {bot_info['username']} (ID: {bot_info['id']})")
                return bot_info
            return None

        except Exception as e:
            logger.error(f"Error getting bot info: {e}")
            return None