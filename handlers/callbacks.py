import logging

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    WebAppInfo
)
from telegram.ext import ContextTypes

from config import Config
from database import db

# Импорты менеджеров
from managers.user_manager import UserManager
from managers.channel_manager import ChannelManager
from managers.ticket_manager import TicketManager
from managers.stats_manager import UserStatsManager
from managers.application_manager import (
    show_pending_applications,
    approve_organizer_application,
    reject_organizer_application
)

# Импорты из других handler'ов (если нужны)
from .messages import (
    handle_become_organizer,
    handle_channels
)

from .webapp_handlers import handle_application_cancel
from managers.channel_manager import show_channels_list

# Логгер
logger = logging.getLogger(__name__)

# Обработчики callback'ов
async def handle_role_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка выбора роли пользователем"""
    query = update.callback_query
    await query.answer()

    try:
        user_choice = query.data

        # Получаем данные пользователя
        user = UserManager.get_or_create_user(
            telegram_id=query.from_user.id,
            username=query.from_user.username,
            first_name=query.from_user.first_name,
            last_name=query.from_user.last_name
        )

        # Проверяем, можно ли редактировать текущее сообщение
        try:
            # Пробуем получить текст сообщения - если его нет, значит это видео/фото
            if not query.message.text:
                raise ValueError("Message has no text")

            # Если есть текст - редактируем
            if user_choice == "role_user":
                await show_user_menu(query, context)
            elif user_choice == "role_organizer":
                await show_organizer_menu(query, context)

        except (AttributeError, ValueError):
            # Если нельзя редактировать (видео/фото) - отправляем новое сообщение
            if user_choice == "role_user":
                await send_new_user_menu(query, context)
            elif user_choice == "role_organizer":
                await send_new_organizer_menu(query, context)

    except Exception as e:
        logger.error(f"Error in handle_role_selection: {e}")
        # Fallback - отправляем новое сообщение
        try:
            if query.message:
                await query.message.reply_text(
                    "❌ Произошла ошибка. Попробуйте снова.\n\n"
                    "Используйте /menu для выбора роли.",
                    parse_mode='Markdown'
                )
        except:
            pass

async def handle_user_menu_actions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка действий в меню пользователя"""
    query = update.callback_query
    await query.answer()

    try:
        action = query.data

        if action == "user_active_raffles":
            await show_active_raffles_menu(query, context)
        elif action == "user_my_tickets":
            await handle_my_tickets_callback(query, context)
        elif action == "user_stats":
            await show_user_stats(query, context)
        elif action == "user_wins":
            await show_user_wins(query, context)
        elif action == "user_help":
            await show_user_help(query, context)
        elif action == "user_profile":
            await show_user_profile(query, context)
        elif action == "user_become_organizer":
            await handle_become_organizer(update, context)
        elif action == "search_raffles":
            await show_active_raffles_menu(query, context)
        elif action == "back_to_role_selection":
            await back_to_role_selection(update, context)
        elif action == "role_user":
            await show_user_menu(query, context)

    except Exception as e:
        logger.error(f"Error in handle_user_menu_actions: {e}")
        try:
            await query.message.reply_text("❌ Произошла ошибка. Попробуйте снова.")
        except:
            pass

async def handle_organizer_menu_actions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка действий в меню организатора"""
    query = update.callback_query
    await query.answer()

    try:
        action = query.data

        if action == "organizer_my_raffles":
            await show_organizer_raffles(query, context)
        elif action == "organizer_my_channels":
            await show_organizer_channels(query, context)
        elif action == "organizer_stats":
            await show_organizer_stats(query, context)
        elif action == "organizer_management":
            await show_organizer_management(query, context)
        elif action == "organizer_finance":
            await show_organizer_finance(query, context)
        elif action == "organizer_help":
            await show_organizer_help(query, context)
        elif action == "organizer_profile":
            await show_organizer_profile(query, context)
        elif action == "back_to_role_selection":
            await back_to_role_selection(update, context)  # Передаем update, а не query
        elif action == "role_organizer":
            await show_organizer_menu(query, context)

    except Exception as e:
        logger.error(f"Error in handle_organizer_menu_actions: {e}")
        await query.edit_message_text("❌ Произошла ошибка. Попробуйте снова.")

async def handle_admin_actions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка действий администратора"""
    query = update.callback_query
    await query.answer()

    try:
        action = query.data
        logger.info(f"Admin action received: {action}")

        if action.startswith('approve_application_'):
            user_id = int(action.split('_')[2])
            logger.info(f"Approving application for user_id: {user_id}")
            await approve_organizer_application(query, context, user_id)

        elif action.startswith('reject_application_'):
            user_id = int(action.split('_')[2])
            logger.info(f"Rejecting application for user_id: {user_id}")
            await reject_organizer_application(query, context, user_id)

        elif action == 'show_applications':
            await show_pending_applications(query, context)

        elif action == 'close_applications':
            await query.edit_message_text(
                "📋 Список заявок закрыт.",
                parse_mode='HTML'
            )

        elif action == 'cancel_application':
            await handle_application_cancel(update, context)

    except Exception as e:
        logger.error(f"Error in handle_admin_actions: {e}")
        await query.answer("❌ Ошибка обработки действия", show_alert=True)

