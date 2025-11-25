import mysql.connector
import logging
from config import Config

logger = logging.getLogger(__name__)


class Database:
    def __init__(self):
        self.config = {
            'host': Config.MYSQL_HOST,
            'user': Config.MYSQL_USER,
            'password': Config.MYSQL_PASSWORD,
            'database': Config.MYSQL_DATABASE
        }

    def get_connection(self):
        try:
            conn = mysql.connector.connect(
                host=self.config['host'],
                user=self.config['user'],
                password=self.config['password'],
                database=self.config['database'],
                charset='utf8mb4',  # Добавляем поддержку UTF-8
                collation='utf8mb4_unicode_ci',
                use_unicode=True
            )
            return conn
        except Exception as e:
            logger.error(f"Database connection error: {e}")
            return None

    def init_db(self):
        """Инициализация базы данных и создание таблиц"""
        conn = self.get_connection()
        if not conn:
            return False

        cursor = conn.cursor()

        try:
            # Таблица пользователей
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    telegram_id BIGINT UNIQUE NOT NULL,
                    username VARCHAR(255),
                    first_name VARCHAR(255),
                    last_name VARCHAR(255),
                    email VARCHAR(255),
                    phone VARCHAR(20),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Таблица каналов
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS channels (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    channel_id BIGINT NOT NULL,
                    channel_name VARCHAR(255) NOT NULL,
                    channel_username VARCHAR(255),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    UNIQUE KEY unique_user_channel (user_id, channel_id)
                )
            ''')

            # Таблица розыгрышей
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS raffles (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    title VARCHAR(255) NOT NULL,
                    description TEXT,
                    media_type ENUM('photo', 'video') DEFAULT 'photo',
                    media_file_id VARCHAR(255),
                    media_message_id INT,
                    start_date TIMESTAMP NULL,
                    end_date TIMESTAMP NULL,
                    max_tickets INT,
                    predicted_tickets INT,
                    ticket_price DECIMAL(10,2) DEFAULT 0,
                    ticket_type ENUM('limited', 'unlimited') DEFAULT 'limited',
                    is_active BOOLEAN DEFAULT TRUE,
                    is_finished BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    finished_at TIMESTAMP NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
            ''')

            # Таблица призов
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS prizes (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    raffle_id INT NOT NULL,
                    place INT NOT NULL,
                    prize_name VARCHAR(255) NOT NULL,
                    prize_description TEXT,
                    FOREIGN KEY (raffle_id) REFERENCES raffles(id) ON DELETE CASCADE,
                    UNIQUE KEY unique_raffle_place (raffle_id, place)
                )
            ''')

            # Таблица билетов (новая структура с JSON)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS tickets (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    raffle_id INT NOT NULL,
                    tickets_data JSON NOT NULL,
                    total_tickets INT NOT NULL,
                    sold_tickets INT DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (raffle_id) REFERENCES raffles(id) ON DELETE CASCADE,
                    UNIQUE KEY unique_raffle (raffle_id)
                )
            ''')

            # Таблица победных билетов
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS winner_tickets (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    raffle_id INT NOT NULL,
                    place INT NOT NULL,
                    ticket_number INT NOT NULL,
                    encrypted_number TEXT NOT NULL,
                    winner_telegram_id BIGINT NULL,
                    winner_username VARCHAR(255),
                    winner_first_name VARCHAR(255),
                    drawn_at TIMESTAMP NULL,
                    FOREIGN KEY (raffle_id) REFERENCES raffles(id) ON DELETE CASCADE,
                    UNIQUE KEY unique_raffle_place (raffle_id, place)
                )
            ''')

            # Таблица реквизитов для выплат
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS payment_details (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    bank_name VARCHAR(255),
                    card_number VARCHAR(255),
                    phone_number VARCHAR(20),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
            ''')

            # Таблица отложенных публикаций
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS scheduled_posts (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    raffle_id INT NOT NULL,
                    channel_id BIGINT NOT NULL,
                    post_text TEXT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
                    scheduled_time DATETIME NOT NULL,
                    is_sent BOOLEAN DEFAULT FALSE,
                    sent_at DATETIME NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (raffle_id) REFERENCES raffles(id) ON DELETE CASCADE
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            ''')

            conn.commit()
            logger.info("Database tables created successfully")
            return True

        except Exception as e:
            logger.error(f"Error creating database tables: {e}")
            conn.rollback()
            return False
        finally:
            cursor.close()
            conn.close()

    def check_tables_exist(self):
        """Проверяет существование всех таблиц"""
        conn = self.get_connection()
        if not conn:
            return False

        cursor = conn.cursor()

        try:
            tables = [
                'users', 'channels', 'raffles', 'prizes',
                'tickets', 'winner_tickets', 'payment_details'
            ]

            existing_tables = []
            for table in tables:
                cursor.execute("SHOW TABLES LIKE %s", (table,))
                if cursor.fetchone():
                    existing_tables.append(table)

            return len(existing_tables) == len(tables)

        except Exception as e:
            logger.error(f"Error checking tables: {e}")
            return False
        finally:
            cursor.close()
            conn.close()

    def get_table_info(self):
        """Получает информацию о таблицах"""
        conn = self.get_connection()
        if not conn:
            return None

        cursor = conn.cursor(dictionary=True)

        try:
            cursor.execute("""
                SELECT 
                    TABLE_NAME,
                    TABLE_ROWS,
                    CREATE_TIME,
                    UPDATE_TIME
                FROM information_schema.TABLES 
                WHERE TABLE_SCHEMA = %s
            """, (self.config['database'],))

            return cursor.fetchall()

        except Exception as e:
            logger.error(f"Error getting table info: {e}")
            return None
        finally:
            cursor.close()
            conn.close()


# Глобальный экземпляр базы данных
db = Database()