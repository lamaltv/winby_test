import logging
from database import db

logger = logging.getLogger(__name__)

class UserManager:
    @staticmethod
    def get_or_create_user(telegram_id, username=None, first_name=None, last_name=None):
        """Получает или создает пользователя в БД"""
        conn = db.get_connection()
        if not conn:
            return None

        cursor = conn.cursor(dictionary=True)
        try:
            # Проверяем существование пользователя
            cursor.execute(
                'SELECT * FROM users WHERE telegram_id = %s',
                (telegram_id,)
            )
            user = cursor.fetchone()

            if not user:
                # Создаем нового пользователя
                cursor.execute('''
                            INSERT INTO users (telegram_id, username, first_name, last_name, is_organizer)
                            VALUES (%s, %s, %s, %s, FALSE)
                        ''', (telegram_id, username, first_name, last_name))
                conn.commit()
                user_id = cursor.lastrowid

                # Получаем созданного пользователя
                cursor.execute('SELECT * FROM users WHERE id = %s', (user_id,))
                user = cursor.fetchone()
            else:
                # Обновляем last_active для существующего пользователя
                cursor.execute('''
                            UPDATE users 
                            SET last_active = CURRENT_TIMESTAMP 
                            WHERE id = %s
                        ''', (user['id'],))
                conn.commit()

            return user

        except Exception as e:
            logger.error(f"Error in get_or_create_user: {e}")
            return None
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def set_organizer_status(telegram_id, is_organizer=True):
        """Устанавливает статус организатора"""
        conn = db.get_connection()
        if not conn:
            return False

        cursor = conn.cursor()
        try:
            cursor.execute('''
                        UPDATE users 
                        SET is_organizer = %s 
                        WHERE telegram_id = %s
                    ''', (is_organizer, telegram_id))
            conn.commit()
            success = cursor.rowcount > 0
            logger.info(f"Set organizer status for {telegram_id}: {is_organizer}, success: {success}")
            return success
        except Exception as e:
            logger.error(f"Error setting organizer status: {e}")
            return False
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def update_user_last_active(user_id):
        """Обновляет время последней активности пользователя"""
        conn = db.get_connection()
        if not conn:
            return False

        cursor = conn.cursor()
        try:
            cursor.execute('''
                    UPDATE users 
                    SET last_active = CURRENT_TIMESTAMP 
                    WHERE id = %s
                ''', (user_id,))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"Error updating user last active: {e}")
            return False
        finally:
            cursor.close()
            conn.close()