async def back_to_role_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Возврат к выбору роли (с проверкой типа сообщения)"""
    query = update.callback_query
    await query.answer()

    keyboard = [
        [
            InlineKeyboardButton("🎫 Участник", callback_data="role_user"),
            InlineKeyboardButton("🏆 Организатор", callback_data="role_organizer")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    text = (
        "🎉 *Добро пожаловать в Winby!*\n\n"
        "🚀 *Платформа для честных розыгрышей в Telegram*\n\n"
        "🎯 *Для участников:*\n"
        "• Участвуйте в розыгрышах\n"
        "• Покупайте билеты\n"
        "• Выигрывайте ценные призы\n"
        "• Следите за результатами\n\n"
        "🏆 *Для организаторов:*\n"
        "• Создавайте розыгрыши за 5 минут\n"
        "• Настраивайте призы и билеты\n"
        "• Публикуйте в ваших каналах\n"
        "• Автоматическое определение победителей\n\n"
        "👇 *Выберите вашу роль чтобы начать:*"
    )

    try:
        # Проверяем, можно ли редактировать сообщение
        if query.message.text:
            await query.edit_message_text(
                text,
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
        else:
            # Если нельзя редактировать (видео/фото) - отправляем новое
            await query.message.reply_text(
                text,
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
    except Exception as e:
        logger.warning(f"Could not edit message in back_to_role_selection: {e}")
        # Fallback - отправляем новое сообщение
        if query.message:
            await query.message.reply_text(
                text,
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик callback кнопок"""
    query = update.callback_query
    await query.answer()

    try:
        logger.info(f"Callback received: {query.data} from {query.from_user.id}")

        if query.data.startswith('buy_ticket_'):
            raffle_id = query.data.split('_')[2]
            await handle_buy_ticket_callback(query, context, raffle_id)

        elif query.data.startswith('raffle_details_'):
            raffle_id = query.data.split('_')[2]
            await handle_raffle_details_callback(query, context, raffle_id)

        elif query.data == 'add_channel_info':
            await handle_add_channel_callback(query, context)

        elif query.data.startswith('remove_channel_'):
            channel_id = query.data.split('_')[2]
            await handle_remove_channel_callback(query, context, channel_id)

        elif query.data == 'manage_channels':
            # Обработка кнопки управления каналами
            await handle_channels(update, context)

        elif query.data == 'refresh_channels':
            # Обновление списка каналов
            await handle_channels(update, context)

    except Exception as e:
        logger.error(f"Callback error: {e}")
        await query.edit_message_text("❌ Ошибка обработки")

