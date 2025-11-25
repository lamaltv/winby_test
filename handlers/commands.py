import logging

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import ContextTypes

from config import Config
from database import db

# Импорты менеджеров
from managers.user_manager import UserManager
from managers.channel_manager import ChannelManager
from managers.raffle_manager import RaffleManager
from managers.ticket_manager import TicketManager

# Импорты из других handler'ов (если нужны)


# Логгер
logger = logging.getLogger(__name__)

async def handle_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        message = update.message
        logger.info(f"Start command from user {message.from_user.id}, chat_id: {message.chat_id}")

        # Получаем параметр из команды
        command_parts = message.text.split()
        parameter = None
        if len(command_parts) > 1:
            parameter = command_parts[1]
            logger.info(f"Start command with parameter: {parameter}")

        # Сохраняем/получаем пользователя
        user = UserManager.get_or_create_user(
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name
        )

        if not user:
            await message.reply_text("❌ Произошла ошибка. Попробуйте позже.")
            return

        # Обрабатываем параметры команды
        if parameter == 'channels':
            await handle_channels(update, context)
            return
        elif parameter == 'channels_help':
            from handlers.messages import send_channels_instruction
            await send_channels_instruction(update, context)
            return
        elif parameter == 'profile':
            from handlers.messages import send_profile_info
            await send_profile_info(update, context, user)
            return
        elif parameter == 'become_organizer':
            from handlers.messages import handle_become_organizer
            await handle_become_organizer(update, context, user)
            return

        # ОБРАБОТКА РОЗЫГРЫШЕЙ
        elif parameter and parameter.startswith('details_'):
            from handlers.messages import handle_raffle_details_command
            raffle_id = parameter.split('_')[1]
            await handle_raffle_details_command(update, context, raffle_id)
            return
        elif parameter and parameter.startswith('raffle_'):
            from handlers.messages import handle_buy_ticket_command
            raffle_id = parameter.split('_')[1]
            await handle_buy_ticket_command(update, context, raffle_id)
            return
        elif parameter and parameter.startswith('payment_success_'):
            from handlers.messages import handle_payment_success
            parts = parameter.split('_')
            raffle_id = parts[2]
            ticket_number = parts[3] if len(parts) > 3 else "unknown"
            await handle_payment_success(update, context, raffle_id, ticket_number)
            return
        elif parameter and parameter.startswith('payment_failed'):
            from handlers.messages import handle_payment_failed
            await handle_payment_failed(update, context)
            return

        from handlers.messages import send_promo_message
        # Стандартное поведение - отправка промо сообщения с проверкой организатора
        await send_promo_message(context.bot, message.chat.id, user)  # ИСПРАВЛЕНО: добавлен user

    except Exception as e:
        logger.error(f"Error in handle_start: {e}")
        await update.message.reply_text("❌ Произошла ошибка. Попробуйте позже.")

