import json
import random
import logging
from datetime import datetime

from database import db

logger = logging.getLogger(__name__)

class TicketManager:
    @staticmethod
    def generate_winning_tickets(raffle_id, places, total_tickets):
        from .raffle_manager import RaffleManager
        """Создает зашифрованные победные билеты (БЕЗ создания билетов в tickets)"""
        conn = db.get_connection()
        if not conn:
            logger.error("No database connection in generate_winning_tickets")
            return False

        cursor = conn.cursor()

        try:
            # Загружаем слова для шифрования
            try:
                with open('random_words.txt', 'r', encoding='utf-8') as f:
                    words = [line.strip() for line in f if line.strip()]
            except FileNotFoundError:
                words = ['secret', 'raffle', 'prize', 'winner', 'lucky', 'ticket']

            # ПРОВЕРЯЕМ что total_tickets достаточно для количества призов
            if total_tickets < len(places):
                logger.error(f"Not enough tickets ({total_tickets}) for places ({len(places)})")

                # ВМЕСТО ВЫБРОСА ОШИБКИ - корректируем количество призов
                logger.warning(f"Adjusting prizes count to match available tickets")

                # Ограничиваем количество призов количеством билетов
                adjusted_places = places[:total_tickets]
                logger.info(f"Using only {len(adjusted_places)} prizes instead of {len(places)}")
                places = adjusted_places

            # Если после корректировки нет призов - возвращаем ошибку
            if not places:
                logger.error("No prizes available after adjustment")
                return False

            # ВАЖНО: БИЛЕТЫ УЖЕ СОЗДАНЫ В create_tickets_table!
            # Просто выбираем случайные номера из существующих билетов
            winning_numbers = random.sample(range(1, total_tickets + 1), len(places))

            for i, place in enumerate(places):
                ticket_number = winning_numbers[i]
                ticket_text = f"R{raffle_id:04d}T{ticket_number:06d}"
                key = random.choice(words)
                encrypted = RaffleManager.simple_encrypt(ticket_text, key)

                cursor.execute('''
                        INSERT INTO winner_tickets (raffle_id, place, ticket_number, encrypted_number)
                        VALUES (%s, %s, %s, %s)
                    ''', (raffle_id, place, ticket_number, encrypted))

                logger.info(f"Created winning ticket for place {place}: {ticket_text} -> {encrypted[:20]}...")

            conn.commit()
            return True

        except Exception as e:
            logger.error(f"Error generating winning tickets: {e}")
            conn.rollback()
            return False
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def buy_ticket(raffle_id, buyer_telegram_id, buyer_username, buyer_first_name, ticket_price=0):
        """Покупка билета - ПЕРЕНАПРАВЛЯЕМ на новую функцию"""
        return TicketManager.buy_random_ticket(
            raffle_id,
            buyer_telegram_id,
            buyer_username,
            buyer_first_name,
            ticket_price
        )

    @staticmethod
    def buy_random_ticket(raffle_id, buyer_telegram_id, buyer_username, buyer_first_name, ticket_price=0):
        """Покупает случайный свободный билет"""
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)

        try:
            # Получаем данные о розыгрыше
            cursor.execute('''
                        SELECT tickets_data, total_tickets, sold_tickets 
                        FROM tickets 
                        WHERE raffle_id = %s
                    ''', (raffle_id,))
            result = cursor.fetchone()

            if not result:
                return {'success': False, 'error': 'Розыгрыш не найден'}

            tickets_data = json.loads(result['tickets_data'])
            total_tickets = result['total_tickets']
            sold_tickets = result['sold_tickets']

            # Находим свободные билеты
            free_tickets = [num for num, user_id in tickets_data.items() if user_id is None]

            if not free_tickets:
                return {'success': False, 'error': 'Все билеты проданы'}

            # Выбираем случайный свободный билет
            ticket_number = random.choice(free_tickets)

            # Обновляем JSON - записываем пользователя
            tickets_data[ticket_number] = {
                'user_id': buyer_telegram_id,
                'username': buyer_username,
                'first_name': buyer_first_name,
                'purchased_at': datetime.now().isoformat(),
                'price': ticket_price
            }

            # Обновляем базу данных
            updated_json = json.dumps(tickets_data, ensure_ascii=False)
            cursor.execute('''
                        UPDATE tickets 
                        SET tickets_data = %s, sold_tickets = sold_tickets + 1
                        WHERE raffle_id = %s
                    ''', (updated_json, raffle_id))

            conn.commit()

            logger.info(f"Ticket #{ticket_number} sold to user {buyer_username} for raffle {raffle_id}")

            return {
                'success': True,
                'ticket': {
                    'ticket_number': int(ticket_number),
                    'raffle_id': raffle_id
                }
            }

        except Exception as e:
            conn.rollback()
            logger.error(f"Error buying ticket: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def create_tickets_table(raffle_id, total_tickets):
        """Создает таблицу билетов с JSON данными"""
        conn = db.get_connection()
        if not conn:
            return False

        cursor = conn.cursor()
        try:
            # Создаем JSON структуру: { "1": null, "2": null, ..., "500": null }
            tickets_data = {}
            for ticket_number in range(1, total_tickets + 1):
                tickets_data[str(ticket_number)] = None  # null означает свободный билет

            # Конвертируем в JSON строку
            tickets_json = json.dumps(tickets_data, ensure_ascii=False)

            cursor.execute('''
                        INSERT INTO tickets (raffle_id, tickets_data, total_tickets, sold_tickets)
                        VALUES (%s, %s, %s, 0)
                    ''', (raffle_id, tickets_json, total_tickets))

            conn.commit()
            logger.info(f"Created JSON tickets for raffle {raffle_id}: {total_tickets} tickets")
            return True

        except Exception as e:
            logger.error(f"Error creating JSON tickets: {e}")
            conn.rollback()
            return False
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def get_raffle_tickets(raffle_id, limit=50, page=1):
        """Получает билеты розыгрыша с пагинацией"""
        conn = db.get_connection()
        if not conn:
            return []

        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute('SELECT tickets_data FROM tickets WHERE raffle_id = %s', (raffle_id,))
            result = cursor.fetchone()

            if not result:
                return []

            tickets_data = json.loads(result['tickets_data'])

            # Преобразуем в список и сортируем по номеру
            tickets_list = []
            for ticket_number, user_data in tickets_data.items():
                tickets_list.append({
                    'ticket_number': int(ticket_number),
                    'user_data': user_data,
                    'is_sold': user_data is not None
                })

            # Сортируем по номеру билета
            tickets_list.sort(key=lambda x: x['ticket_number'])

            # Пагинация
            start_idx = (page - 1) * limit
            end_idx = start_idx + limit

            return tickets_list[start_idx:end_idx]

        except Exception as e:
            logger.error(f"Error getting raffle tickets: {e}")
            return []
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def get_available_tickets_count(raffle_id):
        """Получает количество свободных билетов"""
        conn = db.get_connection()
        if not conn:
            return 0

        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute('SELECT total_tickets, sold_tickets FROM tickets WHERE raffle_id = %s', (raffle_id,))
            result = cursor.fetchone()

            if not result:
                return 0

            return result['total_tickets'] - result['sold_tickets']

        except Exception as e:
            logger.error(f"Error counting available tickets: {e}")
            return 0
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def get_user_tickets(user_telegram_id):
        """Получает все билеты пользователя"""
        conn = db.get_connection()
        if not conn:
            return []

        cursor = conn.cursor(dictionary=True)
        try:
            # Получаем все розыгрыши с билетами
            cursor.execute('''
                    SELECT t.raffle_id, t.tickets_data, r.title 
                    FROM tickets t
                    JOIN raffles r ON t.raffle_id = r.id
                    WHERE r.is_active = TRUE
                ''')
            all_raffles = cursor.fetchall()

            user_tickets = []
            for raffle in all_raffles:
                tickets_data = json.loads(raffle['tickets_data'])

                for ticket_number, user_data in tickets_data.items():
                    if user_data and user_data.get('user_id') == user_telegram_id:
                        user_tickets.append({
                            'ticket_number': int(ticket_number),
                            'raffle_id': raffle['raffle_id'],
                            'title': raffle['title']
                        })

            return user_tickets

        except Exception as e:
            logger.error(f"Error getting user tickets: {e}")
            return []
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def add_more_tickets(raffle_id, additional_tickets):
        from .raffle_manager import RaffleManager
        """Добавление билетов для неограниченного розыгрыша"""
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)

        try:
            # Получаем информацию о розыгрыше
            cursor.execute('SELECT * FROM raffles WHERE id = %s', (raffle_id,))
            raffle = cursor.fetchone()

            if not raffle or raffle['ticket_type'] != 'unlimited':
                return {'success': False, 'error': 'Розыгрыш не найден или не поддерживает добавление билетов'}

            # Получаем текущее количество билетов из НОВОЙ таблицы
            cursor.execute('''
                    SELECT COALESCE(MAX(ticket_number), 0) as max_number 
                    FROM tickets WHERE raffle_id = %s
                ''', (raffle_id,))
            current_max = cursor.fetchone()['max_number']

            # Создаем дополнительные билеты в таблице tickets
            new_ticket_range_start = current_max + 1
            new_ticket_range_end = current_max + additional_tickets

            # Добавляем новые билеты в таблицу
            for ticket_number in range(new_ticket_range_start, new_ticket_range_end + 1):
                cursor.execute('''
                        INSERT INTO tickets (raffle_id, ticket_number, is_sold)
                        VALUES (%s, %s, FALSE)
                    ''', (raffle_id, ticket_number))

            # Загружаем слова для шифрования
            try:
                with open('random_words.txt', 'r', encoding='utf-8') as f:
                    words = [line.strip() for line in f if line.strip()]
            except FileNotFoundError:
                words = ['secret', 'raffle', 'prize', 'winner', 'lucky', 'ticket']

            # Выбираем 10 случайных номеров из нового диапазона
            new_winning_numbers = random.sample(
                range(new_ticket_range_start, new_ticket_range_end + 1),
                10
            )

            # Получаем следующий номер места для призов
            cursor.execute('''
                    SELECT COALESCE(MAX(place), 0) as max_place 
                    FROM winner_tickets WHERE raffle_id = %s
                ''', (raffle_id,))
            next_place = cursor.fetchone()['max_place'] + 1

            # Создаем новые победные билеты
            for i, ticket_number in enumerate(new_winning_numbers):
                place = next_place + i
                ticket_text = f"R{raffle_id:04d}T{ticket_number:06d}"
                key = random.choice(words)
                encrypted = RaffleManager.simple_encrypt(ticket_text, key)

                cursor.execute('''
                        INSERT INTO winner_tickets (raffle_id, place, ticket_number, encrypted_number)
                        VALUES (%s, %s, %s, %s)
                    ''', (raffle_id, place, ticket_number, encrypted))

                logger.info(f"Added additional winning ticket for place {place}: {ticket_text}")

            conn.commit()
            return {'success': True, 'message': f'Добавлено {additional_tickets} билетов и 10 победных'}

        except Exception as e:
            conn.rollback()
            logger.error(f"Error adding more tickets: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            cursor.close()
            conn.close()