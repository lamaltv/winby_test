import urllib.parse
import logging
from config import Config

logger = logging.getLogger(__name__)

# Класс для тестовых платежей (остается без изменений)
class TestPaymentManager:
    @staticmethod
    def generate_test_payment_link(raffle_id, ticket_price, user_telegram_id, ticket_number):
        """Генерирует тестовую ссылку для оплаты"""
        if float(ticket_price) <= 0:
            return None

        # Тестовая ссылка с параметрами для отладки
        params = {
            'raffle_id': raffle_id,
            'user_id': user_telegram_id,
            'ticket_number': ticket_number,
            'amount': ticket_price,
            'test_mode': 'true'
        }

        query_string = urllib.parse.urlencode(params)
        return f"{Config.WEBHOOK_URL}/test-payment?{query_string}"

    @staticmethod
    def process_test_payment(params):
        """Обрабатывает тестовый платеж"""
        try:
            raffle_id = params.get('raffle_id')
            user_id = params.get('user_id')
            ticket_number = params.get('ticket_number')
            amount = params.get('amount')

            logger.info(
                f"🔧 Тестовый платеж: raffle={raffle_id}, user={user_id}, ticket={ticket_number}, amount={amount}")

            return {
                'success': True,
                'message': '✅ Тестовый платеж успешно обработан',
                'raffle_id': raffle_id,
                'ticket_number': ticket_number
            }

        except Exception as e:
            logger.error(f"Test payment error: {e}")
            return {'success': False, 'error': str(e)}