async def handle_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Главное меню"""
    message = update.message
    user = UserManager.get_or_create_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        last_name=message.from_user.last_name
    )

    if not user:
        await message.reply_text("❌ Произошла ошибка. Попробуйте позже.")
        return
    from utils.helpers import show_main_menu
    await show_main_menu(context.bot, message.chat.id)

async def handle_tickets(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает сводную информацию о билетах с кнопкой скачивания"""
    try:
        message = update.message
        command_parts = message.text.split()
        if len(command_parts) < 2:
            await message.reply_text("❌ Использование: /tickets <ID_розыгрыша>")
            return

        raffle_id = command_parts[1]

        # Проверяем права
        user = UserManager.get_or_create_user(telegram_id=message.from_user.id)
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('SELECT user_id, title FROM raffles WHERE id = %s', (raffle_id,))
        raffle = cursor.fetchone()
        cursor.close()
        conn.close()

        if not raffle or raffle['user_id'] != user['id']:
            await message.reply_text("❌ Вы не являетесь создателем этого розыгрыша")
            return

        # Получаем информацию о билетах
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('''
            SELECT t.total_tickets, t.sold_tickets 
            FROM tickets t 
            WHERE t.raffle_id = %s
        ''', (raffle_id,))
        tickets_info = cursor.fetchone()
        cursor.close()
        conn.close()

        if not tickets_info:
            await message.reply_text("❌ Розыгрыш не найден")
            return

        available = tickets_info['total_tickets'] - tickets_info['sold_tickets']

        # Формируем сообщение
        text = f"🎫 <b>СВОДКА ПО БИЛЕТАМ</b> 🎫\n\n"
        text += f"🏆 {raffle['title']}\n"
        text += f"🆔 Розыгрыш: #{raffle_id}\n\n"
        text += f"📊 <b>Всего билетов:</b> {tickets_info['total_tickets']}\n"
        text += f"✅ <b>Продано:</b> {tickets_info['sold_tickets']}\n"
        text += f"⭕ <b>Свободно:</b> {available}\n\n"
        text += f"💾 <i>Скачайте полную таблицу билетов в Excel</i>"

        # URL-кнопка для скачивания Excel
        download_url = f"{Config.WEBHOOK_URL}/download-tickets/{raffle_id}?user_id={user['telegram_id']}"

        keyboard = [[
            InlineKeyboardButton(
                text="📥 Скачать Excel с билетами",
                url=download_url
            )
        ]]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await message.reply_text(text, reply_markup=reply_markup, parse_mode='HTML')

    except Exception as e:
        logger.error(f"Error showing tickets summary: {e}")
        await update.message.reply_text("❌ Ошибка при загрузке информации о билетах")


