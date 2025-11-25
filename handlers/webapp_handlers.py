import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from database import db
from managers import UserManager, TicketManager
from managers.payment_manager import TestPaymentManager

logger = logging.getLogger(__name__)

async def handle_become_organizer(update: Update, context: ContextTypes.DEFAULT_TYPE, user=None):
    """Обработка заявки на становление организатором"""
    try:
        query = update.callback_query
        message = update.message

        if not user:
            if query:
                user = UserManager.get_or_create_user(
                    telegram_id=query.from_user.id,
                    username=query.from_user.username,
                    first_name=query.from_user.first_name,
                    last_name=query.from_user.last_name
                )
            else:
                user = UserManager.get_or_create_user(
                    telegram_id=message.from_user.id,
                    username=message.from_user.username,
                    first_name=message.from_user.first_name,
                    last_name=message.from_user.last_name
                )

        if not user:
            await (query.message if query else message).reply_text("❌ Произошла ошибка. Попробуйте позже.")
            return

        # Проверяем, не является ли уже организатором
        if user.get('is_organizer', False):
            await (query.message if query else message).reply_text(
                "✅ Вы уже являетесь организатором!\n\n"
                "Используйте меню организатора для создания розыгрышей.",
                parse_mode='Markdown'
            )
            return

        # Запрашиваем данные для заявки
        await request_application_data(update, context, user)

    except Exception as e:
        logger.error(f"Error in handle_become_organizer: {e}")
        await (update.callback_query.message if update.callback_query else update.message).reply_text(
            "❌ Произошла ошибка при подаче заявки."
        )


