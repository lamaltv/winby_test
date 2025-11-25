import html
import logging
import os

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    WebAppInfo,
    InputFile
)
from telegram.ext import ContextTypes

from config import Config
from database import db

# Импорты менеджеров
from managers.user_manager import UserManager
from managers.channel_manager import ChannelManager
from managers.stats_manager import UserStatsManager
from managers.application_manager import (
    OrganizerApplicationManager,
    notify_admin_about_application,
)
from handlers.commands import (
    handle_channels,
    handle_menu,
)
from managers.ticket_manager import TicketManager
from managers.payment_manager import TestPaymentManager
from .webapp_handlers import request_application_data

# Логгер
logger = logging.getLogger(__name__)

# Обработчики сообщений
async def handle_text_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка всех текстовых сообщений для reply-кнопок и заявок"""
    message = update.message
    text = message.text.strip()

    # Проверяем, находится ли пользователь в процессе подачи заявки
    application_step = context.user_data.get('application_step')

    if application_step == 'waiting_channel':
        await handle_application_channel(update, context)
        return
    elif application_step == 'waiting_text':
        await handle_application_text(update, context)
        return

    # Обычные команды меню
    if text == '🎫 Мои билеты':
        await handle_my_tickets(update, context)
    elif text == '🎰 Активные розыгрыши':
        await show_active_raffles(update, context)
    elif text == '⚙️ Мои розыгрыши':
        await show_raffle_management(update, context)
    elif text == '📊 Статистика':
        await show_stats_reply(update, context)
    elif text == '📢 Мои каналы':
        await handle_channels(update, context)
    elif text == '🌐 Создать розыгрыш':
        await show_webapp_button(update, context)
    elif text == '❓ Помощь':
        await show_help(update, context)
    elif text == '📱 Мой профиль':
        user = UserManager.get_or_create_user(telegram_id=message.from_user.id)
        await send_profile_info(update, context, user)
    else:
        # Если сообщение не распознано, показываем меню
        await handle_menu(update, context)

async def handle_forwarded_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка пересланных сообщений для добавления каналов"""
    try:
        message = update.message
        if not message or not message.forward_from_chat:
            return

        if message.forward_from_chat.type in ['channel', 'group']:
            user = UserManager.get_or_create_user(
                telegram_id=message.from_user.id,
                username=message.from_user.username,
                first_name=message.from_user.first_name,
                last_name=message.from_user.last_name
            )

            chat = message.forward_from_chat
            channel_added = ChannelManager.add_channel(
                user_id=user['id'],
                channel_id=chat.id,
                channel_name=chat.title,
                channel_username=chat.username
            )

            if channel_added:
                await message.reply_text(
                    f"✅ Канал <b>{chat.title}</b> успешно добавлен!\n\n"
                    f"Теперь вы можете отправлять розыгрыши в этот канал.",
                    parse_mode='HTML'
                )
            else:
                await message.reply_text(
                    "❌ Не удалось добавить канал. Убедитесь, что бот добавлен как администратор."
                )

    except Exception as e:
        logger.error(f"Error handling forwarded message: {e}")
        if update.message:
            await update.message.reply_text("❌ Произошла ошибка при добавлении канала.")