# Меню пользователя
async def show_user_menu(query, context):
    """Показывает меню для участника с кнопкой стать организатором"""
    user = UserManager.get_or_create_user(
        telegram_id=query.from_user.id,
        username=query.from_user.username,
        first_name=query.from_user.first_name,
        last_name=query.from_user.last_name
    )

    is_organizer = user.get('is_organizer', False) if user else False

    keyboard = [
        [
            InlineKeyboardButton("🎰 Активные розыгрыши", callback_data="user_active_raffles"),
            InlineKeyboardButton("🎫 Мои билеты", callback_data="user_my_tickets")
        ],
        [
            InlineKeyboardButton("📊 Моя статистика", callback_data="user_stats"),
            InlineKeyboardButton("🏆 Мои выигрыши", callback_data="user_wins")
        ],
        [
            InlineKeyboardButton("❓ Помощь", callback_data="user_help"),
            InlineKeyboardButton("👤 Профиль", callback_data="user_profile")
        ]
    ]

    # Добавляем кнопку "Стать организатором" если пользователь не организатор
    if not is_organizer:
        keyboard.append([
            InlineKeyboardButton("🚀 Стать организатором", callback_data="user_become_organizer")
        ])

    keyboard.append([
        InlineKeyboardButton("🔙 Назад к выбору роли", callback_data="back_to_role_selection")
    ])

    reply_markup = InlineKeyboardMarkup(keyboard)

    text = (
        "🎫 *Меню участника*\n\n"
        "Выберите действие:\n\n"
        "• 🎰 *Активные розыгрыши* - участвуйте в текущих розыгрышах\n"
        "• 🎫 *Мои билеты* - просмотр купленных билетов\n"
        "• 📊 *Моя статистика* - ваша статистика участия\n"
        "• 🏆 *Мои выигрыши* - список выигранных призов\n"
        "• ❓ *Помощь* - инструкции и справка\n"
        "• 👤 *Профиль* - информация о вашем аккаунте\n\n"
    )

    if not is_organizer:
        text += "💡 *Хотите создавать свои розыгрыши?*\n"
        text += "Нажмите «Стать организатором» чтобы подать заявку! 🚀"

    await query.edit_message_text(
        text,
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def send_new_user_menu(query, context):
    """Отправляет новое сообщение с меню пользователя"""
    keyboard = [
        [
            InlineKeyboardButton("🎰 Активные розыгрыши", callback_data="user_active_raffles"),
            InlineKeyboardButton("🎫 Мои билеты", callback_data="user_my_tickets")
        ],
        [
            InlineKeyboardButton("📊 Моя статистика", callback_data="user_stats"),
            InlineKeyboardButton("🏆 Мои выигрыши", callback_data="user_wins")
        ],
        [
            InlineKeyboardButton("❓ Помощь", callback_data="user_help"),
            InlineKeyboardButton("👤 Профиль", callback_data="user_profile")
        ],
        [
            InlineKeyboardButton("🔙 Назад к выбору роли", callback_data="back_to_role_selection")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    text = (
        "🎫 *Меню участника*\n\n"
        "Выберите действие:\n\n"
        "• 🎰 *Активные розыгрыши* - участвуйте в текущих розыгрышах\n"
        "• 🎫 *Мои билеты* - просмотр купленных билетов\n"
        "• 📊 *Моя статистика* - ваша статистика участия\n"
        "• 🏆 *Мои выигрыши* - список выигранных призов\n"
        "• ❓ *Помощь* - инструкции и справка\n"
        "• 👤 *Профиль* - информация о вашем аккаунте"
    )

    await query.message.reply_text(
        text,
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def show_active_raffles_menu(query, context):
    """Показывает активные розыгрыши для участия"""
    try:
        # Получаем активные розыгрыши из базы
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute('''
            SELECT r.*, u.username as organizer_username,
                   t.sold_tickets, t.total_tickets
            FROM raffles r
            LEFT JOIN users u ON r.user_id = u.id
            LEFT JOIN tickets t ON r.id = t.raffle_id
            WHERE r.is_active = TRUE AND (r.end_date IS NULL OR r.end_date > NOW())
            ORDER BY r.created_at DESC
            LIMIT 5
        ''')

        raffles = cursor.fetchall()
        cursor.close()
        conn.close()

        if not raffles:
            text = (
                "🎰 *Активные розыгрыши*\n\n"
                "📭 Сейчас нет активных розыгрышей.\n\n"
                "Следите за каналами или создайте свой розыгрыш!"
            )
            keyboard = [
                [InlineKeyboardButton("🔄 Обновить", callback_data="user_active_raffles")],
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_user")]
            ]
        else:
            text = "🎰 *Активные розыгрыши*\n\n"
            for raffle in raffles:
                status = "🟢 Активен"
                tickets_info = f"🎫 {raffle['sold_tickets'] or 0}/{raffle['total_tickets'] or '∞'}"
                price = "Бесплатно" if raffle['ticket_price'] == 0 else f"{raffle['ticket_price']} руб."

                text += f"🏆 *{raffle['title']}*\n"
                text += f"📝 {raffle['description'][:50]}...\n"
                text += f"{tickets_info} • {price} • {status}\n"
                text += f"🎯 [Участвовать](https://t.me/{context.bot.username}?start=raffle_{raffle['id']})\n\n"

            keyboard = [
                [InlineKeyboardButton("🔄 Обновить список", callback_data="user_active_raffles")],
                [InlineKeyboardButton("🔍 Найти еще", callback_data="search_raffles")],
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_user")]
            ]

        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown',
            disable_web_page_preview=True
        )

    except Exception as e:
        logger.error(f"Error showing active raffles: {e}")
        await query.edit_message_text(
            "❌ Ошибка загрузки розыгрышей",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_user")]
            ])
        )

async def handle_my_tickets_callback(query, context):
    """Показывает билеты пользователя через callback"""
    try:
        user = UserManager.get_or_create_user(
            telegram_id=query.from_user.id,
            username=query.from_user.username,
            first_name=query.from_user.first_name,
            last_name=query.from_user.last_name
        )

        tickets = TicketManager.get_user_tickets(user['telegram_id'])

        if not tickets:
            text = (
                "🎫 *Ваши билеты*\n\n"
                "📭 У вас пока нет купленных билетов.\n\n"
                "Участвуйте в розыгрышах чтобы увидеть здесь свои билеты! 🎯"
            )
        else:
            text = "🎫 *ВАШИ БИЛЕТЫ*\n\n"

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
                text += f"🏆 *{data['title']}*\n"
                text += f"🆔 Розыгрыш: #{raffle_id}\n"
                text += f"🎫 Билеты: {', '.join(f'#{num}' for num in sorted(data['tickets']))}\n\n"

            text += f"📊 *Всего билетов:* {len(tickets)}\n"
            text += f"🎯 *Участвуете в розыгрышах:* {len(tickets_by_raffle)}\n\n"
            text += "🍀 Удачи в розыгрышах!"

        keyboard = [
            [InlineKeyboardButton("🔄 Обновить", callback_data="user_my_tickets")],
            [InlineKeyboardButton("🎰 Участвовать", callback_data="user_active_raffles")],
            [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_user")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error showing user tickets: {e}")
        await query.edit_message_text(
            "❌ Ошибка загрузки билетов",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_user")]
            ])
        )


async def show_user_stats(query, context):
    """Показывает статистику пользователя"""
    try:
        user = UserManager.get_or_create_user(telegram_id=query.from_user.id)
        tickets = TicketManager.get_user_tickets(user['telegram_id'])

        # Простая статистика
        total_tickets = len(tickets)
        unique_raffles = len(set(ticket['raffle_id'] for ticket in tickets))

        # Получаем информацию о выигрышах (упрощенно)
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('''
            SELECT COUNT(*) as wins_count 
            FROM winner_tickets 
            WHERE winner_telegram_id = %s
        ''', (user['telegram_id'],))
        wins_result = cursor.fetchone()
        cursor.close()
        conn.close()

        wins_count = wins_result['wins_count'] if wins_result else 0

        text = (
            "📊 *Ваша статистика*\n\n"
            f"🎫 *Куплено билетов:* {total_tickets}\n"
            f"🎯 *Участвовал в розыгрышах:* {unique_raffles}\n"
            f"🏆 *Выиграно призов:* {wins_count}\n"
            f"📈 *Процент побед:* {wins_count / max(total_tickets, 1) * 100:.1f}%\n\n"
        )

        if wins_count > 0:
            text += "🎉 Отличные результаты! Продолжайте в том же духе! 💪\n"
        elif total_tickets > 0:
            text += "🍀 Удачи в следующих розыгрышах! Ваш выигрыш уже близко! ✨\n"
        else:
            text += "🎰 Начните участвовать в розыгрышах - и эта статистика заполнится! 🚀\n"

        keyboard = [
            [InlineKeyboardButton("🎫 Мои билеты", callback_data="user_my_tickets")],
            [InlineKeyboardButton("🏆 Мои выигрыши", callback_data="user_wins")],
            [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_user")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error showing user stats: {e}")
        await query.edit_message_text(
            "❌ Ошибка загрузки статистики",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_user")]
            ])
        )


