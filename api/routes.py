import logging
import json
from datetime import datetime

import requests

from config import Config
from database import db

from flask import Flask, request, jsonify, render_template, send_file

# Импорты менеджеров
from managers.user_manager import UserManager
from managers.channel_manager import ChannelManager
from managers.raffle_manager import RaffleManager
from managers.ticket_manager import TicketManager
from managers.stats_manager import UserStatsManager
from managers.post_manager import RafflePostManager
from managers.excel_manager import ExcelManager

from managers.telegram_sync_manager import TelegramSyncManager
# Логгер
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config.from_object(Config)

# Список всех роутов
app_routes = []

def register_routes(app):

    @app.route('/webapp')
    def webapp():
        """Веб-приложение для создания розыгрышей"""
        return render_template('webapp.html')

    @app.route('/api/raffle/create', methods=['POST'])
    def api_create_raffle():
        try:
            logger.info("Starting raffle creation process...")
            # Логируем все полученные данные формы
            logger.info("=== RAFFLE CREATION STARTED ===")
            logger.info(f"Form data keys: {list(request.form.keys())}")
            logger.info(f"Files: {list(request.files.keys())}")

            selected_channels = request.form.get('selected_channels', '')
            logger.info(f"Raw selected_channels: '{selected_channels}'")

            # Получаем данные из формы
            telegram_id = request.form.get('telegram_id')
            logger.info(f"Telegram ID: {telegram_id}")

            if not telegram_id:
                return jsonify({'success': False, 'error': 'User ID not provided'}), 400

            # Получаем пользователя
            user = UserManager.get_or_create_user(telegram_id)
            if not user:
                logger.error(f"User not found for telegram_id: {telegram_id}")
                return jsonify({'success': False, 'error': 'User not found'}), 404

            # Получаем ВЫБРАННЫЕ каналы из формы
            selected_channels_ids = request.form.get('selected_channels', '')
            logger.info(f"Selected channels: {selected_channels_ids}")

            # Определяем в какие каналы отправлять
            channels_to_send = []

            if selected_channels_ids:
                # Преобразуем строку в список ID каналов
                selected_ids = [ch_id.strip() for ch_id in selected_channels_ids.split(',')]

                # Получаем информацию о выбранных каналах
                all_channels = ChannelManager.get_user_channels(user['id'])
                for channel in all_channels:
                    if str(channel['channel_id']) in selected_ids:
                        channels_to_send.append(channel)
                        logger.info(f"Channel selected: {channel['channel_name']} (ID: {channel['channel_id']})")
            else:
                # Если каналы не выбраны, используем все каналы пользователя
                channels_to_send = ChannelManager.get_user_channels(user['id'])
                logger.info(f"No channels selected, using all {len(channels_to_send)} channels")

            # Подготавливаем данные розыгрыша
            raffle_data = {
                'title': request.form.get('title'),
                'description': request.form.get('description'),
                'media_type': request.form.get('media_type'),
                'ticket_type': request.form.get('ticket_type', 'limited'),
                'max_tickets': request.form.get('max_tickets'),
                'predicted_tickets': request.form.get('predicted_tickets'),
                'ticket_price': request.form.get('ticket_price'),
                'start_date': request.form.get('start_date'),
                'end_date': request.form.get('end_date'),
                'media_file': request.files.get('media')
            }

            logger.info(f"Raffle data: ticket_type={raffle_data['ticket_type']}")

            # Проверяем обязательные поля
            if not raffle_data['title']:
                return jsonify({'success': False, 'error': 'Title is required'}), 400

            if not raffle_data['description']:
                return jsonify({'success': False, 'error': 'Description is required'}), 400

            if not raffle_data['media_type']:
                raffle_data['media_type'] = 'photo'

            # Валидация типа билетов
            if raffle_data['ticket_type'] == 'limited' and not raffle_data['max_tickets']:
                return jsonify({'success': False, 'error': 'Для ограниченных билетов укажите количество'}), 400

            if raffle_data['ticket_type'] == 'unlimited' and not raffle_data['predicted_tickets']:
                return jsonify(
                    {'success': False, 'error': 'Для неограниченных билетов укажите прогнозируемое количество'}), 400

            # Обрабатываем призы
            prizes_data = []
            try:
                prizes_json = request.form.get('prizes')
                if prizes_json:
                    prizes_data = json.loads(prizes_json)

                    # ПРЕОБРАЗОВАНИЕ В СТАРУЮ СТРУКТУРУ
                    converted_prizes = []
                    for prize in prizes_data:
                        # Если приз имеет новую структуру (с place)
                        if 'place' in prize:
                            converted_prizes.append({
                                'place': prize['place'],
                                'prize_name': prize['prize_name'],
                                'prize_description': prize.get('prize_description', '')
                            })
                        # Если приз имеет старую структуру (с from_place/to_place)
                        elif 'from_place' in prize:
                            from_place = prize['from_place']
                            to_place = prize['to_place']
                            for place in range(from_place, to_place + 1):
                                converted_prizes.append({
                                    'place': place,
                                    'prize_name': prize['prize_name'],
                                    'prize_description': prize.get('prize_description', '')
                                })

                    prizes_data = converted_prizes

            except Exception as e:
                logger.error(f"Error processing prizes: {e}")
                return jsonify({'success': False, 'error': 'Invalid prizes format'}), 400

            # Логируем информацию о призах
            logger.info(f"Total prize places: {len(prizes_data)}")
            logger.info(f"Prizes data: {prizes_data}")

            # Создаем розыгрыш (синхронная версия без application)
            raffle_id = RaffleManager.create_raffle_sync(user['id'], raffle_data, prizes_data)

            if raffle_id:
                logger.info(f"Raffle created successfully: {raffle_id}")

                # Получаем media_message_id из базы данных
                conn = db.get_connection()
                cursor = conn.cursor(dictionary=True)
                cursor.execute('SELECT media_message_id FROM raffles WHERE id = %s', (raffle_id,))
                raffle_db = cursor.fetchone()
                cursor.close()
                conn.close()

                media_message_id = raffle_db['media_message_id'] if raffle_db else None
                logger.info(f"Retrieved media_message_id from DB: {media_message_id}")

                # 🔥 ОТПРАВЛЯЕМ РОЗЫГРЫШ В КАНАЛЫ (ОДИН ЦИКЛ!)
                successful_sends = 0
                successful_schedules = 0

                for channel in channels_to_send:
                    logger.info(f"📤 Processing channel {channel['channel_name']} (ID: {channel['channel_id']})")

                    # Получаем полную информацию о розыгрыше для создания поста
                    conn = db.get_connection()
                    cursor = conn.cursor(dictionary=True)
                    cursor.execute('SELECT * FROM raffles WHERE id = %s', (raffle_id,))
                    raffle_for_post = cursor.fetchone()

                    # Получаем призы для этого розыгрыша
                    cursor.execute('''
                        SELECT place, prize_name, prize_description
                        FROM prizes 
                        WHERE raffle_id = %s 
                        ORDER BY place
                    ''', (raffle_id,))
                    prizes_for_post = cursor.fetchall()
                    cursor.close()
                    conn.close()

                    if not raffle_for_post:
                        logger.error(f"Raffle {raffle_id} not found for sending")
                        continue

                    # Создаем текст поста
                    post_text = RafflePostManager.format_post_text(raffle_for_post, prizes_for_post)

                    # Определяем время публикации
                    scheduled_time = raffle_data.get('start_date')

                    if not scheduled_time:
                        # 🔥 НЕТ ДАТЫ - ОТПРАВЛЯЕМ СРАЗУ
                        logger.info(f"🚀 Immediate send to {channel['channel_name']}")

                        if RafflePostManager.send_raffle_to_channel_sync(raffle_id, channel['channel_id']):
                            successful_sends += 1
                            logger.info(f"✅ IMMEDIATE: Successfully sent to {channel['channel_name']}")
                        else:
                            logger.error(f"❌ IMMEDIATE: Failed to send to {channel['channel_name']}")

                    else:
                        # 🔥 ЕСТЬ ДАТА - СОХРАНЯЕМ В ОТЛОЖЕННЫЕ
                        try:
                            scheduled_time = datetime.fromisoformat(scheduled_time.replace('Z', '+00:00'))
                            time_diff = scheduled_time - datetime.now()

                            if time_diff.total_seconds() <= 0:
                                # Если время уже прошло, отправляем сразу
                                logger.warning(
                                    f"⏰ Scheduled time in past, sending immediately to {channel['channel_name']}")

                                if RafflePostManager.send_raffle_to_channel_sync(raffle_id, channel['channel_id']):
                                    successful_sends += 1
                                    logger.info(f"✅ PAST DATE: Sent immediately to {channel['channel_name']}")
                                else:
                                    logger.error(f"❌ PAST DATE: Failed to send to {channel['channel_name']}")

                            else:
                                # Сохраняем отложенную публикацию
                                from managers.schedule_manager import ScheduleManager
                                if ScheduleManager.schedule_raffle_post(raffle_id, channel['channel_id'], post_text,
                                                                        scheduled_time):
                                    successful_schedules += 1
                                    logger.info(
                                        f"⏰ SCHEDULED: Raffle scheduled for {channel['channel_name']} at {scheduled_time}")
                                else:
                                    logger.error(f"❌ SCHEDULED: Failed to schedule for {channel['channel_name']}")

                        except Exception as e:
                            logger.error(f"❌ Error processing schedule for {channel['channel_name']}: {e}")
                            # Fallback - отправляем сразу при ошибке
                            if RafflePostManager.send_raffle_to_channel_sync(raffle_id, channel['channel_id']):
                                successful_sends += 1
                                logger.info(f"🔄 FALLBACK: Sent to {channel['channel_name']} after error")

                # 🔥 УДАЛЯЕМ МЕДИА ИЗ STORAGE-КАНАЛА
                if media_message_id:
                    try:
                        # Используем синхронный HTTP запрос для удаления
                        delete_url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/deleteMessage"
                        payload = {
                            'chat_id': Config.MEDIA_CHANNEL_ID,
                            'message_id': media_message_id
                        }

                        response = requests.post(delete_url, json=payload, timeout=10)

                        if response.status_code == 200:
                            logger.info(f"✅ Media message {media_message_id} successfully deleted from storage channel")
                        else:
                            logger.error(f"❌ Failed to delete media message {media_message_id}: {response.text}")

                    except Exception as e:
                        logger.error(f"❌ Error deleting media message {media_message_id}: {e}")

                # 🔥 ФОРМИРУЕМ ОТВЕТ
                total_processed = successful_sends + successful_schedules
                response_message = 'Розыгрыш создан! '

                if successful_sends > 0:
                    response_message += f'Отправлен в {successful_sends} каналов. '
                if successful_schedules > 0:
                    response_message += f'Запланирован в {successful_schedules} каналов.'

                if total_processed == 0:
                    response_message += ' Не удалось отправить ни в один канал.'

                return jsonify({
                    'success': True,
                    'raffle_id': raffle_id,
                    'immediate_sends': successful_sends,
                    'scheduled_posts': successful_schedules,
                    'total_channels': len(channels_to_send),
                    'message': response_message
                })
            else:
                logger.error("RaffleManager.create_raffle returned None")
                return jsonify({'success': False, 'error': 'Failed to create raffle'}), 500

        except Exception as e:
            logger.error(f"Error in api_create_raffle: {e}")
            return jsonify({'success': False, 'error': str(e)}), 500


    # API для покупки билета
    @app.route('/api/ticket/buy', methods=['POST'])
    def api_buy_ticket():
        try:
            data = request.json
            raffle_id = data.get('raffle_id')
            buyer_telegram_id = data.get('telegram_id')
            buyer_username = data.get('username')
            buyer_first_name = data.get('first_name')

            if not all([raffle_id, buyer_telegram_id]):
                return jsonify({'success': False, 'error': 'Missing required fields'}), 400

            # Получаем цену билета из розыгрыша
            conn = db.get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute('SELECT ticket_price FROM raffles WHERE id = %s', (raffle_id,))
            raffle = cursor.fetchone()
            cursor.close()
            conn.close()

            ticket_price = raffle['ticket_price'] if raffle else 0

            result = TicketManager.buy_ticket(
                raffle_id,
                buyer_telegram_id,
                buyer_username,
                buyer_first_name,
                ticket_price
            )

            if result['success']:
                return jsonify({
                    'success': True,
                    'ticket': result['ticket'],
                    'message': f'Билет №{result["ticket"]["ticket_number"]} успешно приобретен!'
                })
            else:
                return jsonify({'success': False, 'error': result['error']}), 400

        except Exception as e:
            logger.error(f"Error in api_buy_ticket: {e}")
            return jsonify({'success': False, 'error': str(e)}), 500


    # API для завершения розыгрыша
    @app.route('/api/raffle/finish/<int:raffle_id>', methods=['POST'])
    def api_finish_raffle(raffle_id):
        try:
            result = RaffleManager.finish_raffle(raffle_id)

            if result['success']:
                # Отправляем уведомления победителям (синхронная версия)
                for winner in result['winners']:
                    try:
                        # Пропускаем, если нет winner_telegram_id
                        if not winner.get('winner_telegram_id'):
                            continue

                        # Используем синхронный HTTP запрос для отправки сообщения
                        send_telegram_message_sync(
                            chat_id=winner['winner_telegram_id'],
                            text=f"🎉 ПОЗДРАВЛЯЕМ! 🎉\n\n"
                                 f"Ваш билет №{winner['ticket_number']} выиграл {winner['place']} место!\n"
                                 f"Приз: {winner['prize_name']}\n\n"
                                 f"Свяжитесь с организатором для получения приза!"
                        )
                        logger.info(f"Winner notification sent to {winner['winner_telegram_id']}")
                    except Exception as e:
                        logger.error(f"Failed to send winner notification: {e}")

                return jsonify({
                    'success': True,
                    'winners': result['winners'],
                    'message': result['message']
                })
            else:
                return jsonify({'success': False, 'error': result['error']}), 400

        except Exception as e:
            logger.error(f"Error in api_finish_raffle: {e}")
            return jsonify({'success': False, 'error': str(e)}), 500

    @app.route('/api/raffle/auto-finish', methods=['POST'])
    def api_auto_finish_raffles():
        """Ручной запуск автоматического завершения розыгрышей"""
        try:
            from managers.raffle_manager import RaffleManager
            results = RaffleManager.auto_finish_expired_raffles()

            return jsonify({
                'success': True,
                'results': results
            })

        except Exception as e:
            logger.error(f"Error in api_auto_finish_raffles: {e}")
            return jsonify({'success': False, 'error': str(e)}), 500

    @app.route('/api/debug/expired-raffles')
    def debug_expired_raffles():
        """Отладочная информация об истекших розыгрышах"""
        try:
            conn = db.get_connection()
            cursor = conn.cursor(dictionary=True)

            # Активные розыгрыши с истекшей датой
            cursor.execute('''
                SELECT id, title, end_date, 
                       TIMESTAMPDIFF(SECOND, NOW(), end_date) as seconds_until_end
                FROM raffles 
                WHERE is_active = TRUE 
                AND is_finished = FALSE 
                AND end_date IS NOT NULL
                ORDER BY end_date ASC
            ''')
            raffles = cursor.fetchall()

            cursor.close()
            conn.close()

            # Анализируем
            expired = [r for r in raffles if r['seconds_until_end'] <= 0]
            upcoming = [r for r in raffles if r['seconds_until_end'] > 0]

            return jsonify({
                'current_time': datetime.now().isoformat(),
                'expired_raffles': {
                    'count': len(expired),
                    'raffles': expired
                },
                'upcoming_raffles': {
                    'count': len(upcoming),
                    'raffles': upcoming[:10]  # первые 10
                }
            })

        except Exception as e:
            return jsonify({'error': str(e)}), 500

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

    # API для добавления билетов
    @app.route('/api/raffle/add-tickets', methods=['POST'])
    def api_add_tickets():
        try:
            data = request.json
            raffle_id = data.get('raffle_id')
            additional_tickets = data.get('additional_tickets')

            if not all([raffle_id, additional_tickets]):
                return jsonify({'success': False, 'error': 'Missing required fields'}), 400

            result = TicketManager.add_more_tickets(raffle_id, int(additional_tickets))

            if result['success']:
                return jsonify({
                    'success': True,
                    'message': result['message']
                })
            else:
                return jsonify({'success': False, 'error': result['error']}), 400

        except Exception as e:
            logger.error(f"Error in api_add_tickets: {e}")
            return jsonify({'success': False, 'error': str(e)}), 500

    # API для получения данных пользователя (ОБНОВЛЕННЫЙ)
    @app.route('/api/user/<telegram_id>')
    def api_get_user_data(telegram_id):
        try:
            conn = db.get_connection()
            if not conn:
                return jsonify({'error': 'Database connection failed'}), 500

            cursor = conn.cursor(dictionary=True)

            # Получаем основную информацию о пользователе
            cursor.execute('SELECT * FROM users WHERE telegram_id = %s', (telegram_id,))
            user = cursor.fetchone()

            if not user:
                return jsonify({'error': 'User not found'}), 404

            # Получаем каналы пользователя
            cursor.execute('''
                SELECT * FROM channels 
                WHERE user_id = %s 
                ORDER BY created_at DESC
            ''', (user['id'],))
            channels = cursor.fetchall()

            # Получаем реквизиты
            cursor.execute('''
                SELECT * FROM payment_details 
                WHERE user_id = %s 
                ORDER BY created_at DESC
            ''', (user['id'],))
            payment_details = cursor.fetchall()

            # Получаем статистику
            stats = UserStatsManager.get_user_stats(user['id'])

            cursor.close()
            conn.close()

            # Используем имя бота из конфигурации или получаем другим способом
            bot_username = Config.BOT_USERNAME if hasattr(Config, 'BOT_USERNAME') else "raffle_bot"

            return jsonify({
                'success': True,
                'user': user,
                'channels': channels,
                'payment_details': payment_details,
                'stats': stats,
                'bot_username': bot_username
            })

        except Exception as e:
            logger.error(f"Error in api_get_user_data: {e}")
            return jsonify({'success': False, 'error': str(e)}), 500


    # API для получения полного профиля пользователя
    @app.route('/api/user/profile/<telegram_id>')
    def api_get_user_profile(telegram_id):
        try:
            user = UserManager.get_or_create_user(telegram_id)
            if not user:
                return jsonify({'error': 'User not found'}), 404

            stats = UserStatsManager.get_user_stats(user['id'])
            raffles = UserStatsManager.get_user_raffles(user['id'])
            channels = ChannelManager.get_user_channels(user['id'])

            return jsonify({
                'success': True,
                'user': user,
                'stats': stats,
                'raffles': raffles,
                'channels': channels
            })

        except Exception as e:
            logger.error(f"Error in api_get_user_profile: {e}")
            return jsonify({'success': False, 'error': str(e)}), 500

    # API для получения только статистики (если нужно отдельно)
    @app.route('/api/user/stats/<telegram_id>')
    def api_get_user_stats(telegram_id):
        try:
            user = UserManager.get_or_create_user(telegram_id)
            if not user:
                return jsonify({'success': False, 'error': 'User not found'}), 404

            stats = UserStatsManager.get_user_stats(user['id'])

            return jsonify({
                'success': True,
                'stats': stats
            })

        except Exception as e:
            logger.error(f"Error in api_get_user_stats: {e}")
            return jsonify({'success': False, 'error': str(e)}), 500


    # API для получения розыгрышей пользователя
    @app.route('/api/user/raffles/<telegram_id>')
    def api_get_user_raffles(telegram_id):
        try:
            user = UserManager.get_or_create_user(telegram_id)
            if not user:
                return jsonify({'success': False, 'error': 'User not found'}), 404

            raffles = UserStatsManager.get_user_raffles(user['id'])

            return jsonify({
                'success': True,
                'raffles': raffles
            })

        except Exception as e:
            logger.error(f"Error in api_get_user_raffles: {e}")
            return jsonify({'success': False, 'error': str(e)}), 500


    # Добавьте этот маршрут в Flask приложение
    @app.route('/download-tickets/<int:raffle_id>')
    def download_tickets_excel(raffle_id):
        """Скачивание Excel файла с билетами"""
        try:
            # Получаем параметры из URL
            user_id = request.args.get('user_id')

            if not user_id:
                return "❌ User ID не указан", 400

            # Проверяем права доступа
            user = UserManager.get_or_create_user(user_id)
            conn = db.get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute('SELECT user_id, title FROM raffles WHERE id = %s', (raffle_id,))
            raffle = cursor.fetchone()
            cursor.close()
            conn.close()

            if not raffle or raffle['user_id'] != user['id']:
                return "❌ Нет прав для скачивания", 403

            # Создаем Excel файл
            excel_file = ExcelManager.create_beautiful_tickets_excel(raffle_id)

            if not excel_file:
                return "❌ Ошибка создания файла", 500

            # Формируем имя файла
            filename = f"билеты_розыгрыш_{raffle_id}.xlsx"

            return send_file(
                excel_file,
                as_attachment=True,
                download_name=filename,
                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )

        except Exception as e:
            logger.error(f"Error in download_tickets_excel: {e}")
            return f"❌ Ошибка: {e}", 500

    @app.route('/test-payment')
    def test_payment_page():
        """Тестовая страница оплаты"""
        raffle_id = request.args.get('raffle_id')
        user_id = request.args.get('user_id')
        ticket_number = request.args.get('ticket_number')
        amount = request.args.get('amount')

        # Получаем имя бота из конфигурации
        bot_username = Config.BOT_USERNAME if hasattr(Config, 'BOT_USERNAME') else "raffle_bot"

        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Тестовая оплата</title>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <style>
                body {{
                    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
                    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    margin: 0;
                    padding: 20px;
                    min-height: 100vh;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                }}
                .payment-card {{
                    background: white;
                    padding: 40px;
                    border-radius: 20px;
                    box-shadow: 0 20px 40px rgba(0,0,0,0.1);
                    text-align: center;
                    max-width: 400px;
                    width: 100%;
                }}
                .emoji {{
                    font-size: 64px;
                    margin-bottom: 20px;
                }}
                h1 {{
                    color: #333;
                    margin-bottom: 10px;
                }}
                .info {{
                    background: #f8f9fa;
                    padding: 15px;
                    border-radius: 10px;
                    margin: 20px 0;
                    text-align: left;
                }}
                .button {{
                    background: #28a745;
                    color: white;
                    border: none;
                    padding: 15px 30px;
                    border-radius: 10px;
                    font-size: 18px;
                    cursor: pointer;
                    width: 100%;
                    margin: 10px 0;
                    transition: background 0.3s;
                }}
                .button:hover {{
                    background: #218838;
                }}
                .test-button {{
                    background: #6c757d;
                }}
                .test-button:hover {{
                    background: #545b62;
                }}
            </style>
        </head>
        <body>
            <div class="payment-card">
                <div class="emoji">💳</div>
                <h1>Тестовая оплата</h1>
                <p>Это демонстрационная страница оплаты</p>
    
                <div class="info">
                    <strong>Детали заказа:</strong><br>
                    Розыгрыш: #{raffle_id}<br>
                    Пользователь: {user_id}<br>
                    Сумма: {amount} руб.<br>
                    Билет: {ticket_number}
                </div>
    
                <button class="button" onclick="processPayment('success')">
                    ✅ Успешная оплата
                </button>
    
                <button class="button test-button" onclick="processPayment('fail')">
                    ❌ Отмена оплаты
                </button>
    
                <script>
                    function processPayment(result) {{
                        const params = new URLSearchParams(window.location.search);
                        const botUsername = '{bot_username}';
    
                        if (result === 'success') {{
                            // Перенаправляем обратно в бота с успехом
                            window.location.href = `https://t.me/${{botUsername}}?start=payment_success_${{params.get('raffle_id')}}_${{params.get('ticket_number')}}`;
                        }} else {{
                            // Перенаправляем с ошибкой
                            window.location.href = `https://t.me/${{botUsername}}?start=payment_failed`;
                        }}
                    }}
                </script>
            </div>
        </body>
        </html>
        """

    # API для проверки, открыт ли WebApp через Telegram
    @app.route('/api/check-webapp')
    def check_webapp():
        user_agent = request.headers.get('User-Agent', '').lower()
        referer = request.headers.get('Referer', '').lower()

        is_telegram = 'telegram' in user_agent or 'telegram' in referer

        return jsonify({
            'is_telegram_webapp': is_telegram,
            'user_agent': user_agent[:100] if user_agent else None,
            'referer': referer[:100] if referer else None
        })

    @app.route('/api/debug/db-status')
    def debug_db_status():
        """Подробная информация о состоянии базы данных"""
        try:
            table_info = db.get_table_info()

            if table_info is None:
                return jsonify({'error': 'Could not connect to database'})

            # Проверяем соединение
            conn = db.get_connection()
            connection_status = conn is not None
            if conn:
                conn.close()

            return jsonify({
                'database_connection': connection_status,
                'tables': table_info,
                'config': {
                    'host': Config.MYSQL_HOST,
                    'database': Config.MYSQL_DATABASE,
                    'user': Config.MYSQL_USER
                }
            })

        except Exception as e:
            return jsonify({'error': str(e)})

    @app.route('/api/debug/scheduled-posts')
    def debug_scheduled_posts():
        """Отладочная информация о запланированных постах"""
        try:
            conn = db.get_connection()
            cursor = conn.cursor(dictionary=True)

            # Текущее время в базе - УПРОЩЕННАЯ ВЕРСИЯ
            cursor.execute('SELECT NOW() as db_time')
            times = cursor.fetchone()

            # Все запланированные посты
            cursor.execute('''
                SELECT sp.*, r.title, 
                       TIMESTAMPDIFF(SECOND, NOW(), sp.scheduled_time) as seconds_diff
                FROM scheduled_posts sp
                JOIN raffles r ON sp.raffle_id = r.id
                WHERE sp.is_sent = FALSE
                ORDER BY sp.scheduled_time ASC
            ''')
            posts = cursor.fetchall()

            cursor.close()
            conn.close()

            return jsonify({
                'database_time': times['db_time'],
                'server_time': datetime.now().isoformat(),
                'scheduled_posts': posts
            })

        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/test-scheduler')
    def test_scheduler():
        """Тестирование планировщика"""
        try:
            from managers.schedule_manager import ScheduleManager

            # Принудительно обработаем посты
            ScheduleManager.process_scheduled_posts()

            # Проверим результат
            pending = ScheduleManager.get_pending_posts()

            return jsonify({
                'success': True,
                'processed': True,
                'remaining_pending': len(pending)
            })

        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/debug/scheduler-status')
    def debug_scheduler_status():
        """Подробная отладочная информация о планировщике"""
        try:
            conn = db.get_connection()
            cursor = conn.cursor(dictionary=True)

            # Простой запрос без конфликтующих ключевых слов
            cursor.execute('SELECT 1 as status')
            db_status = cursor.fetchone()

            # Все scheduled_posts
            cursor.execute('SELECT * FROM scheduled_posts ORDER BY scheduled_time ASC')
            all_posts = cursor.fetchall()

            cursor.close()
            conn.close()

            # Анализируем посты
            analyzed_posts = []
            for post in all_posts:
                scheduled_time = post['scheduled_time']
                is_ready = False

                if isinstance(scheduled_time, str):
                    try:
                        scheduled_time_dt = datetime.fromisoformat(scheduled_time.replace('Z', '+00:00'))
                        is_ready = scheduled_time_dt <= datetime.now()
                    except:
                        is_ready = True  # Если ошибка преобразования, считаем готовым
                else:
                    is_ready = scheduled_time <= datetime.now()

                analyzed_posts.append({
                    **post,
                    'is_ready': is_ready,
                    'current_time': datetime.now().isoformat()
                })

            return jsonify({
                'database_connection': 'OK',
                'total_scheduled_posts': len(all_posts),
                'ready_posts': len([p for p in analyzed_posts if p['is_ready'] and not p['is_sent']]),
                'posts': analyzed_posts
            })

        except Exception as e:
            return jsonify({'error': str(e)}), 500