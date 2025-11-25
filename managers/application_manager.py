import html
import logging
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from database import db
from config import Config

# Импорты менеджеров
from .user_manager import UserManager

# Логгер
logger = logging.getLogger(__name__)

class OrganizerApplicationManager:
    @staticmethod
    def create_application(user_id, channel_link, application_text):
        """Создает заявку на организатора"""
        conn = db.get_connection()
        if not conn:
            return None

        cursor = conn.cursor()
        try:
            cursor.execute('''
                INSERT INTO organizer_applications (user_id, channel_link, application_text)
                VALUES (%s, %s, %s)
            ''', (user_id, channel_link, application_text))
            conn.commit()
            return cursor.lastrowid
        except Exception as e:
            logger.error(f"Error creating organizer application: {e}")
            conn.rollback()
            return None
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def get_pending_applications():
        """Получает все ожидающие заявки"""
        conn = db.get_connection()
        if not conn:
            return []

        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute('''
                SELECT oa.*, u.telegram_id, u.username, u.first_name
                FROM organizer_applications oa
                JOIN users u ON oa.user_id = u.id
                WHERE oa.status = 'pending'
                ORDER BY oa.created_at DESC
            ''')
            return cursor.fetchall()
        except Exception as e:
            logger.error(f"Error getting pending applications: {e}")
            return []
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def update_application_status(application_id, status, admin_notes=None):
        """Обновляет статус заявки"""
        conn = db.get_connection()
        if not conn:
            return False

        cursor = conn.cursor()
        try:
            cursor.execute('''
                UPDATE organizer_applications 
                SET status = %s, admin_notes = %s, reviewed_at = CURRENT_TIMESTAMP
                WHERE id = %s
            ''', (status, admin_notes, application_id))
            conn.commit()
            return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"Error updating application status: {e}")
            conn.rollback()
            return False
        finally:
            cursor.close()
            conn.close()