async def handle_application_channel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обрабатывает получение ссылки на канал"""
    try:
        message = update.message
        user_id = context.user_data.get('application_user_id')

        if not user_id or context.user_data.get('application_step') != 'waiting_channel':
            return

        channel_link = message.text.strip()

        # Простая валидация ссылки
        if not (channel_link.startswith('https://t.me/') or channel_link.startswith('@')):
            await message.reply_text(
                "❌ Пожалуйста, пришлите корректную ссылку на Telegram канал.\n"
                "Пример: https://t.me/your_channel или @your_channel\n\n"
                "Попробуйте еще раз:"
            )
            return

        # Сохраняем ссылку и переходим к следующему шагу
        context.user_data['application_channel'] = channel_link
        context.user_data['application_step'] = 'waiting_text'

        text = (
            "✅ <b>Ссылка принята!</b>\n\n"
            "Теперь расскажите о ваших планах:\n\n"
            "• Какие розыгрыши планируете проводить?\n"
            "• Для какой аудитории?\n"
            "• Какой у вас опыт?\n"
            "• Какие призы планируете разыгрывать?\n\n"
            "Опишите все подробно - это поможет нам быстрее рассмотреть вашу заявку! ✍️"
        )

        keyboard = [
            [InlineKeyboardButton("❌ Отмена", callback_data="cancel_application")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await message.reply_text(
            text,
            reply_markup=reply_markup,
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error handling application channel: {e}")


async def handle_application_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обрабатывает получение текста заявки"""
    try:
        message = update.message
        user_id = context.user_data.get('application_user_id')
        channel_link = context.user_data.get('application_channel')

        if not user_id or context.user_data.get('application_step') != 'waiting_text':
            return

        application_text = message.text.strip()

        if len(application_text) < 20:
            await message.reply_text(
                "❌ Пожалуйста, опишите ваши планы более подробно (минимум 20 символов).\n\n"
                "Расскажите о том, какие розыгрыши планируете проводить:"
            )
            return

        # Создаем заявку в базе данных
        application_id = OrganizerApplicationManager.create_application(
            user_id, channel_link, application_text
        )

        if application_id:
            # Отправляем уведомление администратору
            await notify_admin_about_application(update, context, user_id, channel_link, application_text)

            # Подтверждаем пользователю (используем HTML для надежности)
            text = (
                "✅ <b>Заявка отправлена!</b>\n\n"
                "Спасибо за вашу заявку на становление организатором! 🎉\n\n"
                "📋 <b>Детали заявки:</b>\n"
                f"• Канал: {html.escape(channel_link)}\n"
                f"• Текст: {html.escape(application_text[:100])}...\n\n"
                "⏰ Мы рассмотрим вашу заявку в течение 24 часов и свяжемся с вами.\n\n"
                "Следите за уведомлениями! 🔔"
            )

            await message.reply_text(
                text,
                parse_mode='HTML'  # Используем HTML вместо Markdown
            )

            # Очищаем данные
            context.user_data.pop('application_user_id', None)
            context.user_data.pop('application_channel', None)
            context.user_data.pop('application_step', None)

        else:
            await message.reply_text(
                "❌ Произошла ошибка при сохранении заявки. Пожалуйста, попробуйте позже."
            )

    except Exception as e:
        logger.error(f"Error handling application text: {e}")
        # Fallback - отправляем без форматирования
        try:
            await message.reply_text(
                "✅ Заявка отправлена!\n\n"
                "Спасибо за вашу заявку на становление организатором! 🎉\n\n"
                "Мы рассмотрим вашу заявку в течение 24 часов и свяжемся с вами.\n\n"
                "Следите за уведомлениями! 🔔"
            )

            # Очищаем данные даже при ошибке
            context.user_data.pop('application_user_id', None)
            context.user_data.pop('application_channel', None)
            context.user_data.pop('application_step', None)
        except Exception as fallback_error:
            logger.error(f"Fallback also failed: {fallback_error}")

# Промо сообщения
async def send_promo_message(bot, chat_id, user=None):
    """Отправка приветственного сообщения с учетом статуса организатора"""
    try:
        # Проверяем статус организатора
        is_organizer = user.get('is_organizer', False) if user else False

        promo_path = 'static/promo.mp4'
        max_video_size = 50 * 1024 * 1024  # 50MB

        if os.path.exists(promo_path):
            file_size = os.path.getsize(promo_path)

            if file_size > max_video_size:
                logger.warning(f"Promo video too large: {file_size} bytes. Sending text version.")
                await send_text_promo_with_buttons(bot, chat_id, user.get('is_organizer', False) if user else False)
                return

            # Отправляем промо видео
            with open(promo_path, 'rb') as video_file:
                keyboard = [
                    [
                        InlineKeyboardButton("🎫 Участник", callback_data="role_user"),
                        InlineKeyboardButton("🏆 Организатор", callback_data="role_organizer")
                    ]
                ]

                # Если пользователь уже организатор, добавляем кнопку для быстрого доступа
                if is_organizer:
                    keyboard.append([
                        InlineKeyboardButton("🚀 Меню организатора", callback_data="role_organizer")
                    ])

                reply_markup = InlineKeyboardMarkup(keyboard)

                caption = (
                    "🎉 *Добро пожаловать в Winby!*\n\n"
                    "🚀 *Платформа для честных розыгрышей в Telegram*\n\n"
                )

                if is_organizer:
                    caption += "✅ *Вы являетесь организатором*\n\n"

                caption += (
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
                )

                if not is_organizer:
                    caption += "💡 *Хотите стать организатором?*\n"
                    caption += "Нажмите кнопку ниже чтобы подать заявку!\n\n"

                caption += "👇 *Выберите вашу роль чтобы начать:*"

                await bot.send_video(
                    chat_id,
                    video=InputFile(video_file),
                    caption=caption,
                    reply_markup=reply_markup,
                    parse_mode='Markdown',
                    read_timeout=60,
                    write_timeout=60,
                    connect_timeout=60,
                    supports_streaming=True
                )
                logger.info(f"Promo video with role selection sent to {chat_id}")
        else:
            await send_text_promo_with_buttons(bot, chat_id, user.get('is_organizer', False) if user else False)

    except Exception as e:
        logger.error(f"Error sending promo message: {e}")
        await send_text_promo_with_buttons(bot, chat_id, user.get('is_organizer', False) if user else False)

