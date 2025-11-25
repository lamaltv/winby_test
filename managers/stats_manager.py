import logging
from database import db

logger = logging.getLogger(__name__)

class UserStatsManager:
    @staticmethod
    def get_user_stats(user_id):
        """Получает базовую статистику пользователя"""
        conn = db.get_connection()
        if not conn:
            return None

        cursor = conn.cursor(dictionary=True)
        try:
            # БАЗОВАЯ статистика
            cursor.execute('''
                        SELECT 
                            COUNT(r.id) as total_raffles,
                            COUNT(DISTINCT c.id) as total_channels
                        FROM users u
                        LEFT JOIN raffles r ON u.id = r.user_id
                        LEFT JOIN channels c ON u.id = c.user_id
                        WHERE u.id = %s
                    ''', (user_id,))

            stats = cursor.fetchone()

            # Активные розыгрыши
            cursor.execute('''
                        SELECT COUNT(*) as active_raffles 
                        FROM raffles 
                        WHERE user_id = %s AND is_active = TRUE
                    ''', (user_id,))
            active_stats = cursor.fetchone()

            # Продано билетов
            cursor.execute('''
                        SELECT COALESCE(SUM(sold_tickets), 0) as total_tickets_sold
                        FROM tickets 
                        WHERE raffle_id IN (SELECT id FROM raffles WHERE user_id = %s)
                    ''', (user_id,))
            tickets_stats = cursor.fetchone()

            stats['active_raffles'] = active_stats['active_raffles']
            stats['total_tickets_sold'] = tickets_stats['total_tickets_sold']
            stats['total_revenue'] = 0  # Временно 0

            return stats

        except Exception as e:
            logger.error(f"Error getting user stats: {e}")
            return None
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def get_user_raffles(user_id, limit=10):
        """Получает последние розыгрыши пользователя"""
        conn = db.get_connection()
        if not conn:
            return []

        cursor = conn.cursor(dictionary=True)
        try:
            # ОБНОВЛЕННЫЙ запрос
            cursor.execute('''
                        SELECT 
                            r.*,
                            COUNT(t.id) as tickets_sold
                        FROM raffles r
                        LEFT JOIN tickets t ON r.id = t.raffle_id AND t.is_sold = TRUE
                        WHERE r.user_id = %s
                        GROUP BY r.id
                        ORDER BY r.created_at DESC
                        LIMIT %s
                    ''', (user_id, limit))

            return cursor.fetchall()

        except Exception as e:
            logger.error(f"Error getting user raffles: {e}")
            return []
        finally:
            cursor.close()
            conn.close()