async def show_user_wins(query, context):
    """Показывает выигрыши пользователя"""
    try:
        user = UserManager.get_or_create_user(telegram_id=query.from_user.id)

        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('''
            SELECT wt.*, p.prize_name, r.title as raffle_title
            FROM winner_tickets wt
            LEFT JOIN prizes p ON wt.raffle_id = p.raffle_id AND wt.place = p.place
            LEFT JOIN raffles r ON wt.raffle_id = r.id
            WHERE wt.winner_telegram_id = %s
            ORDER BY wt.drawn_at DESC
        ''', (user['telegram_id'],))

        wins = cursor.fetchall()
        cursor.close()
        conn.close()

        if not wins:
            text = (
                "🏆 *Ваши выигрыши*\n\n"
                "📭 У вас пока нет выигранных призов.\n\n"
                "Участвуйте в розыгрышах - и этот список обязательно пополнится! 🎯"
            )
        else:
            text = "🏆 *ВАШИ ВЫИГРЫШИ*\n\n"

            for win in wins:
                place_emoji = {1: "🥇", 2: "🥈", 3: "🥉"}.get(win['place'], "🎯")
                drawn_date = win['drawn_at'].strftime('%d.%m.%Y') if win['drawn_at'] else "Не определено"

                text += f"{place_emoji} *{win['place']} место*\n"
                text += f"🏆 *Розыгрыш:* {win['raffle_title']}\n"
                text += f"🎁 *Приз:* {win['prize_name']}\n"
                text += f"📅 *Дата:* {drawn_date}\n\n"

            text += f"🎉 *Всего выиграно призов:* {len(wins)}"

        keyboard = [
            [InlineKeyboardButton("🎰 Участвовать", callback_data="user_active_raffles")],
            [InlineKeyboardButton("📊 Статистика", callback_data="user_stats")],
            [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_user")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error showing user wins: {e}")
        await query.edit_message_text(
            "❌ Ошибка загрузки выигрышей",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_user")]
            ])
        )