# Функции для админа
async def notify_admin_about_application(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id, channel_link,
                                         application_text):
    """Отправляет уведомление администратору о новой заявке"""
    try:
        # Получаем информацию о пользователе
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('SELECT * FROM users WHERE id = %s', (user_id,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if not user:
            return

        admin_chat_id = Config.ADMIN_CHAT_ID

        if not admin_chat_id:
            logger.warning("ADMIN_CHAT_ID not configured")
            return

        # Экранируем все пользовательские данные
        safe_first_name = html.escape(user['first_name'])
        safe_username = html.escape(user['username']) if user['username'] else 'не указан'
        safe_channel_link = html.escape(channel_link)
        safe_application_text = html.escape(application_text)

        # Обрезаем текст если он слишком длинный
        if len(safe_application_text) > 1000:
            safe_application_text = safe_application_text[:1000] + "...\n\n[Текст обрезан, полный текст в базе данных]"

        text = (
            "🚀 <b>НОВАЯ ЗАЯВКА НА ОРГАНИЗАТОРА</b>\n\n"
            f"👤 <b>Пользователь:</b> {safe_first_name}\n"
            f"📱 <b>Username:</b> @{safe_username}\n"
            f"🆔 <b>ID:</b> {user['telegram_id']}\n"
            f"🆔 <b>User ID:</b> {user_id}\n\n"
            f"📺 <b>Канал:</b> {safe_channel_link}\n\n"
            f"📝 <b>Текст заявки:</b>\n{safe_application_text}\n\n"
            f"⏰ <b>Время подачи:</b> {datetime.now().strftime('%d.%m.%Y %H:%M')}"
        )

        keyboard = [
            [
                InlineKeyboardButton("✅ Одобрить", callback_data=f"approve_application_{user_id}"),
                InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_application_{user_id}")
            ],
            [
                InlineKeyboardButton("📋 Все заявки", callback_data="show_applications")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await context.bot.send_message(
            chat_id=admin_chat_id,
            text=text,
            reply_markup=reply_markup,
            parse_mode='HTML'
        )

        logger.info(f"Application notification sent to admin for user {user_id}")

    except Exception as e:
        logger.error(f"Error notifying admin about application: {e}")

async def show_pending_applications(query, context):
    """Показывает список ожидающих заявок администратору"""
    try:
        applications = OrganizerApplicationManager.get_pending_applications()

        if not applications:
            text = "📋 <b>Список заявок на организатора</b>\n\n" \
                   "⭕ Ожидающих заявок нет."

            keyboard = [
                [InlineKeyboardButton("🔄 Обновить", callback_data="show_applications")],
                [InlineKeyboardButton("❌ Закрыть", callback_data="close_applications")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)

            await query.edit_message_text(
                text,
                reply_markup=reply_markup,
                parse_mode='HTML'
            )
            return

        text = "📋 <b>Список заявок на организатора</b>\n\n"

        for i, app in enumerate(applications, 1):
            created_date = app['created_at'].strftime('%d.%m.%Y %H:%M')

            # Экранируем пользовательский ввод
            safe_first_name = html.escape(app['first_name'])
            safe_username = html.escape(app['username']) if app['username'] else 'не указан'
            safe_channel_link = html.escape(app['channel_link'])
            safe_application_text = html.escape(app['application_text'][:100])

            text += f"<b>{i}. Заявка #{app['id']}</b>\n"
            text += f"👤 <b>Пользователь:</b> {safe_first_name}\n"
            text += f"📱 <b>Username:</b> @{safe_username}\n"
            text += f"📺 <b>Канал:</b> {safe_channel_link}\n"
            text += f"⏰ <b>Подана:</b> {created_date}\n"
            text += f"📝 <b>Текст:</b> {safe_application_text}...\n\n"

        keyboard = []

        # Добавляем кнопки для каждой заявки
        for app in applications:
            keyboard.append([
                InlineKeyboardButton(
                    f"✅ Одобрить #{app['id']}",
                    callback_data=f"approve_application_{app['user_id']}"
                ),
                InlineKeyboardButton(
                    f"❌ Отклонить #{app['id']}",
                    callback_data=f"reject_application_{app['user_id']}"
                )
            ])

        # Добавляем служебные кнопки
        keyboard.append([
            InlineKeyboardButton("🔄 Обновить", callback_data="show_applications"),
            InlineKeyboardButton("❌ Закрыть", callback_data="close_applications")
        ])

        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error showing pending applications: {e}")

        # Fallback - отправляем простой текст без форматирования
        try:
            fallback_text = "📋 Список заявок на организатора\n\n"

            for i, app in enumerate(applications, 1):
                created_date = app['created_at'].strftime('%d.%m.%Y %H:%M')
                fallback_text += f"{i}. Заявка #{app['id']}\n"
                fallback_text += f"Пользователь: {app['first_name']}\n"
                fallback_text += f"Канал: {app['channel_link']}\n"
                fallback_text += f"Подана: {created_date}\n\n"

            await query.edit_message_text(
                fallback_text,
                reply_markup=reply_markup
            )
        except Exception as fallback_error:
            logger.error(f"Fallback also failed: {fallback_error}")
            await query.answer("❌ Ошибка при загрузке заявок", show_alert=True)

async def approve_organizer_application(query, context, user_id):
    """Одобряет заявку на организатора"""
    try:
        # Получаем telegram_id пользователя из базы
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('SELECT telegram_id FROM users WHERE id = %s', (user_id,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if not user:
            await query.answer("❌ Пользователь не найден", show_alert=True)
            return

        telegram_id = user['telegram_id']

        # Устанавливаем статус организатора
        success = UserManager.set_organizer_status(telegram_id, True)

        if success:
            # Обновляем статус заявки
            OrganizerApplicationManager.update_application_status(
                user_id, 'approved', 'Заявка одобрена администратором'
            )

            # Уведомляем пользователя
            try:
                await context.bot.send_message(
                    chat_id=telegram_id,
                    text=(
                        "🎉 *Поздравляем! Ваша заявка одобрена!*\n\n"
                        "Теперь вы являетесь организатором Winby! 🏆\n\n"
                        "Что теперь доступно:\n"
                        "• Создание розыгрышей через веб-приложение\n"
                        "• Публикация в ваших каналах\n"
                        "• Настройка призов и билетов\n"
                        "• Детальная статистика\n\n"
                        "Начните создавать свой первый розыгрыш! 🚀"
                    ),
                    parse_mode='Markdown'
                )
            except Exception as e:
                logger.error(f"Could not notify user about approval: {e}")

            # Обновляем сообщение с заявкой
            try:
                await query.edit_message_text(
                    f"✅ Заявка пользователя одобрена! Пользователь уведомлен.\n\n"
                    f"👤 Пользователь: {telegram_id}\n"
                    f"🆔 User ID: {user_id}",
                    parse_mode='HTML'
                )
            except Exception as e:
                logger.error(f"Could not edit message: {e}")
                await query.answer("✅ Заявка одобрена!", show_alert=True)
        else:
            await query.answer("❌ Ошибка при одобрении заявки", show_alert=True)

    except Exception as e:
        logger.error(f"Error approving organizer application: {e}")
        await query.answer("❌ Произошла ошибка", show_alert=True)


async def reject_organizer_application(query, context, user_id):
    """Отклоняет заявку на организатора"""
    try:
        # Получаем telegram_id пользователя из базы
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('SELECT telegram_id FROM users WHERE id = %s', (user_id,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if not user:
            await query.answer("❌ Пользователь не найден", show_alert=True)
            return

        telegram_id = user['telegram_id']

        # Обновляем статус заявки
        OrganizerApplicationManager.update_application_status(
            user_id, 'rejected', 'Заявка отклонена администратором'
        )

        # Уведомляем пользователя
        try:
            await context.bot.send_message(
                chat_id=telegram_id,
                text=(
                    "❌ *Ваша заявка на организатора отклонена*\n\n"
                    "К сожалению, мы не можем одобрить вашу заявку в данный момент.\n\n"
                    "Возможные причины:\n"
                    "• Недостаточно информации о канале\n"
                    "• Канал не соответствует требованиям\n"
                    "• Технические ограничения\n\n"
                    "Вы можете подать заявку повторно, исправив указанные недочеты."
                ),
                parse_mode='Markdown'
            )
        except Exception as e:
            logger.error(f"Could not notify user about rejection: {e}")

        # Обновляем сообщение с заявкой
        try:
            await query.edit_message_text(
                f"❌ Заявка пользователя отклонена! Пользователь уведомлен.\n\n"
                f"👤 Пользователь: {telegram_id}\n"
                f"🆔 User ID: {user_id}",
                parse_mode='HTML'
            )
        except Exception as e:
            logger.error(f"Could not edit message: {e}")
            await query.answer("❌ Заявка отклонена!", show_alert=True)

    except Exception as e:
        logger.error(f"Error rejecting organizer application: {e}")
        await query.answer("❌ Произошла ошибка", show_alert=True)