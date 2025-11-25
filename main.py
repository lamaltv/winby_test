import threading

from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters

from flask import Flask, jsonify

from handlers.commands import *
from handlers.callbacks import *
from handlers.messages import *
from utils.helpers import *

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Инициализация Flask приложения
app = Flask(__name__)
app.config.from_object(Config)


# 📍 ПОДКЛЮЧАЕМ API ROUTES С FALLBACK
def register_fallback_routes(app):
    """Fallback роуты если api/routes.py недоступен"""

    @app.route('/')
    def index():
        return "🎉 Winby Bot is Running! 🚀"

    @app.route('/health')
    def health():
        return jsonify({"status": "ok", "message": "Bot is healthy"})

    @app.route('/webapp')
    def webapp_fallback():
        return """
        <html>
        <head>
            <title>Winby Web App</title>
            <script src="https://telegram.org/js/telegram-web-app.js"></script>
        </head>
        <body>
            <h1>🚧 Веб-приложение в разработке</h1>
            <p>Функциональность будет доступна в ближайшее время!</p>
            <button onclick="Telegram.WebApp.close()">Закрыть</button>
        </body>
        </html>
        """

    logger.info("✅ Fallback routes registered")


try:
    from api.routes import register_routes

    register_routes(app)
    logger.info("✅ API routes loaded successfully")
except ImportError as e:
    logger.warning(f"⚠️ Could not import API routes: {e}")
    register_fallback_routes(app)
except Exception as e:
    logger.error(f"❌ Error loading API routes: {e}")
    register_fallback_routes(app)

# Инициализация бота
def main():
    """Запуск приложения"""
    # Создаем Application
    application = Application.builder().token(Config.BOT_TOKEN).build()

    # Добавляем обработчики
    application.add_handler(CommandHandler("start", handle_start))
    application.add_handler(CommandHandler("menu", handle_menu))
    application.add_handler(CommandHandler("hide", handle_hide))
    application.add_handler(CommandHandler("tickets", handle_tickets))
    application.add_handler(CommandHandler("mytickets", handle_my_tickets))
    application.add_handler(CommandHandler("finish_raffle", handle_finish_raffle))
    application.add_handler(CommandHandler("add_tickets", handle_add_tickets))
    application.add_handler(CommandHandler("channels", handle_channels))

    # НОВЫЕ обработчики для меню ролей
    application.add_handler(CallbackQueryHandler(handle_role_selection, pattern="^role_"))
    application.add_handler(CallbackQueryHandler(handle_user_menu_actions, pattern="^user_"))
    application.add_handler(CallbackQueryHandler(handle_organizer_menu_actions, pattern="^organizer_"))
    application.add_handler(CallbackQueryHandler(handle_admin_actions, pattern="^(approve_|reject_|show_applications|cancel_application)"))
    application.add_handler(CallbackQueryHandler(back_to_role_selection, pattern="^back_to_role_selection$"))

    # Обработчик пересланных сообщений
    application.add_handler(MessageHandler(filters.FORWARDED, handle_forwarded_message))

    # Обработчик текстовых сообщений (для reply-кнопок и заявок)
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_messages))

    # Обработчик callback запросов
    application.add_handler(CallbackQueryHandler(handle_callback))

    # Инициализируем базу данных
    logger.info("Initializing database...")
    if db.init_db():
        logger.info("Database initialized successfully")
    else:
        logger.error("Failed to initialize database")

    # Проверяем таблицы
    if db.check_tables_exist():
        logger.info("All tables are present")
    else:
        logger.error("Some tables are missing!")

    # Запускаем планировщик отложенных публикаций
    try:
        from managers.schedule_manager import ScheduleManager
        ScheduleManager.start_scheduler()
        logger.info("✅ Post scheduler started")

        # Проверим что есть отложенные посты
        pending_posts = ScheduleManager.get_pending_posts()
        logger.info(f"📋 Initially found {len(pending_posts)} pending posts")

    except Exception as e:
        logger.error(f"❌ Failed to start scheduler: {e}")

    # Запускаем Flask в отдельном потоке
    flask_thread = threading.Thread(target=lambda: app.run(
        host='0.0.0.0',
        port=80,
        debug=True,
        use_reloader=False
    ))
    flask_thread.daemon = True
    flask_thread.start()

    # Запускаем бота
    logger.info("Starting bot...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()