async def send_text_promo_with_buttons(bot, chat_id, is_organizer=False):
    """Отправка текстового промо сообщения с выбором роли"""
    try:
        keyboard = [
            [
                InlineKeyboardButton("🎫 Участник", callback_data="role_user"),
                InlineKeyboardButton("🏆 Организатор", callback_data="role_organizer")
            ]
        ]

        # Если пользователь уже организатор, добавляем кнопку для быстрого доступа
        if is_organizer:
            keyboard.append([
                InlineKeyboardButton("🚀 Меню организатора", callback_data="role_organizer")
            ])

        reply_markup = InlineKeyboardMarkup(keyboard)

        text = (
            "🎉 *Добро пожаловать в Winby!*\n\n"
            "🚀 *Платформа для честных розыгрышей в Telegram*\n\n"
        )

        if is_organizer:
            text += "✅ *Вы являетесь организатором*\n\n"

        text += (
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
        )

        if not is_organizer:
            text += "💡 *Хотите стать организатором?*\n"
            text += "Нажмите кнопку ниже чтобы подать заявку!\n\n"

        text += "👇 *Выберите вашу роль чтобы начать:*"

        await bot.send_message(
            chat_id,
            text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
        logger.info(f"Text promo with role selection sent to {chat_id}")

    except Exception as e:
        logger.error(f"Error sending text promo: {e}")
        # Минимальное fallback сообщение
        try:
            await bot.send_message(
                chat_id,
                "🎉 Добро пожаловать в Winby! Используйте /menu для начала работы."
            )
        except:
            pass

async def send_text_promo_message(bot, chat_id, is_organizer=False):
    """Отправка текстового промо сообщения"""
    try:
        keyboard = [[
            InlineKeyboardButton(
                text="🎫 Создать розыгрыш",
                web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp")
            )
        ]]
        reply_markup = InlineKeyboardMarkup(keyboard)

        text = (
            "🎉 Добро пожаловать в бота для создания розыгрышей!\n\n"
            "Создавайте увлекательные розыгрыши, настраивайте призы "
            "и привлекайте участников через Telegram каналы!\n\n"
        )

        if is_organizer:
            text += "✅ Вы являетесь организатором\n\n"

        text += "Нажмите кнопку ниже чтобы начать создание розыгрыша 🎁"

        await bot.send_message(
            chat_id,
            text,
            reply_markup=reply_markup
        )
        logger.info(f"Text promo message sent to {chat_id}")
    except Exception as e:
        logger.error(f"Error sending text promo message: {e}")
        # Минимальное fallback сообщение
        try:
            await bot.send_message(
                chat_id,
                "🎉 Добро пожаловать! Используйте /menu для начала работы."
            )
        except:
            pass  # Последняя попытка, если все остальное не сработало

# Информационные сообщения
async def send_channels_instruction(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отправляет инструкцию по добавлению каналов"""
    try:
        message = update.message
        bot_username = (await context.bot.get_me()).username

        instruction_text = (
            "📋 <b>Инструкция по добавлению каналов:</b>\n\n"
            "1. Добавьте бота @{} в ваш канал как администратора\n"
            "2. Убедитесь, что бот имеет права:\n"
            "   • Отправка сообщений\n"
            "   • Редактирование сообщений\n"
            "   • Добавление пользователей (опционально)\n"
            "3. Перешлите любое сообщение из канала боту\n"
            "4. Бот автоматически добавит канал в список\n\n"
            "<i>После этого вы сможете отправлять розыгрыши в этот канал!</i>\n\n"
            "🔄 <b>Уже добавили канал?</b>\n"
            "Используйте команду /channels для управления каналами"
        ).format(bot_username)

        keyboard = [
            [InlineKeyboardButton("📋 Управление каналами", callback_data="manage_channels")],
            [InlineKeyboardButton("🔙 Вернуться в приложение", web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp"))]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await message.reply_text(
            instruction_text,
            reply_markup=reply_markup,
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error in send_channels_instruction: {e}")
        await update.message.reply_text("❌ Произошла ошибка при отправке инструкции.")


async def send_profile_info(update: Update, context: ContextTypes.DEFAULT_TYPE, user):
    """Отправляет информацию о профиле пользователя"""
    try:
        message = update.message
        # Получаем статистику пользователя
        stats = UserStatsManager.get_user_stats(user['id'])

        profile_text = (
            "👤 <b>Ваш профиль</b>\n\n"
            f"<b>ID:</b> {user['telegram_id']}\n"
            f"<b>Имя:</b> {user.get('first_name', 'Не указано')}\n"
            f"<b>Username:</b> @{user.get('username', 'Не указан')}\n"
            f"<b>Зарегистрирован:</b> {user['created_at'].strftime('%d.%m.%Y')}\n\n"
        )

        if stats:
            profile_text += (
                "📊 <b>Статистика:</b>\n"
                f"• Создано розыгрышей: {stats.get('total_raffles', 0)}\n"
                f"• Активных розыгрышей: {stats.get('active_raffles', 0)}\n"
                f"• Продано билетов: {stats.get('total_tickets_sold', 0)}\n"
                f"• Общая выручка: {stats.get('total_revenue', 0):.2f} руб.\n"
                f"• Добавлено каналов: {stats.get('total_channels', 0)}\n"
            )

        keyboard = [
            [InlineKeyboardButton("📱 Открыть веб-приложение", web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp"))],
            [InlineKeyboardButton("📢 Управление каналами", callback_data="manage_channels")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await message.reply_text(
            profile_text,
            reply_markup=reply_markup,
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error in send_profile_info: {e}")
        await update.message.reply_text("❌ Произошла ошибка при загрузке профиля.")

async def show_active_raffles(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает активные розыгрыши для участия"""
    message = update.message
    conn = db.get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute('''
        SELECT 
            r.*, 
            u.username as organizer_username,
            t.total_tickets,
            t.sold_tickets,
            CASE 
                WHEN r.ticket_type = 'limited' THEN t.total_tickets - t.sold_tickets
                ELSE NULL 
            END as available_tickets
        FROM raffles r
        LEFT JOIN users u ON r.user_id = u.id
        LEFT JOIN tickets t ON r.id = t.raffle_id
        WHERE r.is_active = TRUE AND (r.end_date IS NULL OR r.end_date > NOW())
        ORDER BY r.created_at DESC
        LIMIT 10
    ''')

    raffles = cursor.fetchall()
    cursor.close()
    conn.close()

    if not raffles:
        await message.reply_text(
            "🎰 *Сейчас нет активных розыгрышей*\n\n"
            "Следите за каналами или создайте свой розыгрыш!",
            parse_mode='Markdown'
        )
        return

    bot_username = (await context.bot.get_me()).username

    for raffle in raffles:
        # Форматируем информацию о билетах
        if raffle['ticket_type'] == 'limited':
            sold = raffle['sold_tickets'] or 0
            total = raffle['total_tickets'] or 0
            available = total - sold
            tickets_info = f"🎫 Билетов: {sold}/{total} (доступно: {available})"
        else:
            sold = raffle['sold_tickets'] or 0
            tickets_info = f"🎫 Продано билетов: {sold} (неограниченно)"

        text = f"🏆 *{raffle['title']}*\n"
        if raffle['description']:
            # Обрезаем длинное описание
            desc = raffle['description'][:100] + "..." if len(raffle['description']) > 100 else raffle['description']
            text += f"📝 {desc}\n\n"
        else:
            text += "\n"

        text += f"{tickets_info}\n"

        # Форматируем цену
        price = 'Бесплатно' if raffle['ticket_price'] == 0 else f"{raffle['ticket_price']} руб."
        text += f"💰 Цена: {price}\n"

        if raffle['end_date']:
            end_date = raffle['end_date'].strftime('%d.%m.%Y %H:%M')
            text += f"⏰ До: {end_date}\n"

        # Кнопка для участия
        keyboard = [
            [
                InlineKeyboardButton(
                    text="🎫 Участвовать",
                    url=f"https://t.me/{bot_username}?start=raffle_{raffle['id']}"
                ),
                InlineKeyboardButton(
                    text="ℹ️ Подробнее",
                    url=f"https://t.me/{bot_username}?start=details_{raffle['id']}"
                )
            ]
        ]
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
                        parse_mode='Markdown'
                    )
                else:
                    await context.bot.send_video(
                        message.chat.id,
                        video=media_file_id,
                        caption=text,
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
            except Exception as e:
                logger.error(f"Error sending media: {e}")
                await message.reply_text(
                    text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
        else:
            await message.reply_text(
                text,
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )

async def show_raffle_management(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Меню управления розыгрышами для администраторов"""
    message = update.message
    user = UserManager.get_or_create_user(telegram_id=message.from_user.id)

    conn = db.get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute('''
        SELECT r.*, t.sold_tickets, t.total_tickets
        FROM raffles r
        LEFT JOIN tickets t ON r.id = t.raffle_id
        WHERE r.user_id = %s
        ORDER BY r.created_at DESC
        LIMIT 5
    ''', (user['id'],))

    raffles = cursor.fetchall()
    cursor.close()
    conn.close()

    if not raffles:
        keyboard = [[
            InlineKeyboardButton(
                text="🎫 Создать розыгрыш",
                web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp")
            )
        ]]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await message.reply_text(
            "⚙️ *Управление розыгрышами*\n\n"
            "У вас пока нет созданных розыгрышей.\n\n"
            "Создайте первый розыгрыш через веб-приложение:",
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
        return

    text = "⚙️ *ВАШИ РОЗЫГРЫШИ*\n\n"

    for raffle in raffles:
        status = "🟢 Активен" if raffle['is_active'] else "⚪ Завершен"
        text += f"🏆 *{raffle['title']}*\n"
        text += f"🆔 ID: #{raffle['id']}\n"
        text += f"📊 Статус: {status}\n"
        text += f"🎫 Билетов: {raffle['sold_tickets']}/{raffle['total_tickets'] or '∞'}\n\n"

    from telegram import ReplyKeyboardMarkup, KeyboardButton

    # Клавиатура действий
    keyboard = [
        [
            KeyboardButton('📥 Выгрузить билеты'),
            KeyboardButton('🏁 Завершить розыгрыш')
        ],
        [
            KeyboardButton('➕ Добавить билеты'),
            KeyboardButton('📋 Список розыгрышей')
        ],
        [
            KeyboardButton('🔙 Главное меню')
        ]
    ]

    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)

    await message.reply_text(
        text + "Выберите действие:",
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def show_stats_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает статистику через reply-меню"""
    message = update.message
    user = UserManager.get_or_create_user(telegram_id=message.from_user.id)
    stats = UserStatsManager.get_user_stats(user['id'])

    if not stats:
        await message.reply_text("❌ Не удалось загрузить статистику", parse_mode='Markdown')
        return

    text = "📊 *ВАША СТАТИСТИКА*\n\n"
    text += f"🎯 Создано розыгрышей: *{stats.get('total_raffles', 0)}*\n"
    text += f"🟢 Активных: *{stats.get('active_raffles', 0)}*\n"
    text += f"🎫 Продано билетов: *{stats.get('total_tickets_sold', 0)}*\n"
    text += f"💰 Общая выручка: *{stats.get('total_revenue', 0):.2f} руб.*\n"
    text += f"📢 Каналов: *{stats.get('total_channels', 0)}*\n\n"
    text += "Продолжайте в том же духе! 💪"

    await message.reply_text(text, parse_mode='Markdown')


async def show_webapp_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает кнопку для открытия веб-приложения"""
    message = update.message
    keyboard = [[
        InlineKeyboardButton(
            text="🌐 Открыть веб-приложение",
            web_app=WebAppInfo(url=f"{Config.WEBHOOK_URL}/webapp")
        )
    ]]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await message.reply_text(
        "🎫 *Веб-приложение*\n\n"
        "Откройте веб-приложение для создания и управления розыгрышами:",
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )


async def show_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает справку"""
    message = update.message
    help_text = """
ℹ️ *ПОМОЩЬ*

*Для участия в розыгрышах:*
🎫 Нажмите «Участвовать в розыгрышах»
🎰 Выберите розыгрыш из списка
💳 Оплатите билет (если требуется)

*Для организаторов:*
🌐 Используйте веб-приложение для создания розыгрышей
📢 Добавляйте бота в каналы как администратора
⚙️ Управляйте розыгрышами через меню

*Команды:*
/menu - Главное меню
/hide - Скрыть клавиатуру

Нужна помощь? Обращайтесь в поддержку!
    """

    await message.reply_text(help_text, parse_mode='Markdown')

# Какие-то обработчики сообщений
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