async def handle_my_tickets(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает билеты пользователя"""
    try:
        message = update.message
        user = UserManager.get_or_create_user(telegram_id=message.from_user.id)
        tickets = TicketManager.get_user_tickets(user['telegram_id'])

        if not tickets:
            await message.reply_text(
                "🎫 У вас пока нет купленных билетов\n\n"
                "Участвуйте в розыгрышах чтобы увидеть здесь свои билеты! 🎯"
            )
            return

        text = "🎫 <b>ВАШИ БИЛЕТЫ</b>\n\n"

        # Группируем билеты по розыгрышам
        tickets_by_raffle = {}
        for ticket in tickets:
            if ticket['raffle_id'] not in tickets_by_raffle:
                tickets_by_raffle[ticket['raffle_id']] = {
                    'title': ticket['title'],
                    'tickets': []
                }
            tickets_by_raffle[ticket['raffle_id']]['tickets'].append(ticket['ticket_number'])

        # Формируем сообщение
        for raffle_id, data in tickets_by_raffle.items():
            text += f"🏆 <b>{data['title']}</b>\n"
            text += f"🆔 Розыгрыш: #{raffle_id}\n"
            text += f"🎫 Ваши билеты: {', '.join(f'#{num}' for num in sorted(data['tickets']))}\n\n"

        text += f"📊 <b>Всего билетов:</b> {len(tickets)}\n"
        text += f"🎯 <b>Участвуете в розыгрышах:</b> {len(tickets_by_raffle)}\n\n"
        text += "🍀 Удачи в розыгрышах!"

        await message.reply_text(text, parse_mode='HTML')

    except Exception as e:
        logger.error(f"Error showing user tickets: {e}")
        await update.message.reply_text(
            "❌ Ошибка при загрузке ваших билетов\n"
            "Попробуйте позже или обратитесь в поддержку"
        )


async def handle_finish_raffle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Завершение розыгрыша"""
    try:
        message = update.message
        user = UserManager.get_or_create_user(
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name
        )

        if not user:
            await message.reply_text("❌ Пользователь не найден")
            return

        # Получаем ID розыгрыша из команды
        command_parts = message.text.split()
        if len(command_parts) < 2:
            await message.reply_text("❌ Использование: /finish_raffle <ID_розыгрыша>")
            return

        raffle_id = command_parts[1]

        # Проверяем, что пользователь - создатель розыгрыша
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('SELECT user_id FROM raffles WHERE id = %s', (raffle_id,))
        raffle = cursor.fetchone()
        cursor.close()
        conn.close()

        if not raffle:
            await message.reply_text("❌ Розыгрыш не найден")
            return

        if raffle['user_id'] != user['id']:
            await message.reply_text("❌ Вы не являетесь создателем этого розыгрыша")
            return

        # Завершаем розыгрыш
        result = RaffleManager.finish_raffle(raffle_id)

        if result['success']:
            winners_text = "🏆 Победители:\n\n"
            for winner in result['winners']:
                winners_text += (
                    f"{winner['place']} место: \n"
                    f"Билет №{winner['ticket_number']} - {winner['winner_first_name']}"
                    f"{' (@' + winner['winner_username'] + ')' if winner['winner_username'] else ''}\n"
                    f"Приз: {winner['prize_name']}\n\n"
                )

            await message.reply_text(f"✅ Розыгрыш завершен!\n\n{winners_text}")

            # Отправляем в каналы результаты
            channels = ChannelManager.get_user_channels(user['id'])
            for channel in channels:
                try:
                    await context.bot.send_message(
                        chat_id=channel['channel_id'],
                        text=f"🏆 РОЗЫГРЫШ ЗАВЕРШЕН! 🏆\n\n"
                             f"Победители:\n\n{winners_text}\n"
                             f"Поздравляем победителей! 🎉",
                        parse_mode='HTML'
                    )
                except Exception as e:
                    logger.error(f"Could not send results to channel {channel['channel_id']}: {e}")

        else:
            await message.reply_text(f"❌ Ошибка: {result['error']}")

    except Exception as e:
        logger.error(f"Error in handle_finish_raffle: {e}")
        await update.message.reply_text("❌ Ошибка при завершении розыгрыша")


async def handle_add_tickets(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Добавление билетов"""
    try:
        message = update.message
        user = UserManager.get_or_create_user(
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name
        )

        if not user:
            await message.reply_text("❌ Пользователь не найден")
            return

        # Получаем параметры из команды
        command_parts = message.text.split()
        if len(command_parts) < 3:
            await message.reply_text("❌ Использование: /add_tickets <ID_розыгрыша> <количество>")
            return

        raffle_id = command_parts[1]
        additional_tickets = int(command_parts[2])

        # Проверяем, что пользователь - создатель розыгрыша
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('SELECT user_id, ticket_type FROM raffles WHERE id = %s', (raffle_id,))
        raffle = cursor.fetchone()
        cursor.close()
        conn.close()

        if not raffle:
            await message.reply_text("❌ Розыгрыш не найден")
            return

        if raffle['user_id'] != user['id']:
            await message.reply_text("❌ Вы не являетесь создателем этого розыгрыша")
            return

        if raffle['ticket_type'] != 'unlimited':
            await message.reply_text("❌ Добавлять билеты можно только для неограниченных розыгрышей")
            return

        # Добавляем билеты
        result = TicketManager.add_more_tickets(raffle_id, additional_tickets)

        if result['success']:
            await message.reply_text(f"✅ {result['message']}")
        else:
            await message.reply_text(f"❌ {result['error']}")

    except Exception as e:
        logger.error(f"Error in handle_add_tickets: {e}")
        await update.message.reply_text("❌ Ошибка при добавлении билетов")

async def handle_channels(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Управление каналами пользователя"""
    message = update.message if update.message else update.callback_query.message
    user = UserManager.get_or_create_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        last_name=message.from_user.last_name
    )

    if not user:
        await message.reply_text("❌ Произошла ошибка. Попробуйте позже.")
        return

    channels = ChannelManager.get_user_channels(user['id'])

    if not channels:
        # Если каналов нет, показываем инструкцию по добавлению
        keyboard = [
            [InlineKeyboardButton("➕ Добавить канал", callback_data="add_channel_info")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await message.reply_text(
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
        # Показываем список каналов
        text = "📢 <b>Ваши каналы:</b>\n\n"

        for channel in channels:
            text += f"📺 {channel['channel_name']}\n"
            if channel['channel_username']:
                text += f"   @{channel['channel_username']}\n"
            text += f"   ID: {channel['channel_id']}\n\n"

        # Создаем клавиатуру с помощью list comprehension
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

        await message.reply_text(
            text,
            reply_markup=reply_markup,
            parse_mode='HTML'
        )