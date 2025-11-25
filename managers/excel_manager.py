import io
import json
import logging
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from database import db

logger = logging.getLogger(__name__)

# Класс ExcelManager (остается без изменений)
class ExcelManager:
    @staticmethod
    def create_tickets_excel(raffle_id):
        """Создает Excel файл с таблицей билетов"""
        try:
            # Получаем информацию о розыгрыше
            conn = db.get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute('''
                    SELECT r.title, r.description, t.total_tickets, t.sold_tickets 
                    FROM tickets t 
                    JOIN raffles r ON t.raffle_id = r.id 
                    WHERE t.raffle_id = %s
                ''', (raffle_id,))
            raffle_info = cursor.fetchone()

            if not raffle_info:
                return None

            # Получаем все билеты
            cursor.execute('SELECT tickets_data FROM tickets WHERE raffle_id = %s', (raffle_id,))
            result = cursor.fetchone()
            cursor.close()
            conn.close()

            if not result:
                return None

            tickets_data = json.loads(result['tickets_data'])

            # Создаем Excel файл в памяти
            output = io.BytesIO()
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.title = "Билеты"

            # Заголовок
            worksheet.merge_cells('A1:E1')
            title_cell = worksheet['A1']
            title_cell.value = f"РОЗЫГРЫШ: {raffle_info['title']}"
            title_cell.font = Font(bold=True, size=16)
            title_cell.alignment = Alignment(horizontal='center')

            # Информация о розыгрыше
            worksheet['A3'] = "Описание:"
            worksheet['B3'] = raffle_info['description']
            worksheet['A4'] = "Всего билетов:"
            worksheet['B4'] = raffle_info['total_tickets']
            worksheet['A5'] = "Продано:"
            worksheet['B5'] = raffle_info['sold_tickets']
            worksheet['A6'] = "Свободно:"
            worksheet['B6'] = raffle_info['total_tickets'] - raffle_info['sold_tickets']

            # Заголовки таблицы
            headers = ['Номер билета', 'Статус', 'ID пользователя', 'Username', 'Имя', 'Дата покупки', 'Цена']
            for col, header in enumerate(headers, 1):
                cell = worksheet.cell(row=8, column=col)
                cell.value = header
                cell.font = Font(bold=True)
                cell.fill = PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")

            # Данные билетов
            row = 9
            for ticket_number, user_data in sorted(tickets_data.items(), key=lambda x: int(x[0])):
                worksheet.cell(row=row, column=1).value = int(ticket_number)

                if user_data:
                    worksheet.cell(row=row, column=2).value = "✅ Продан"
                    worksheet.cell(row=row, column=3).value = user_data.get('user_id', '')
                    worksheet.cell(row=row, column=4).value = user_data.get('username', '')
                    worksheet.cell(row=row, column=5).value = user_data.get('first_name', '')
                    worksheet.cell(row=row, column=6).value = user_data.get('purchased_at', '')
                    worksheet.cell(row=row, column=7).value = user_data.get('price', 0)
                else:
                    worksheet.cell(row=row, column=2).value = "⭕ Свободен"
                    for col in range(3, 8):
                        worksheet.cell(row=row, column=col).value = ""

                row += 1

            # Авто-ширина колонок
            for column in worksheet.columns:
                max_length = 0
                column_letter = column[0].column_letter
                for cell in column:
                    if cell.value:
                        max_length = max(max_length, len(str(cell.value)))
                worksheet.column_dimensions[column_letter].width = max_length + 2

            workbook.save(output)
            output.seek(0)

            return output

        except Exception as e:
            logger.error(f"Error creating Excel file: {e}")
            return None

    @staticmethod
    def create_beautiful_tickets_excel(raffle_id):
        """Создает красивый Excel файл с оформлением"""
        try:
            # Получаем информацию о розыгрыше
            conn = db.get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute('''
                    SELECT r.title, r.description, t.total_tickets, t.sold_tickets 
                    FROM tickets t 
                    JOIN raffles r ON t.raffle_id = r.id 
                    WHERE t.raffle_id = %s
                ''', (raffle_id,))
            raffle_info = cursor.fetchone()

            if not raffle_info:
                return None

            # Получаем все билеты
            cursor.execute('SELECT tickets_data FROM tickets WHERE raffle_id = %s', (raffle_id,))
            result = cursor.fetchone()
            cursor.close()
            conn.close()

            if not result:
                return None

            tickets_data = json.loads(result['tickets_data'])

            # Создаем Excel файл в памяти
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.title = "Билеты розыгрыша"

            # Стили
            header_font = Font(bold=True, color="FFFFFF", size=12)
            header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
            sold_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
            free_fill = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
            center_align = Alignment(horizontal='center', vertical='center')

            # Шапка
            worksheet.merge_cells('A1:G1')
            title_cell = worksheet['A1']
            title_cell.value = f"ТАБЛИЦА БИЛЕТОВ - {raffle_info['title']}"
            title_cell.font = Font(bold=True, size=16, color="366092")
            title_cell.alignment = center_align

            # Статистика
            stats_rows = [
                ["Описание розыгрыша:", raffle_info['description']],
                ["Всего билетов:", raffle_info['total_tickets']],
                ["Продано билетов:", raffle_info['sold_tickets']],
                ["Свободно билетов:", raffle_info['total_tickets'] - raffle_info['sold_tickets']],
                ["Дата формирования:", datetime.now().strftime('%d.%m.%Y %H:%M')]
            ]

            for i, (label, value) in enumerate(stats_rows, 3):
                worksheet[f'A{i}'] = label
                worksheet[f'B{i}'] = value
                worksheet[f'A{i}'].font = Font(bold=True)

            # Заголовки таблицы
            headers = ['№ Билета', 'Статус', 'ID Пользователя', 'Username', 'Имя', 'Дата покупки', 'Стоимость']
            for col, header in enumerate(headers, 1):
                cell = worksheet.cell(row=9, column=col)
                cell.value = header
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = center_align

            # Данные
            row = 10
            for ticket_number, user_data in sorted(tickets_data.items(), key=lambda x: int(x[0])):
                ticket_cell = worksheet.cell(row=row, column=1)
                ticket_cell.value = int(ticket_number)
                ticket_cell.alignment = center_align

                status_cell = worksheet.cell(row=row, column=2)

                if user_data:
                    status_cell.value = "ПРОДАН"
                    status_cell.fill = sold_fill
                    worksheet.cell(row=row, column=3).value = user_data.get('user_id', '')
                    worksheet.cell(row=row, column=4).value = user_data.get('username', '')
                    worksheet.cell(row=row, column=5).value = user_data.get('first_name', '')
                    purchase_date = user_data.get('purchased_at', '')
                    if purchase_date:
                        try:
                            # Пытаемся преобразовать дату в читаемый формат
                            dt = datetime.fromisoformat(purchase_date.replace('Z', '+00:00'))
                            worksheet.cell(row=row, column=6).value = dt.strftime('%d.%m.%Y %H:%M')
                        except:
                            worksheet.cell(row=row, column=6).value = purchase_date[:16]
                    else:
                        worksheet.cell(row=row, column=6).value = ""
                    worksheet.cell(row=row, column=7).value = user_data.get('price', 0)
                else:
                    status_cell.value = "СВОБОДЕН"
                    status_cell.fill = free_fill
                    for col in range(3, 8):
                        worksheet.cell(row=row, column=col).value = "-"

                status_cell.alignment = center_align
                row += 1

            # ИСПРАВЛЕННАЯ ФУНКЦИЯ АВТО-ШИРИНЫ
            for col_idx, column in enumerate(worksheet.columns, 1):
                max_length = 0
                column_letter = chr(64 + col_idx)  # A, B, C, ...

                for cell in column:
                    try:
                        # Пропускаем объединенные ячейки
                        if cell.coordinate in worksheet.merged_cells:
                            continue

                        if cell.value:
                            max_length = max(max_length, len(str(cell.value)))
                    except AttributeError:
                        # Пропускаем ячейки которые могут вызвать ошибки
                        continue

                if max_length > 0:
                    adjusted_width = min(max_length + 2, 50)
                    worksheet.column_dimensions[column_letter].width = adjusted_width

            output = io.BytesIO()
            workbook.save(output)
            output.seek(0)
            return output

        except Exception as e:
            logger.error(f"Error creating beautiful Excel: {e}")
            return None