async def request_application_data(update: Update, context: ContextTypes.DEFAULT_TYPE, user):
    """Запрашивает данные для заявки"""
    try:
        query = update.callback_query
        message = update.message

        # Сохраняем состояние - пользователь начал подавать заявку
        context.user_data['application_user_id'] = user['id']
        context.user_data['application_step'] = 'waiting_channel'

        text = (
            "🚀 <b>Подача заявки на организатора</b>\n\n"
            "Чтобы рассмотреть вашу заявку, нам нужна дополнительная информация:\n\n"
            "1️⃣ <b>Ссылка на ваш канал/группу</b>\n"
            "Пришлите публичную ссылку на ваш Telegram канал или группу\n\n"
            "2️⃣ <b>Расскажите о ваших планах</b>\n"
            "Опишите какие розыгрыши планируете проводить и для какой аудитории\n\n"
            "<b>Начнем! Пришлите ссылку на ваш канал:</b>"
        )

        keyboard = [
            [InlineKeyboardButton("❌ Отмена", callback_data="cancel_application")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        if query:
            await query.edit_message_text(
                text,
                reply_markup=reply_markup,
                parse_mode='HTML'
            )
        else:
            await message.reply_text(
                text,
                reply_markup=reply_markup,
                parse_mode='HTML'
            )

    except Exception as e:
        logger.error(f"Error requesting application data: {e}")

async def handle_application_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обрабатывает отмену заявки"""
    try:
        query = update.callback_query
        await query.answer()

        # Очищаем данные
        context.user_data.pop('application_user_id', None)
        context.user_data.pop('application_channel', None)
        context.user_data.pop('application_step', None)

        await query.edit_message_text(
            "❌ Подача заявки отменена.\n\n"
            "Вы всегда можете подать заявку позже через меню участника!",
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error handling application cancel: {e}")

async def handle_raffle_details_command(update: Update, context: ContextTypes.DEFAULT_TYPE, raffle_id):
    """Обработка команды /start details_X - показывает детали розыгрыша"""
    message = update.message
    conn = db.get_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Получаем информацию о розыгрыше
        cursor.execute('''
            SELECT r.*, 
                   t.sold_tickets as tickets_sold,
                   u.username as organizer_username
            FROM raffles r
            LEFT JOIN tickets t ON r.id = t.raffle_id
            LEFT JOIN users u ON r.user_id = u.id
            WHERE r.id = %s
        ''', (raffle_id,))

        raffle = cursor.fetchone()

        if not raffle:
            await message.reply_text("❌ Розыгрыш не найден")
            return

        # Получаем призы
        cursor.execute('''
            SELECT place, prize_name, prize_description
            FROM prizes 
            WHERE raffle_id = %s 
            ORDER BY place
        ''', (raffle_id,))
        prizes = cursor.fetchall()

        # Красивый формат сообщения
        text = f"🎉 <b>ДЕТАЛИ РОЗЫГРЫША</b>\n\n"
        text += f"<b>🏆 {raffle['title']}</b>\n\n"
        text += f"📝 {raffle['description']}\n\n"

        if prizes:
            text += "🎁 <b>ПРИЗЫ:</b>\n"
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

        # Статистика
        text += "📊 <b>СТАТИСТИКА:</b>\n"
        if raffle['max_tickets']:
            available = raffle['max_tickets'] - raffle['tickets_sold']
            text += f"🎫 Продано билетов: <b>{raffle['tickets_sold']}</b>\n"
            text += f"🎫 Доступно: <b>{available}</b>\n"
        else:
            text += f"🎫 Продано билетов: <b>{raffle['tickets_sold']}</b>\n"

        # Цена
        if raffle['ticket_price'] and float(raffle['ticket_price']) > 0:
            text += f"💰 Цена билета: <b>{raffle['ticket_price']} руб.</b>\n"
        else:
            text += "💰 Участие: <b>БЕСПЛАТНО</b>\n"

        # Даты
        if raffle['start_date']:
            start_date = raffle['start_date'].strftime('%d.%m.%Y в %H:%M')
            text += f"⏰ Начало: <b>{start_date}</b>\n"

        if raffle['end_date']:
            end_date = raffle['end_date'].strftime('%d.%m.%Y в %H:%M')
            text += f"⏰ Завершение: <b>{end_date}</b>\n"

        # Кнопка для покупки
        bot_username = (await context.bot.get_me()).username
        keyboard = [[
            InlineKeyboardButton(
                text="🎫 КУПИТЬ БИЛЕТ",
                url=f"https://t.me/{bot_username}?start=raffle_{raffle_id}"
            )
        ]]
        reply_markup = InlineKeyboardMarkup(keyboard)

        # Отправляем медиа если есть
        media_file_id = raffle.get('media_file_id')
        if media_file_id and (media_file_id.startswith('AgAC') or media_file_id.startswith('BAAC')):
            try:
                if raffle['media_type'] == 'photo':
                    await context.bot.send_photo(
                        message.chat.id,
                        photo=media_file_id,
                        caption=text,
                        reply_markup=reply_markup,
                        parse_mode='HTML'
                    )
                else:
                    await context.bot.send_video(
                        message.chat.id,
                        video=media_file_id,
                        caption=text,
                        reply_markup=reply_markup,
                        parse_mode='HTML'
                    )
            except Exception as e:
                logger.error(f"Error sending media in details: {e}")
                await message.reply_text(text, reply_markup=reply_markup, parse_mode='HTML')
        else:
            await message.reply_text(text, reply_markup=reply_markup, parse_mode='HTML')

    except Exception as e:
        logger.error(f"Error in handle_raffle_details_command: {e}")
        await message.reply_text("❌ Ошибка при загрузке информации о розыгрыше")
    finally:
        cursor.close()
        conn.close()

async def handle_buy_ticket_command(update: Update, context: ContextTypes.DEFAULT_TYPE, raffle_id):
    """Обработка команды /start raffle_X - покупка билета"""
    try:
        message = update.message
        user = UserManager.get_or_create_user(
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name
        )

        # Получаем информацию о розыгрыше
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('SELECT ticket_price, title FROM raffles WHERE id = %s', (raffle_id,))
        raffle = cursor.fetchone()
        cursor.close()
        conn.close()

        if not raffle:
            await message.reply_text("❌ Розыгрыш не найден")
            return

        ticket_price = raffle.get('ticket_price', 0)

        # Если розыгрыш платный - показываем ссылку на оплату
        if ticket_price and float(ticket_price) > 0:
            # Генерируем тестовую ссылку на оплату
            payment_url = TestPaymentManager.generate_test_payment_link(
                raffle_id=raffle_id,
                ticket_price=ticket_price,
                user_telegram_id=user['telegram_id'],
                ticket_number="pending"
            )

            if payment_url:
                # Создаем клавиатуру с кнопкой оплаты
                keyboard = [[
                    InlineKeyboardButton(
                        text=f"💳 Оплатить {ticket_price} руб.",
                        url=payment_url
                    )
                ]]
                reply_markup = InlineKeyboardMarkup(keyboard)

                # Информационное сообщение
                text = (
                    f"🎫 <b>Покупка билета</b>\n\n"
                    f"🏆 Розыгрыш: #{raffle_id}\n"
                    f"💰 Стоимость: <b>{ticket_price} руб.</b>\n\n"
                    f"🔧 <i>Режим тестирования</i>\n"
                    f"Нажмите кнопку ниже для 'оплаты'"
                )

                await message.reply_text(
                    text,
                    reply_markup=reply_markup,
                    parse_mode='HTML'
                )
            else:
                await message.reply_text("❌ Ошибка генерации ссылки оплаты")

        else:
            # Бесплатный розыгрыш - сразу покупаем билет
            result = TicketManager.buy_random_ticket(
                raffle_id=raffle_id,
                buyer_telegram_id=user['telegram_id'],
                buyer_username=user['username'],
                buyer_first_name=user['first_name'],
                ticket_price=0
            )

            if result['success']:
                ticket_info = result['ticket']
                response_text = (
                    f"✅ <b>Билет успешно приобретен!</b>\n\n"
                    f"🏆 Розыгрыш: <b>{raffle['title']}</b>\n"
                    f"🎫 <b>Номер билета:</b> {ticket_info['ticket_number']}\n"
                    f"👤 <b>Владелец:</b> {user['first_name']}\n\n"
                    f"📅 <b>Сохраните этот номер до окончания розыгрыша!</b>\n\n"
                    f"🍀 Удачи!"
                )

                await message.reply_text(
                    response_text,
                    parse_mode='HTML'
                )

            else:
                await message.reply_text(
                    f"❌ <b>Не удалось приобрести билет:</b>\n{result['error']}",
                    parse_mode='HTML'
                )

    except Exception as e:
        logger.error(f"Error in handle_buy_ticket_command: {e}")
        await update.message.reply_text("❌ Ошибка при покупке билета")

async def handle_payment_success(update: Update, context: ContextTypes.DEFAULT_TYPE, raffle_id, ticket_number):
    """Обработка успешной оплаты"""
    try:
        message = update.message
        user = UserManager.get_or_create_user(
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name
        )

        # Здесь должна быть реальная логика подтверждения платежа
        result = TicketManager.buy_ticket(
            raffle_id=raffle_id,
            buyer_telegram_id=user['telegram_id'],
            buyer_username=user['username'],
            buyer_first_name=user['first_name'],
            ticket_price=0
        )

        if result['success']:
            response_text = (
                f"🎉 <b>Оплата прошла успешно!</b>\n\n"
                f"✅ <b>Билет приобретен</b>\n"
                f"🎫 <b>Номер билета:</b> {result['ticket']['ticket_number']}\n"
                f"🏆 <b>Розыгрыш:</b> #{raffle_id}\n\n"
                f"📅 Сохраните номер билета!\n"
                f"🍀 Удачи в розыгрыше!"
            )
        else:
            response_text = f"❌ Ошибка: {result['error']}"

        await message.reply_text(response_text, parse_mode='HTML')

    except Exception as e:
        logger.error(f"Payment success error: {e}")
        await update.message.reply_text("❌ Ошибка обработки платежа")


async def handle_payment_failed(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка неудачной оплаты"""
    await update.message.reply_text(
        "❌ <b>Оплата не завершена</b>\n\n"
        "Попробуйте еще раз или обратитесь в поддержку.",
        parse_mode='HTML'
    )