async def show_user_help(query, context):
    """Показывает справку для пользователя"""
    text = (
        "❓ *Помощь для участника*\n\n"
        "*Как участвовать в розыгрышах:*\n"
        "1. Нажмите «Активные розыгрыши»\n"
        "2. Выберите понравившийся розыгрыш\n"
        "3. Нажмите кнопку «Участвовать»\n"
        "4. Оплатите билет (если требуется)\n\n"

        "*Ваши билеты:*\n"
        "• Все купленные билеты хранятся в разделе «Мои билеты»\n"
        "• Сохраняйте номера билетов до окончания розыгрыша\n"
        "• Результаты автоматически появятся в «Мои выигрыши»\n\n"

        "*Получение призов:*\n"
        "• При выигрыше организатор свяжется с вами\n"
        "• Убедитесь, что ваш профиль в Telegram открыт\n"
        "• Сообщения от организатора приходят из этого бота\n\n"

        "*Нужна дополнительная помощь?*\n"
        "Обращайтесь к @support для консультации"
    )

    keyboard = [
        [InlineKeyboardButton("🎰 К розыгрышам", callback_data="user_active_raffles")],
        [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_user")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await query.edit_message_text(
        text,
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def show_user_profile(query, context):
    """Показывает профиль пользователя"""
    try:
        user = UserManager.get_or_create_user(
            telegram_id=query.from_user.id,
            username=query.from_user.username,
            first_name=query.from_user.first_name,
            last_name=query.from_user.last_name
        )

        text = (
            "👤 *Ваш профиль*\n\n"
            f"🆔 *ID:* {user['telegram_id']}\n"
            f"👤 *Имя:* {user.get('first_name', 'Не указано')}\n"
            f"📱 *Username:* @{user.get('username', 'Не указан')}\n"
            f"📅 *Зарегистрирован:* {user['created_at'].strftime('%d.%m.%Y')}\n\n"

            "*Статистика:*\n"
            "• Участвует в розыгрышах\n"
            "• Покупает билеты\n"
            "• Выигрывает призы\n\n"

            "🎉 Спасибо, что используете Winby!"
        )

        keyboard = [
            [InlineKeyboardButton("📊 Статистика", callback_data="user_stats")],
            [InlineKeyboardButton("🎫 Мои билеты", callback_data="user_my_tickets")],
            [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_user")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error showing user profile: {e}")
        await query.edit_message_text(
            "❌ Ошибка загрузки профиля",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_user")]
            ])
        )

# Меню организатора
async def show_organizer_menu(query, context):
    """Показывает меню для организатора с проверкой прав"""
    user = UserManager.get_or_create_user(
        telegram_id=query.from_user.id,
        username=query.from_user.username,
        first_name=query.from_user.first_name,
        last_name=query.from_user.last_name
    )

    # Проверяем, является ли пользователь организатором
    if not user or not user.get('is_organizer', False):
        text = (
            "❌ *Доступ запрещен*\n\n"
            "Вы не являетесь организатором.\n\n"
            "Хотите создавать свои розыгрыши?\n"
            "Подайте заявку на становление организатором!"
        )

        keyboard = [
            [
                InlineKeyboardButton("🚀 Подать заявку", callback_data="user_become_organizer"),
                InlineKeyboardButton("🎫 Меню участника", callback_data="role_user")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
        return

    # Если пользователь организатор - показываем обычное меню
    keyboard = [
        [
            InlineKeyboardButton("🌐 Создать розыгрыш", web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp")),
            InlineKeyboardButton("⚙️ Мои розыгрыши", callback_data="organizer_my_raffles")
        ],
        [
            InlineKeyboardButton("📢 Мои каналы", callback_data="organizer_my_channels"),
            InlineKeyboardButton("📊 Статистика", callback_data="organizer_stats")
        ],
        [
            InlineKeyboardButton("💼 Управление", callback_data="organizer_management"),
            InlineKeyboardButton("💰 Финансы", callback_data="organizer_finance")
        ],
        [
            InlineKeyboardButton("❓ Помощь", callback_data="organizer_help"),
            InlineKeyboardButton("👑 Профиль", callback_data="organizer_profile")
        ],
        [
            InlineKeyboardButton("🔙 Назад к выбору роли", callback_data="back_to_role_selection")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    text = (
        "🏆 *Меню организатора*\n\n"
        "Выберите действие:\n\n"
        "• 🌐 *Создать розыгрыш* - через веб-приложение\n"
        "• ⚙️ *Мои розыгрыши* - управление созданными\n"
        "• 📢 *Мои каналы* - настройка каналов\n"
        "• 📊 *Статистика* - аналитика розыгрышей\n"
        "• 💼 *Управление* - дополнительные настройки\n"
        "• 💰 *Финансы* - выручка и платежи\n"
        "• ❓ *Помощь* - инструкции для организаторов\n"
        "• 👑 *Профиль* - информация об организаторе"
    )

    await query.edit_message_text(
        text,
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def send_new_organizer_menu(query, context):
    """Отправляет новое сообщение с меню организатора с проверкой прав"""
    # Получаем данные пользователя
    user = UserManager.get_or_create_user(
        telegram_id=query.from_user.id,
        username=query.from_user.username,
        first_name=query.from_user.first_name,
        last_name=query.from_user.last_name
    )

    # Проверяем, является ли пользователь организатором
    if not user or not user.get('is_organizer', False):
        text = (
            "❌ *Доступ запрещен*\n\n"
            "Вы не являетесь организатором.\n\n"
            "Хотите создавать свои розыгрыши?\n"
            "Подайте заявку на становление организатором!"
        )

        keyboard = [
            [
                InlineKeyboardButton("🚀 Подать заявку", callback_data="user_become_organizer"),
                InlineKeyboardButton("🎫 Меню участника", callback_data="role_user")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.message.reply_text(
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
        return

    # Если пользователь организатор - показываем обычное меню
    keyboard = [
        [
            InlineKeyboardButton("🌐 Создать розыгрыш", web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp")),
            InlineKeyboardButton("⚙️ Мои розыгрыши", callback_data="organizer_my_raffles")
        ],
        [
            InlineKeyboardButton("📢 Мои каналы", callback_data="organizer_my_channels"),
            InlineKeyboardButton("📊 Статистика", callback_data="organizer_stats")
        ],
        [
            InlineKeyboardButton("💼 Управление", callback_data="organizer_management"),
            InlineKeyboardButton("💰 Финансы", callback_data="organizer_finance")
        ],
        [
            InlineKeyboardButton("❓ Помощь", callback_data="organizer_help"),
            InlineKeyboardButton("👑 Профиль", callback_data="organizer_profile")
        ],
        [
            InlineKeyboardButton("🔙 Назад к выбору роли", callback_data="back_to_role_selection")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    text = (
        "🏆 *Меню организатора*\n\n"
        "Выберите действие:\n\n"
        "• 🌐 *Создать розыгрыш* - через веб-приложение\n"
        "• ⚙️ *Мои розыгрыши* - управление созданными\n"
        "• 📢 *Мои каналы* - настройка каналов\n"
        "• 📊 *Статистика* - аналитика розыгрышей\n"
        "• 💼 *Управление* - дополнительные настройки\n"
        "• 💰 *Финансы* - выручка и платежи\n"
        "• ❓ *Помощь* - инструкции для организаторов\n"
        "• 👑 *Профиль* - информация об организаторе"
    )

    await query.message.reply_text(
        text,
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def show_organizer_raffles(query, context):
    """Показывает розыгрыши организатора"""
    try:
        user = UserManager.get_or_create_user(telegram_id=query.from_user.id)

        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('''
            SELECT r.*, t.sold_tickets, t.total_tickets
            FROM raffles r
            LEFT JOIN tickets t ON r.id = t.raffle_id
            WHERE r.user_id = %s
            ORDER BY r.created_at DESC
            LIMIT 10
        ''', (user['id'],))

        raffles = cursor.fetchall()
        cursor.close()
        conn.close()

        if not raffles:
            text = (
                "⚙️ *Мои розыгрыши*\n\n"
                "📭 У вас пока нет созданных розыгрышей.\n\n"
                "Создайте первый розыгрыш через веб-приложение!"
            )
            keyboard = [
                [InlineKeyboardButton("🌐 Создать розыгрыш", web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp"))],
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
            ]
        else:
            text = "⚙️ *МОИ РОЗЫГРЫШИ*\n\n"

            for raffle in raffles:
                status = "🟢 Активен" if raffle['is_active'] else "⚪ Завершен"
                tickets_sold = raffle['sold_tickets'] or 0
                total_tickets = raffle['total_tickets'] or '∞'

                text += f"🏆 *{raffle['title']}*\n"
                text += f"🆔 ID: #{raffle['id']}\n"
                text += f"🎫 Билеты: {tickets_sold}/{total_tickets}\n"
                text += f"📊 Статус: {status}\n\n"

            text += f"📈 *Всего розыгрышей:* {len(raffles)}"

            keyboard = [
                [InlineKeyboardButton("🌐 Создать новый", web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp"))],
                [InlineKeyboardButton("📊 Статистика", callback_data="organizer_stats")],
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
            ]

        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error showing organizer raffles: {e}")
        await query.edit_message_text(
            "❌ Ошибка загрузки розыгрышей",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
            ])
        )

async def show_organizer_channels(query, context):
    """Показывает каналы организатора"""
    try:
        user = UserManager.get_or_create_user(telegram_id=query.from_user.id)
        channels = ChannelManager.get_user_channels(user['id'])

        if not channels:
            text = (
                "📢 *Мои каналы*\n\n"
                "📭 У вас пока нет добавленных каналов.\n\n"
                "Добавьте бота в канал как администратора и перешлите сообщение из канала боту."
            )
            keyboard = [
                [InlineKeyboardButton("📋 Инструкция", callback_data="organizer_help")],
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
            ]
        else:
            text = "📢 *МОИ КАНАЛЫ*\n\n"

            for channel in channels:
                username_display = f"@{channel['channel_username']}" if channel[
                    'channel_username'] else f"ID: {channel['channel_id']}"
                text += f"📺 *{channel['channel_name']}*\n"
                text += f"   {username_display}\n\n"

            text += f"📈 *Всего каналов:* {len(channels)}"

            keyboard = [
                [InlineKeyboardButton("🔄 Обновить список", callback_data="organizer_my_channels")],
                [InlineKeyboardButton("🌐 Создать розыгрыш", web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp"))],
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
            ]

        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error showing organizer channels: {e}")
        await query.edit_message_text(
            "❌ Ошибка загрузки каналов",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
            ])
        )

async def show_organizer_stats(query, context):
    """Показывает статистику организатора"""
    try:
        user = UserManager.get_or_create_user(telegram_id=query.from_user.id)
        stats = UserStatsManager.get_user_stats(user['id'])

        if not stats:
            stats = {
                'total_raffles': 0,
                'active_raffles': 0,
                'total_tickets_sold': 0,
                'total_revenue': 0,
                'total_channels': 0
            }

        text = (
            "📊 *Статистика организатора*\n\n"
            f"🏆 *Создано розыгрышей:* {stats.get('total_raffles', 0)}\n"
            f"🟢 *Активных сейчас:* {stats.get('active_raffles', 0)}\n"
            f"🎫 *Продано билетов:* {stats.get('total_tickets_sold', 0)}\n"
            f"💰 *Общая выручка:* {stats.get('total_revenue', 0):.2f} руб.\n"
            f"📢 *Каналов подключено:* {stats.get('total_channels', 0)}\n\n"
        )

        if stats.get('total_raffles', 0) > 0:
            avg_tickets = stats.get('total_tickets_sold', 0) / max(stats.get('total_raffles', 1), 1)
            text += f"📈 *Среднее билетов на розыгрыш:* {avg_tickets:.1f}\n"
            text += f"💵 *Средняя выручка с розыгрыша:* {stats.get('total_revenue', 0) / max(stats.get('total_raffles', 1), 1):.2f} руб.\n\n"

        if stats.get('total_raffles', 0) == 0:
            text += "🎯 Создайте первый розыгрыш чтобы увидеть полную статистику! 🚀\n"
        elif stats.get('total_tickets_sold', 0) > 0:
            text += "📈 Отличные результаты! Продолжайте радовать участников! 💪\n"
        else:
            text += "🎪 Начните продвигать розыгрыши в каналах! 📢\n"

        keyboard = [
            [InlineKeyboardButton("⚙️ Мои розыгрыши", callback_data="organizer_my_raffles")],
            [InlineKeyboardButton("🌐 Создать новый", web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp"))],
            [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error showing organizer stats: {e}")
        await query.edit_message_text(
            "❌ Ошибка загрузки статистики",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
            ])
        )


async def show_organizer_management(query, context):
    """Показывает меню управления"""
    text = (
        "💼 *Управление организатора*\n\n"
        "*Доступные действия:*\n\n"
        "• 📋 *Шаблоны розыгрышей* - быстрый старт\n"
        "• ⚙️ *Настройки бота* - персонализация\n"
        "• 👥 *Управление участниками* - база данных\n"
        "• 📢 *Автопостинг* - автоматическая публикация\n"
        "• 🔔 *Уведомления* - настройка оповещений\n\n"

        "*Быстрые команды:*\n"
        "• `/finish_raffle ID` - завершить розыгрыш\n"
        "• `/add_tickets ID КОЛИЧЕСТВО` - добавить билеты\n"
        "• `/tickets ID` - выгрузить таблицу билетов\n\n"

        "⚡ *Эта функциональность в разработке*"
    )

    keyboard = [
        [InlineKeyboardButton("⚙️ Мои розыгрыши", callback_data="organizer_my_raffles")],
        [InlineKeyboardButton("📊 Статистика", callback_data="organizer_stats")],
        [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await query.edit_message_text(
        text,
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )


async def show_organizer_finance(query, context):
    """Показывает финансовую информацию"""
    try:
        user = UserManager.get_or_create_user(telegram_id=query.from_user.id)
        stats = UserStatsManager.get_user_stats(user['id'])

        total_revenue = stats.get('total_revenue', 0) if stats else 0

        text = (
            "💰 *Финансы организатора*\n\n"
            f"💵 *Общая выручка:* {total_revenue:.2f} руб.\n"
            f"📊 *Продано билетов:* {stats.get('total_tickets_sold', 0) if stats else 0}\n\n"

            "*Статистика по ценам:*\n"
            "• 🎫 Бесплатные розыгрыши: для привлечения аудитории\n"
            "• 💰 Платные розыгрыши: для монетизации\n"
            "• 🏆 Премиум розыгрыши: с ценными призами\n\n"

            "*Рекомендации:*\n"
            "• Начинайте с бесплатных розыгрышей\n"
            "• Постепенно увеличивайте цену билетов\n"
            "• Анализируйте статистику продаж\n\n"

            "💡 *Совет:* Цена билета должна соответствовать ценности призов!"
        )

        keyboard = [
            [InlineKeyboardButton("📊 Общая статистика", callback_data="organizer_stats")],
            [InlineKeyboardButton("🌐 Создать розыгрыш", web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp"))],
            [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error showing organizer finance: {e}")
        await query.edit_message_text(
            "❌ Ошибка загрузки финансов",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
            ])
        )


async def show_organizer_help(query, context):
    """Показывает справку для организатора"""
    text = (
        "❓ *Помощь для организатора*\n\n"
        "*Как создать розыгрыш:*\n"
        "1. Нажмите «Создать розыгрыш»\n"
        "2. Заполните основную информацию\n"
        "3. Добавьте призы для победителей\n"
        "4. Настройте параметры билетов\n"
        "5. Выберите каналы для публикации\n"
        "6. Проверьте данные и создайте\n\n"

        "*Добавление каналов:*\n"
        "1. Добавьте бота в канал как администратора\n"
        "2. Дайте права на отправку сообщений\n"
        "3. Перешлите сообщение из канала боту\n"
        "4. Канал автоматически добавится в список\n\n"

        "*Управление розыгрышами:*\n"
        "• Используйте команду `/finish_raffle ID` для завершения\n"
        "• Победители определяются автоматически\n"
        "• Уведомления отправляются победителям\n\n"

        "*Советы по продвижению:*\n"
        "• Создавайте attractive призы\n"
        "• Используйте качественные медиа\n"
        "• Публикуйте в нескольких каналах\n"
        "• Анализируйте статистику\n\n"

        "*Нужна помощь?*\n"
        "Обращайтесь к @support для консультации"
    )

    keyboard = [
        [InlineKeyboardButton("🌐 Создать розыгрыш", web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp"))],
        [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await query.edit_message_text(
        text,
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )


async def show_organizer_profile(query, context):
    """Показывает профиль организатора"""
    try:
        user = UserManager.get_or_create_user(
            telegram_id=query.from_user.id,
            username=query.from_user.username,
            first_name=query.from_user.first_name,
            last_name=query.from_user.last_name
        )

        stats = UserStatsManager.get_user_stats(user['id'])

        text = (
            "👑 *Профиль организатора*\n\n"
            f"🆔 *ID:* {user['telegram_id']}\n"
            f"👤 *Имя:* {user.get('first_name', 'Не указано')}\n"
            f"📱 *Username:* @{user.get('username', 'Не указан')}\n"
            f"📅 *Зарегистрирован:* {user['created_at'].strftime('%d.%m.%Y')}\n\n"

            "*Достижения:*\n"
        )

        if stats:
            text += f"• 🏆 Создано розыгрышей: {stats.get('total_raffles', 0)}\n"
            text += f"• 🎫 Продано билетов: {stats.get('total_tickets_sold', 0)}\n"
            text += f"• 💰 Выручка: {stats.get('total_revenue', 0):.2f} руб.\n"
            text += f"• 📢 Каналов: {stats.get('total_channels', 0)}\n\n"
        else:
            text += "• 📊 Статистика пока не доступна\n\n"

        text += "🎉 Спасибо, что используете Winby для организации розыгрышей!"

        keyboard = [
            [InlineKeyboardButton("📊 Статистика", callback_data="organizer_stats")],
            [InlineKeyboardButton("⚙️ Мои розыгрыши", callback_data="organizer_my_raffles")],
            [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error showing organizer profile: {e}")
        await query.edit_message_text(
            "❌ Ошибка загрузки профиля",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад в меню", callback_data="role_organizer")]
            ])
        )

async def handle_buy_ticket_callback(query, context, raffle_id):
    """Обработка нажатия кнопки 'Купить билет'"""
    try:
        # Получаем информацию о пользователе
        user = UserManager.get_or_create_user(
            telegram_id=query.from_user.id,
            username=query.from_user.username,
            first_name=query.from_user.first_name,
            last_name=query.from_user.last_name
        )

        if not user:
            await query.answer("❌ Ошибка: пользователь не найден", show_alert=True)
            return

        # Покупаем билет
        result = TicketManager.buy_ticket(
            raffle_id=raffle_id,
            buyer_telegram_id=user['telegram_id'],
            buyer_username=user['username'],
            buyer_first_name=user['first_name'],
            ticket_price=0
        )

        if result['success']:
            ticket_info = result['ticket']
            message = (
                f"🎫 Билет успешно приобретен!\n"
                f"Номер билета: {ticket_info['ticket_number']}\n"
                f"Розыгрыш: #{raffle_id}\n\n"
                f"Результаты будут объявлены после завершения розыгрыша!"
            )

            # Отправляем подробности в личные сообщения
            try:
                await context.bot.send_message(
                    chat_id=user['telegram_id'],
                    text=f"✅ Вы приобрели билет:\n\n"
                         f"🎫 Номер: {ticket_info['ticket_number']}\n"
                         f"🏆 Розыгрыш: #{raffle_id}\n"
                         f"📅 Сохраните этот номер до окончания розыгрыша!\n\n"
                         f"Удачи! 🍀"
                )
            except Exception as e:
                logger.error(f"Could not send ticket details to user: {e}")

            await query.answer("✅ Билет приобретен! Подробности отправлены в личные сообщения")

        else:
            await query.answer(f"❌ {result['error']}", show_alert=True)

    except Exception as e:
        logger.error(f"Error in handle_buy_ticket: {e}")
        await query.answer("❌ Ошибка при покупке билета", show_alert=True)


async def handle_raffle_details_callback(query, context, raffle_id):
    """Обработка нажатия кнопки 'Подробнее'"""
    conn = db.get_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Получаем детальную информацию о розыгрыше
        cursor.execute('''
            SELECT r.*, 
                   t.sold_tickets as tickets_sold,
                   (t.total_tickets - t.sold_tickets) as tickets_available
            FROM raffles r
            LEFT JOIN tickets t ON r.id = t.raffle_id
            WHERE r.id = %s
        ''', (raffle_id,))

        raffle = cursor.fetchone()

        if raffle:
            # Формируем детальное сообщение
            details_text = f"📋 <b>Детали розыгрыша</b>\n\n"
            details_text += f"🏆 <b>Название:</b> {raffle['title']}\n"
            details_text += f"📝 <b>Описание:</b> {raffle['description']}\n\n"

            if raffle['max_tickets']:
                available = raffle['max_tickets'] - raffle['tickets_sold']
                details_text += f"<b>Билетов продано:</b> {raffle['tickets_sold']}\n"
                details_text += f"<b>Билетов доступно:</b> {available}\n"

            if raffle['start_date']:
                start_date = raffle['start_date'].strftime('%d.%m.%Y %H:%M')
                details_text += f"<b>Начало:</b> {start_date}\n"

            if raffle['end_date']:
                end_date = raffle['end_date'].strftime('%d.%m.%Y %H:%M')
                details_text += f"<b>Завершение:</b> {end_date}\n"

            # Получаем призы
            cursor.execute('''
                SELECT place, prize_name, prize_description
                FROM prizes 
                WHERE raffle_id = %s 
                ORDER BY place
            ''', (raffle_id,))
            prizes = cursor.fetchall()

            details_text += "\n<b>Призы:</b>\n"
            for prize in prizes:
                details_text += f"🏆 {prize['place']} место: {prize['prize_name']}\n"
                if prize['prize_description']:
                    details_text += f"   {prize['prize_description']}\n"

            # Отправляем сообщение пользователю
            await context.bot.send_message(
                chat_id=query.from_user.id,
                text=details_text,
                parse_mode='HTML'
            )

            await query.answer("📋 Детали отправлены в личные сообщения")
        else:
            await query.answer("❌ Розыгрыш не найден", show_alert=True)

    except Exception as e:
        logger.error(f"Error in handle_raffle_details: {e}")
        await query.answer("❌ Ошибка при получении деталей", show_alert=True)
    finally:
        cursor.close()
        conn.close()


async def handle_add_channel_callback(query, context):
    """Обработка добавления канала"""
    try:
        bot_username = (await context.bot.get_me()).username
        instruction_text = (
            "📋 <b>Инструкция по добавлению канала:</b>\n\n"
            "1. Добавьте бота @{} в ваш канал как администратора\n"
            "2. Убедитесь, что бот имеет права:\n"
            "   • Отправка сообщений\n"
            "   • Редактирование сообщений\n"
            "   • Добавление пользователей (опционально)\n"
            "3. Перешлите любое сообщение из канала боту\n"
            "4. Бот автоматически добавит канал в список\n\n"
            "<i>После этого вы сможете отправлять розыгрыши в этот канал!</i>"
        ).format(bot_username)

        await context.bot.send_message(
            query.from_user.id,
            instruction_text,
            parse_mode='HTML'
        )

        await query.answer("📋 Инструкция отправлена")

    except Exception as e:
        logger.error(f"Error in handle_add_channel: {e}")
        await query.answer("❌ Ошибка", show_alert=True)


async def handle_remove_channel_callback(query, context, channel_id):
    """Обработка удаления канала"""
    try:
        user = UserManager.get_or_create_user(
            telegram_id=query.from_user.id,
            username=query.from_user.username,
            first_name=query.from_user.first_name,
            last_name=query.from_user.last_name
        )

        if ChannelManager.remove_channel(user['id'], channel_id):
            await query.answer("✅ Канал удален")
            # Просто отправляем новое сообщение с обновленным списком
            await show_channels_list(query, context, user)
        else:
            await query.answer("❌ Ошибка при удалении канала", show_alert=True)

    except Exception as e:
        logger.error(f"Error in handle_remove_channel: {e}")
        await query.answer("❌ Ошибка", show_alert=True)