import logging
import threading
import time
from datetime import datetime

from config import Config
from database import db
from managers.post_manager import RafflePostManager
from managers.telegram_sync_manager import TelegramSyncManager

logger = logging.getLogger(__name__)

class ScheduleManager:
    @staticmethod
    def schedule_raffle_post(raffle_id, channel_id, post_text, scheduled_time):
        """Сохраняет отложенную публикацию в базу с поддержкой emoji"""
        conn = db.get_connection()
        if not conn:
            return False

        cursor = conn.cursor()
        try:
            # Логируем текст до сохранения
            logger.info(f"💾 Saving post to DB:")
            logger.info(f"   - Text sample: {post_text[:100]}")
            logger.info(f"   - Contains emoji: {'🎉' in post_text}")

            # Убедимся что текст в правильной кодировке
            if isinstance(post_text, str):
                # Кодируем в UTF-8
                post_text_encoded = post_text.encode('utf-8').decode('utf-8')
            else:
                post_text_encoded = str(post_text)

            cursor.execute('''
                INSERT INTO scheduled_posts (raffle_id, channel_id, post_text, scheduled_time)
                VALUES (%s, %s, %s, %s)
            ''', (raffle_id, channel_id, post_text_encoded, scheduled_time))

            conn.commit()
            logger.info(f"✅ Scheduled post for raffle {raffle_id} in channel {channel_id} at {scheduled_time}")
            return True

        except Exception as e:
            logger.error(f"❌ Error scheduling post: {e}")
            conn.rollback()
            return False
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def get_pending_posts():
        """Получает все ожидающие публикации"""
        conn = db.get_connection()
        if not conn:
            return []

        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute('''
                SELECT sp.*, r.media_file_id, r.media_type, r.title
                FROM scheduled_posts sp
                JOIN raffles r ON sp.raffle_id = r.id
                WHERE sp.is_sent = FALSE
                ORDER BY sp.scheduled_time ASC
            ''')
            all_posts = cursor.fetchall()

            # Проверяем emoji после чтения из базы
            ready_posts = []
            for post in all_posts:
                scheduled_time = post['scheduled_time']
                post_text = post['post_text']

                # Логируем состояние текста после чтения из базы
                logger.info(f"📖 Read from DB - Contains emoji: {'🎉' in str(post_text)}")
                logger.info(f"📖 Text sample: {str(post_text)[:50]}")

                # Преобразуем время если нужно
                if isinstance(scheduled_time, str):
                    try:
                        scheduled_time = datetime.fromisoformat(scheduled_time.replace('Z', '+00:00'))
                    except:
                        # Если не получается преобразовать, считаем пост готовым
                        ready_posts.append(post)
                        continue

                # Проверяем что время наступило
                if scheduled_time <= datetime.now():
                    ready_posts.append(post)

            logger.info(f"📋 Found {len(ready_posts)} ready posts out of {len(all_posts)} total")
            return ready_posts

        except Exception as e:
            logger.error(f"Error getting pending posts: {e}")
            return []
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def send_scheduled_post_to_channel(raffle_id, channel_id, post_text):
        """Отправляет запланированный пост в канал"""
        try:
            logger.info(f"🚀 SENDING scheduled post for raffle {raffle_id} to channel {channel_id}")

            # Логируем текст для отладки emoji
            logger.info(f"📝 Post text sample: {post_text[:100]}...")
            logger.info(f"📝 Post contains emoji: {'🎉' in post_text}")

            bot_username = Config.BOT_USERNAME
            keyboard = {
                'inline_keyboard': [[
                    {
                        'text': '🎫 УЧАСТВОВАТЬ',  # Emoji в кнопке
                        'url': f'https://t.me/{bot_username}?start=raffle_{raffle_id}'
                    },
                    {
                        'text': 'ℹ️ ПОДРОБНЕЕ',  # Emoji в кнопке
                        'url': f'https://t.me/{bot_username}?start=details_{raffle_id}'
                    }
                ]]
            }

            # Получаем информацию о розыгрыше для медиа
            conn = db.get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute('SELECT * FROM raffles WHERE id = %s', (raffle_id,))
            raffle = cursor.fetchone()
            cursor.close()
            conn.close()

            # Отправляем медиа с подписью или просто текст
            media_file_id = raffle.get('media_file_id') if raffle else None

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

                    logger.info(f"📤 Media send result: {success}")
                    return success

                except Exception as e:
                    logger.error(f"❌ Error sending media: {e}")
                    # Fallback to text
                    return TelegramSyncManager.send_message_to_channel(
                        chat_id=channel_id,
                        text=post_text,
                        reply_markup=keyboard
                    )
            else:
                # Только текст
                return TelegramSyncManager.send_message_to_channel(
                    chat_id=channel_id,
                    text=post_text,
                    reply_markup=keyboard
                )

        except Exception as e:
            logger.error(f"💥 Error in send_scheduled_post_to_channel: {e}")
            return False

    @staticmethod
    def mark_post_as_sent(post_id):
        """Помечает пост как отправленный"""
        conn = db.get_connection()
        if not conn:
            return False

        cursor = conn.cursor()
        try:
            cursor.execute('''
                UPDATE scheduled_posts 
                SET is_sent = TRUE, sent_at = NOW() 
                WHERE id = %s
            ''', (post_id,))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"Error marking post as sent: {e}")
            conn.rollback()
            return False
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def process_scheduled_posts():
        """Обрабатывает запланированные посты и завершает розыгрыши"""
        try:
            logger.info("🔄 ===== STARTING SCHEDULER PROCESSING =====")

            # 1. Обрабатываем отложенные посты
            pending_posts = ScheduleManager.get_pending_posts()
            logger.info(f"📋 Found {len(pending_posts)} posts ready for publication")

            success_count = 0
            fail_count = 0

            for post in pending_posts:
                try:
                    logger.info(f"🎯 Processing post {post['id']} for raffle {post['raffle_id']}...")

                    success = RafflePostManager.send_scheduled_post_to_channel(
                        post['raffle_id'],
                        post['channel_id'],
                        post['post_text']
                    )

                    if success:
                        if ScheduleManager.mark_post_as_sent(post['id']):
                            success_count += 1
                            logger.info(f"✅ SUCCESS: Post {post['id']} sent and marked as sent")
                        else:
                            fail_count += 1
                            logger.error(f"❌ FAILED to mark post {post['id']} as sent")
                    else:
                        fail_count += 1
                        logger.error(f"❌ FAILED to send post {post['id']}")

                except Exception as e:
                    fail_count += 1
                    logger.error(f"💥 ERROR processing post {post['id']}: {e}")

            logger.info(f"📤 POSTS PROCESSING: {success_count} successful, {fail_count} failed")

            # 2. 🔥 АВТОМАТИЧЕСКИ ЗАВЕРШАЕМ РОЗЫГРЫШИ С ИСТЕКШЕЙ ДАТОЙ
            logger.info("🕒 Checking for expired raffles to finish...")
            from managers.raffle_manager import RaffleManager
            finish_results = RaffleManager.auto_finish_expired_raffles()

            logger.info(
                f"🎯 RAFFLE FINISHING: {finish_results.get('successful', 0)} successful, {finish_results.get('failed', 0)} failed")

            # 3. Суммируем результаты
            total_processed = success_count + finish_results.get('successful', 0)
            total_failed = fail_count + finish_results.get('failed', 0)

            logger.info(f"🎉 SCHEDULER COMPLETE: {total_processed} total successful, {total_failed} total failed")

        except Exception as e:
            logger.error(f"💥 CRITICAL ERROR in process_scheduled_posts: {e}")

    @staticmethod
    def start_scheduler():
        """Запускает планировщик в отдельном потоке"""
        def scheduler_loop():
            while True:
                try:
                    ScheduleManager.process_scheduled_posts()
                    time.sleep(60)  # Проверяем каждую минуту
                except Exception as e:
                    logger.error(f"Scheduler error: {e}")
                    time.sleep(60)

        scheduler_thread = threading.Thread(target=scheduler_loop)
        scheduler_thread.daemon = True
        scheduler_thread.start()
        logger.info("✅ Scheduler started")