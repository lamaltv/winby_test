import asyncio
import json
import random
import logging

from datetime import datetime

import requests

from config import Config
from database import db

from .ticket_manager import TicketManager

logger = logging.getLogger(__name__)

class RaffleManager:
    @staticmethod
    async def create_raffle(application, user_id, raffle_data, prizes_data):
        """Создание розыгрыша с победными билетами"""
        conn = db.get_connection()
        if not conn:
            logger.error("Database connection failed in create_raffle")
            return None

        cursor = conn.cursor()

        try:
            logger.info(f"Creating raffle for user {user_id}")

            # Обрабатываем медиа файл
            media_file = raffle_data.get('media_file')
            media_file_id = None
            media_message_id = None

            if media_file and media_file.filename:
                media_file_id, media_message_id = await RaffleManager.upload_media_to_telegram(
                    application, media_file, raffle_data['media_type']
                )

            # Преобразуем даты
            start_date = None
            end_date = None
            if raffle_data.get('start_date'):
                start_date = datetime.fromisoformat(raffle_data['start_date'].replace('Z', '+00:00'))
            if raffle_data.get('end_date'):
                end_date = datetime.fromisoformat(raffle_data['end_date'].replace('Z', '+00:00'))

            # Получаем параметры билетов
            ticket_type = raffle_data.get('ticket_type', 'limited')
            max_tickets = int(raffle_data.get('max_tickets', 100)) if raffle_data.get('max_tickets') else None
            predicted_tickets = int(raffle_data.get('predicted_tickets', 100)) if raffle_data.get(
                'predicted_tickets') else None
            ticket_price = float(raffle_data.get('ticket_price', 0))

            # Создаем розыгрыш
            cursor.execute('''
                                INSERT INTO raffles (user_id, title, description, media_type, media_file_id, media_message_id,
                                                   start_date, end_date, max_tickets, predicted_tickets, ticket_price, ticket_type)
                                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ''', (
                user_id, raffle_data['title'], raffle_data['description'],
                raffle_data['media_type'], media_file_id, media_message_id,
                start_date, end_date, max_tickets, predicted_tickets, ticket_price, ticket_type
            ))

            raffle_id = cursor.lastrowid
            logger.info(f"Raffle created with ID: {raffle_id}")

            # СНАЧАЛА коммитим создание розыгрыша
            conn.commit()

            # ОПРЕДЕЛЯЕМ общее количество билетов
            if raffle_data['ticket_type'] == 'limited':
                total_tickets = int(raffle_data['max_tickets'])
            else:
                total_tickets = int(raffle_data['predicted_tickets'])

            # СОЗДАЕМ ТАБЛИЦУ БИЛЕТОВ (только один раз!)
            if not TicketManager.create_tickets_table(raffle_id, total_tickets):
                raise Exception("Failed to create tickets table")

            # ДОБАВЛЯЕМ ПРИЗЫ
            for prize in prizes_data:
                cursor.execute('''
                                    INSERT INTO prizes (raffle_id, place, prize_name, prize_description)
                                    VALUES (%s, %s, %s, %s)
                                ''',
                               (raffle_id, prize['place'], prize['prize_name'], prize.get('prize_description', '')))

            # СОЗДАЕМ ПОБЕДНЫЕ БИЛЕТЫ (используем уже созданные билеты)
            places = [prize['place'] for prize in prizes_data]
            success = TicketManager.generate_winning_tickets(raffle_id, places, total_tickets)

            if not success:
                raise Exception("Failed to generate winning tickets")

            conn.commit()
            logger.info(f"Raffle {raffle_id} successfully created with {total_tickets} tickets")
            return raffle_id

        except Exception as e:
            logger.error(f"Error creating raffle: {e}")
            conn.rollback()
            return None
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def create_raffle_sync(user_id, raffle_data, prizes_data):
        from .telegram_sync_manager import TelegramSyncManager
        from .ticket_manager import TicketManager
        """Создание розыгрыша с победными билетами"""
        conn = db.get_connection()
        if not conn:
            logger.error("Database connection failed in create_raffle_sync")
            return None

        cursor = conn.cursor()
        try:
            logger.info(f"Creating raffle for user {user_id}")

            # Обрабатываем медиа файл - ЗАГРУЖАЕМ В STORAGE-КАНАЛ
            media_file = raffle_data.get('media_file')
            media_file_id = None
            media_message_id = None

            if media_file and media_file.filename:
                media_file_id, media_message_id = TelegramSyncManager.upload_media_to_storage(
                    media_file, raffle_data['media_type']
                )
                logger.info(f"Media uploaded: file_id={media_file_id}, message_id={media_message_id}")

            # Преобразуем даты
            start_date = None
            end_date = None
            if raffle_data.get('start_date'):
                start_date = datetime.fromisoformat(raffle_data['start_date'].replace('Z', '+00:00'))
            if raffle_data.get('end_date'):
                end_date = datetime.fromisoformat(raffle_data['end_date'].replace('Z', '+00:00'))

            # Получаем параметры билетов
            ticket_type = raffle_data.get('ticket_type', 'limited')
            max_tickets = int(raffle_data.get('max_tickets', 100)) if raffle_data.get('max_tickets') else None
            predicted_tickets = int(raffle_data.get('predicted_tickets', 100)) if raffle_data.get(
                'predicted_tickets') else None
            ticket_price = float(raffle_data.get('ticket_price', 0))

            # Создаем розыгрыш
            cursor.execute('''
                    INSERT INTO raffles (user_id, title, description, media_type, media_file_id, media_message_id,
                                       start_date, end_date, max_tickets, predicted_tickets, ticket_price, ticket_type)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ''', (
                user_id, raffle_data['title'], raffle_data['description'],
                raffle_data['media_type'], media_file_id, media_message_id,
                start_date, end_date, max_tickets, predicted_tickets, ticket_price, ticket_type
            ))

            raffle_id = cursor.lastrowid
            logger.info(f"Raffle created with ID: {raffle_id}")

            # СНАЧАЛА коммитим создание розыгрыша
            conn.commit()

            # ОПРЕДЕЛЯЕМ общее количество билетов
            if raffle_data['ticket_type'] == 'limited':
                total_tickets = int(raffle_data['max_tickets'])
            else:
                total_tickets = int(raffle_data['predicted_tickets'])

            logger.info(f"Total tickets for raffle {raffle_id}: {total_tickets}")

            # СОЗДАЕМ ТАБЛИЦУ БИЛЕТОВ (только один раз!)
            if not TicketManager.create_tickets_table(raffle_id, total_tickets):
                raise Exception("Failed to create tickets table")

            # ДОБАВЛЯЕМ ПРИЗЫ и собираем места
            prize_places = []
            logger.info(f"Processing prizes data: {prizes_data}")

            for prize in prizes_data:
                try:
                    # Проверяем структуру приза
                    if 'from_place' in prize and 'to_place' in prize:
                        # Старая структура с диапазонами
                        from_place = prize['from_place']
                        to_place = prize['to_place']

                        logger.info(f"Processing prize range: {from_place} to {to_place}")

                        for place in range(from_place, to_place + 1):
                            prize_places.append(place)
                            cursor.execute('''
                                    INSERT INTO prizes (raffle_id, place, prize_name, prize_description)
                                    VALUES (%s, %s, %s, %s)
                                ''', (raffle_id, place, prize['prize_name'], prize.get('prize_description', '')))

                    elif 'place' in prize:
                        # Новая структура с конкретными местами
                        place = prize['place']
                        prize_places.append(place)
                        cursor.execute('''
                                INSERT INTO prizes (raffle_id, place, prize_name, prize_description)
                                VALUES (%s, %s, %s, %s)
                            ''', (raffle_id, place, prize['prize_name'], prize.get('prize_description', '')))
                        logger.info(f"Processing single prize place: {place}")

                    else:
                        logger.warning(f"Invalid prize structure: {prize}")
                        continue

                except Exception as e:
                    logger.error(f"Error processing prize {prize}: {e}")
                    continue

            logger.info(f"Created {len(prize_places)} prize entries for raffle {raffle_id}")

            # СОЗДАЕМ ПОБЕДНЫЕ БИЛЕТЫ (используем уже созданные билеты)
            success = TicketManager.generate_winning_tickets(raffle_id, prize_places, total_tickets)

            if not success:
                logger.error("Failed to generate winning tickets")
                # НЕ ВЫБРАСЫВАЕМ ОШИБКУ - продолжаем создание розыгрыша без победных билетов
                logger.warning("Continuing raffle creation without winning tickets")

            # Сохраняем media_message_id в базе для последующего удаления
            if media_message_id:
                cursor.execute('''
                        UPDATE raffles 
                        SET media_message_id = %s 
                        WHERE id = %s
                    ''', (media_message_id, raffle_id))

            conn.commit()
            logger.info(f"Raffle {raffle_id} successfully created with {total_tickets} tickets")
            return raffle_id

        except Exception as e:
            logger.error(f"Error creating raffle: {e}")
            conn.rollback()
            return None
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def finish_raffle(raffle_id):
        """Завершение розыгрыша и определение победителей (ОБНОВЛЕННАЯ ВЕРСИЯ)"""
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)

        try:
            # Получаем информацию о розыгрыше
            cursor.execute('''
                SELECT r.*, u.telegram_id as owner_telegram_id, u.username as owner_username
                FROM raffles r
                JOIN users u ON r.user_id = u.id
                WHERE r.id = %s
            ''', (raffle_id,))
            raffle = cursor.fetchone()

            if not raffle:
                return {'success': False, 'error': 'Розыгрыш не найден'}

            if raffle['is_finished']:
                return {'success': False, 'error': 'Розыгрыш уже завершен'}

            # Получаем победные билеты
            cursor.execute('''
                SELECT wt.*, p.prize_name 
                FROM winner_tickets wt
                LEFT JOIN prizes p ON wt.raffle_id = p.raffle_id AND wt.place = p.place
                WHERE wt.raffle_id = %s
                ORDER BY wt.place
            ''', (raffle_id,))
            winning_tickets = cursor.fetchall()

            # Получаем данные о билетах из JSON
            cursor.execute('SELECT tickets_data FROM tickets WHERE raffle_id = %s', (raffle_id,))
            tickets_result = cursor.fetchone()

            if not tickets_result:
                return {'success': False, 'error': 'Данные о билетах не найдены'}

            tickets_data = json.loads(tickets_result['tickets_data'])

            # Загружаем слова для дешифровки
            try:
                with open('random_words.txt', 'r', encoding='utf-8') as f:
                    words = [line.strip() for line in f if line.strip()]
            except FileNotFoundError:
                words = ['secret', 'raffle', 'prize', 'winner', 'lucky', 'ticket']

            winners = []

            for winning_ticket in winning_tickets:
                # Пробуем дешифровать с разными ключами
                decrypted_number = None
                for key in words:
                    try:
                        decrypted = RaffleManager.simple_decrypt(winning_ticket['encrypted_number'], key)
                        if decrypted.startswith(f"R{raffle_id:04d}T"):
                            decrypted_number = int(decrypted.split('T')[1])
                            break
                    except:
                        continue

                if decrypted_number:
                    # Ищем покупателя этого билета в JSON данных
                    ticket_key = str(decrypted_number)
                    buyer_data = tickets_data.get(ticket_key)

                    if buyer_data and isinstance(buyer_data, dict):
                        # Обновляем информацию о победителе
                        cursor.execute('''
                            UPDATE winner_tickets 
                            SET winner_telegram_id = %s, winner_username = %s, 
                                winner_first_name = %s, drawn_at = CURRENT_TIMESTAMP
                            WHERE id = %s
                        ''', (
                            buyer_data.get('user_id'),
                            buyer_data.get('username'),
                            buyer_data.get('first_name'),
                            winning_ticket['id']
                        ))

                        winners.append({
                            'place': winning_ticket['place'],
                            'prize_name': winning_ticket['prize_name'],
                            'ticket_number': decrypted_number,
                            'winner_telegram_id': buyer_data.get('user_id'),
                            'winner_username': buyer_data.get('username'),
                            'winner_first_name': buyer_data.get('first_name'),
                            'status': 'winner'
                        })

                        logger.info(
                            f"Winner found: place {winning_ticket['place']}, ticket {decrypted_number}, "
                            f"user {buyer_data.get('user_id')}"
                        )
                    else:
                        # Билет не продан
                        logger.warning(
                            f"Winning ticket {decrypted_number} not sold for place {winning_ticket['place']}"
                        )
                        winners.append({
                            'place': winning_ticket['place'],
                            'prize_name': winning_ticket['prize_name'],
                            'ticket_number': decrypted_number,
                            'winner_telegram_id': None,
                            'winner_username': None,
                            'winner_first_name': None,
                            'status': 'not_sold'
                        })

            # Помечаем розыгрыш как завершенный
            cursor.execute('''
                UPDATE raffles 
                SET is_finished = TRUE, finished_at = CURRENT_TIMESTAMP, is_active = FALSE
                WHERE id = %s
            ''', (raffle_id,))

            conn.commit()

            # 🔥 ОТПРАВЛЯЕМ УВЕДОМЛЕНИЯ ПОБЕДИТЕЛЯМ
            successful_notifications = 0
            for winner in winners:
                try:
                    if winner.get('winner_telegram_id') and winner.get('status') == 'winner':
                        winner_message = (
                            f"🎉 <b>ПОЗДРАВЛЯЕМ!</b> 🎉\n\n"
                            f"Ваш билет №{winner['ticket_number']} выиграл {winner['place']} место!\n"
                            f"🏆 <b>Розыгрыш:</b> {raffle['title']}\n"
                            f"🎁 <b>Приз:</b> {winner['prize_name']}\n\n"
                            f"Организатор свяжется с вами для вручения приза!"
                        )

                        # Используем синхронную отправку
                        if RaffleManager.send_telegram_message_sync(winner['winner_telegram_id'], winner_message):
                            successful_notifications += 1
                            logger.info(f"📨 Winner notification sent to {winner['winner_telegram_id']}")
                        else:
                            logger.error(f"❌ Failed to send notification to {winner['winner_telegram_id']}")

                except Exception as e:
                    logger.error(f"Failed to send winner notification: {e}")

            # 🔥 УВЕДОМЛЯЕМ ОРГАНИЗАТОРА
            try:
                sold_winners = [w for w in winners if w.get('status') == 'winner']
                not_sold_winners = [w for w in winners if w.get('status') == 'not_sold']

                organizer_message = (
                    f"🏁 <b>РОЗЫГРЫШ ЗАВЕРШЕН!</b>\n\n"
                    f"🏆 {raffle['title']}\n"
                    f"🆔 ID: #{raffle_id}\n\n"
                    f"📊 <b>РЕЗУЛЬТАТЫ:</b>\n"
                    f"• Всего призовых мест: {len(winning_tickets)}\n"
                    f"• Найдено победителей: {len(sold_winners)}\n"
                    f"• Призы не вручены: {len(not_sold_winners)}\n"
                    f"• Уведомлений отправлено: {successful_notifications}\n\n"
                )

                # Добавляем список победителей
                if sold_winners:
                    organizer_message += "🏆 <b>ПОБЕДИТЕЛИ:</b>\n"
                    for winner in sold_winners:
                        username_display = f"@{winner['winner_username']}" if winner['winner_username'] else winner[
                            'winner_first_name']
                        organizer_message += f"• {winner['place']} место: {username_display} (билет №{winner['ticket_number']})\n"
                    organizer_message += "\n"

                # Добавляем список нераспределенных призов
                if not_sold_winners:
                    organizer_message += "🎁 <b>ПРИЗЫ НЕ РАСПРЕДЕЛЕНЫ:</b>\n"
                    for winner in not_sold_winners:
                        organizer_message += f"• {winner['place']} место: билет №{winner['ticket_number']} не продан\n"
                    organizer_message += "\n"

                organizer_message += "Свяжитесь с победителями для вручения призов! 📞"

                RaffleManager.send_telegram_message_sync(raffle['owner_telegram_id'], organizer_message)
                logger.info(f"📨 Organizer notification sent to {raffle['owner_telegram_id']}")

            except Exception as e:
                logger.error(f"Failed to send organizer notification: {e}")

            # Подсчитываем статистику
            sold_winners_count = len([w for w in winners if w.get('status') == 'winner'])
            not_sold_winners_count = len([w for w in winners if w.get('status') == 'not_sold'])

            return {
                'success': True,
                'winners': winners,
                'sold_winners_count': sold_winners_count,
                'not_sold_winners_count': not_sold_winners_count,
                'notifications_sent': successful_notifications,
                'total_prizes': len(winning_tickets),
                'message': f'Розыгрыш завершен! Найдено {sold_winners_count} победителей из {len(winning_tickets)} призовых мест. {not_sold_winners_count} призовых билетов не продано. Отправлено {successful_notifications} уведомлений.'
            }

        except Exception as e:
            conn.rollback()
            logger.error(f"Error finishing raffle: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            cursor.close()
            conn.close()

    @staticmethod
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
            logger.error(f"Failed to send Telegram message to {chat_id}: {e}")
            return False

    @staticmethod
    def generate_winning_tickets(raffle_id, places, total_tickets):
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
    def simple_encrypt(text, key):
        """Простое шифрование для демонстрации"""
        result = []
        for i, char in enumerate(text):
            key_char = key[i % len(key)]
            encrypted_char = chr((ord(char) + ord(key_char)) % 256)
            result.append(encrypted_char)
        return ''.join(result)

    @staticmethod
    def simple_decrypt(encrypted_text, key):
        """Дешифрование текста"""
        result = []
        for i, char in enumerate(encrypted_text):
            key_char = key[i % len(key)]
            decrypted_char = chr((ord(char) - ord(key_char)) % 256)
            result.append(decrypted_char)
        return ''.join(result)

    @staticmethod
    def delete_media_message_sync(message_id):
        """Синхронное удаление сообщения из storage-канала"""
        try:
            media_channel_id = Config.MEDIA_CHANNEL_ID

            if not media_channel_id or not message_id:
                logger.warning("MEDIA_CHANNEL_ID or message_id not provided")
                return False

            # Синхронное удаление через HTTP API
            delete_url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/deleteMessage"
            payload = {
                'chat_id': media_channel_id,
                'message_id': message_id
            }

            response = requests.post(delete_url, json=payload, timeout=10)

            if response.status_code == 200:
                logger.info(f"✅ Media message {message_id} deleted from storage channel")
                return True
            else:
                logger.error(f"❌ Failed to delete media message {message_id}: {response.text}")
                return False

        except Exception as e:
            logger.error(f"❌ Error deleting media message {message_id}: {e}")
            return False

    @staticmethod
    async def delete_media_message(application, message_id):
        """Асинхронное удаление сообщения (обновленная версия)"""
        try:
            return await asyncio.get_event_loop().run_in_executor(
                None, RaffleManager.delete_media_message_sync, message_id
            )
        except Exception as e:
            logger.error(f"❌ Error in async media deletion: {e}")
            return False

    @staticmethod
    def upload_media_to_telegram_sync(media_file, media_type):
        """Синхронная версия загрузки медиа"""
        # Здесь нужно использовать синхронный HTTP клиент для загрузки в Telegram
        # Или создать временное решение
        try:
            # Временно возвращаем None для медиа
            logger.info(f"Media upload requested for {media_file.filename}")
            return None, None
        except Exception as e:
            logger.error(f"Error in upload_media_to_telegram_sync: {e}")
            return None, None

    @staticmethod
    def auto_finish_expired_raffles():
        """Автоматически завершает розыгрыши с истекшей датой"""
        conn = db.get_connection()
        if not conn:
            return {'success': False, 'error': 'Database connection failed'}

        cursor = conn.cursor(dictionary=True)
        try:
            # Находим активные розыгрыши с истекшей датой
            cursor.execute('''
                SELECT id, title, user_id 
                FROM raffles 
                WHERE is_active = TRUE 
                AND is_finished = FALSE 
                AND end_date IS NOT NULL 
                AND end_date <= NOW()
            ''')
            expired_raffles = cursor.fetchall()

            logger.info(f"🕒 Found {len(expired_raffles)} expired raffles to finish")

            results = {
                'total_found': len(expired_raffles),
                'successful': 0,
                'failed': 0,
                'details': []
            }

            for raffle in expired_raffles:
                try:
                    logger.info(f"⏰ Auto-finishing raffle: {raffle['title']} (ID: {raffle['id']})")

                    # Завершаем розыгрыш
                    finish_result = RaffleManager.finish_raffle(raffle['id'])

                    if finish_result['success']:
                        results['successful'] += 1
                        results['details'].append({
                            'raffle_id': raffle['id'],
                            'title': raffle['title'],
                            'status': 'success',
                            'winners_count': len(finish_result.get('winners', [])),
                            'message': finish_result.get('message', '')
                        })
                        logger.info(f"✅ Auto-finished raffle {raffle['id']}: {finish_result.get('message', '')}")
                    else:
                        results['failed'] += 1
                        results['details'].append({
                            'raffle_id': raffle['id'],
                            'title': raffle['title'],
                            'status': 'failed',
                            'error': finish_result.get('error', 'Unknown error')
                        })
                        logger.error(f"❌ Failed to auto-finish raffle {raffle['id']}: {finish_result.get('error', '')}")

                except Exception as e:
                    results['failed'] += 1
                    results['details'].append({
                        'raffle_id': raffle['id'],
                        'title': raffle['title'],
                        'status': 'error',
                        'error': str(e)
                    })
                    logger.error(f"💥 Error auto-finishing raffle {raffle['id']}: {e}")

            logger.info(f"🎉 Auto-finish completed: {results['successful']} successful, {results['failed']} failed")
            return results

        except Exception as e:
            logger.error(f"💥 Error in auto_finish_expired_raffles: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            cursor.close()
            conn.close()