# telegram_bot.py - Telegram бот (исправленная версия)
import os
import logging
import asyncio
from datetime import datetime
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# Импортируем ядро
from bot_core import DataManager

# Загрузка настроек
load_dotenv()
TOKEN = os.getenv('TELEGRAM_TOKEN')
WEB_HOST = os.getenv('WEB_HOST', '127.0.0.1')
WEB_PORT = os.getenv('WEB_PORT', '5000')

if not TOKEN:
    print("❌ ОШИБКА: Укажите TELEGRAM_TOKEN в файле .env")
    exit()

# Создаем директорию для логов
os.makedirs('logs', exist_ok=True)

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    handlers=[
        logging.FileHandler('logs/telegram_bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

print("✨" * 40)
print("🤖 Telegram Bot: Modlin Airport Schedule")
print("💫 Сделано для группы Небесная Канцелярия")
print("❤️ С любовью КЕША")
print(f"🔑 Token: {TOKEN[:10]}...")
print(f"🌍 Веб-панель: http://{WEB_HOST}:{WEB_PORT}")
print("✨" * 40)

# ========== ТЕЛЕГРАМ БОТ ==========
class TelegramBot:
    def __init__(self, token: str):
        self.token = token
        self.manager = DataManager()
        self.application = None
    
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик команды /start"""
        user = update.effective_user
        
        self.manager.db.save_user(
            user_id=user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name or ''
        )
        
        self.manager.db.save_command(user.id, 'start')
        self.manager.db.save_message(user.id, update.effective_chat.id, '/start', True)
        
        welcome = f"""
✨ *Привет, {user.first_name}!* ✨

🛫 *Modlin Airport Bot*
Аэропорт Модлин (WMI) - Расписание прилётов

📊 *Основные команды:*
/arrivals - Ближайшие прилёты
/refresh - Обновить данные
/stats - Статистика бота

🌐 *Веб-панель управления:*
http://{WEB_HOST}:{WEB_PORT}

💫 *Сделано для группы Небесная Канцелярия*
❤️ *С любовью КЕША*
"""
        
        keyboard = [
            [InlineKeyboardButton("🛬 Показать рейсы", callback_data="show_arrivals")],
            [InlineKeyboardButton("📊 Статистика", callback_data="show_stats")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(welcome, parse_mode='Markdown', reply_markup=reply_markup)
    
    async def arrivals_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик команды /arrivals"""
        user = update.effective_user
        
        # Отправляем уведомление только если это callback_query
        if update.callback_query:
            await update.callback_query.answer("🔄 Получаю данные...")
        
        self.manager.db.save_command(user.id, 'arrivals')
        
        flights = self.manager.get_arrivals()
        
        # Проверяем, есть ли рейсы
        if not flights:
            message = "❌ *Рейсы не найдены*\n\n"
            message += "Попробуйте обновить данные командой /refresh\n"
            message += "💫 *Сделано для группы Небесная Канцелярия*\n"
            message += "❤️ *С любовью КЕША*"
            
            if update.callback_query:
                await update.callback_query.message.reply_text(message, parse_mode='Markdown')
            else:
                await update.message.reply_text(message, parse_mode='Markdown')
            return
        
        message = "🛬 *Ближайшие прилёты в аэропорт Модлин:*\n\n"
        
        for i, flight in enumerate(flights[:7], 1):
            # Безопасное получение номера рейса
            flight_number = flight.get('number', 'N/A')
            
            # Проверяем, что номер не None и не пуст
            if not flight_number or flight_number == 'N/A':
                continue
            
            icon = "✈️"
            if flight_number.startswith('FR'):
                icon = "🇮🇪"
            elif flight_number.startswith('W6'):
                icon = "🇷🇴"
            elif flight_number.startswith('LO'):
                icon = "🇵🇱"
            
            status = flight.get('status', 'N/A')
            status_icon = "🕒"
            if "Задержан" in status:
                status_icon = "⚠️"
            elif "Ожидается" in status:
                status_icon = "⏳"
            elif "По расписанию" in status:
                status_icon = "✅"
            
            origin = flight.get('origin', 'N/A')
            scheduled = flight.get('scheduled', '??:??')
            
            message += f"{i}. {icon} *{flight_number}* из {origin}\n"
            message += f"   🕐 {scheduled} - {status} {status_icon}\n\n"
        
        delayed = sum(1 for f in flights if "Задержан" in f.get('status', ''))
        expected = sum(1 for f in flights if "Ожидается" in f.get('status', ''))
        on_time = sum(1 for f in flights if "По расписанию" in f.get('status', ''))
        
        message += f"*📊 Статистика:*\n"
        message += f"• Всего рейсов: {len(flights)}\n"
        
        if delayed > 0:
            message += f"• Задержано: {delayed} ⚠️\n"
        if expected > 0:
            message += f"• Ожидается: {expected} ⏳\n"
        if on_time > 0:
            message += f"• По расписанию: {on_time} ✅\n"
        
        using_test_data = any(f.get('source') == 'test_data' for f in flights)
        
        if using_test_data:
            message += "\n⚠️ *Используются тестовые данные*\n"
            message += "Flightradar24 временно недоступен\n"
        
        parsed_at = flights[0].get('parsed_at', 'N/A') if flights else 'N/A'
        message += f"\n🔄 Обновлено: {parsed_at}\n"
        message += "💫 *Сделано для группы Небесная Канцелярия*\n"
        message += "❤️ *С любовью КЕША*"
        
        keyboard = [
            [InlineKeyboardButton("🔄 Обновить", callback_data="refresh_data")],
            [InlineKeyboardButton("📊 Статистика бота", callback_data="show_stats")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if update.callback_query:
            await update.callback_query.message.reply_text(message, parse_mode='Markdown', reply_markup=reply_markup)
        else:
            await update.message.reply_text(message, parse_mode='Markdown', reply_markup=reply_markup)
    
    async def stats_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик команды /stats"""
        user = update.effective_user
        
        self.manager.db.save_command(user.id, 'stats')
        
        stats = self.manager.get_bot_stats()
        
        message = "📊 *Статистика бота:*\n\n"
        message += f"⏱ *Аптайм:* {stats['bot']['uptime']}\n"
        message += f"👥 *Пользователи:* {stats['database']['total_users']}\n"
        message += f"💬 *Сообщения:* {stats['database']['total_messages']}\n"
        message += f"⚡ *Команды:* {stats['database']['total_commands']}\n"
        message += f"🎯 *Кэш попадания:* {stats['bot']['hit_ratio']}\n"
        message += f"🛬 *Рейсов в кэше:* {stats['bot']['cached_flights']}\n\n"
        
        message += "🌐 *Веб-панель управления:*\n"
        message += f"http://{WEB_HOST}:{WEB_PORT}\n\n"
        
        message += "💫 *Сделано для группы Небесная Канцелярия*\n"
        message += "❤️ *С любовью КЕША*"
        
        keyboard = [
            [InlineKeyboardButton("🛬 Рейсы", callback_data="show_arrivals")],
            [InlineKeyboardButton("🔄 Обновить", callback_data="refresh_data")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(message, parse_mode='Markdown', reply_markup=reply_markup)
    
    async def refresh_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик команды /refresh"""
        user = update.effective_user
        
        self.manager.db.save_command(user.id, 'refresh')
        
        await update.message.reply_text("🔄 *Обновление данных...*", parse_mode='Markdown')
        
        flights = self.manager.get_arrivals(force_refresh=True)
        
        await self.arrivals_command(update, context)
    
    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик команды /help"""
        user = update.effective_user
        
        self.manager.db.save_command(user.id, 'help')
        
        help_text = f"""
🛫 *Modlin Airport Bot - Помощь*

📋 *Доступные команды:*
/start - Начать работу с ботом
/arrivals - Показать ближайшие прилёты
/refresh - Обновить данные о рейсах
/stats - Статистика работы бота
/help - Показать эту справку

🔍 *Поиск рейсов:*
Напишите номер рейса (например: FR1002)
Или слово "Модлин" для получения информации

💫 *Сделано для группы Небесная Канцелярия*
❤️ *С любовью КЕША*
"""
        
        await update.message.reply_text(help_text, parse_mode='Markdown')
    
    async def button_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик кнопок"""
        query = update.callback_query
        await query.answer()
        
        user = update.effective_user
        
        if query.data == "show_arrivals":
            self.manager.db.save_command(user.id, 'button_arrivals')
            await self.arrivals_command(update, context)
        elif query.data == "refresh_data":
            self.manager.db.save_command(user.id, 'button_refresh')
            await query.message.reply_text("🔄 *Обновление данных...*", parse_mode='Markdown')
            flights = self.manager.get_arrivals(force_refresh=True)
            await self.arrivals_command(update, context)
        elif query.data == "show_stats":
            self.manager.db.save_command(user.id, 'button_stats')
            await self.stats_command(update, context)
    
    async def handle_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка текстовых сообщений"""
        if not update.message or update.message.from_user.is_bot:
            return
        
        user = update.effective_user
        text = update.message.text.strip()
        
        self.manager.db.save_user(
            user_id=user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name or ''
        )
        
        self.manager.db.save_message(user.id, update.effective_chat.id, text)
        
        # Проверяем, является ли текст номером рейса
        import re
        text_upper = text.upper().replace(' ', '')
        flight_pattern = r'^(FR|W6|LO)\d+$'
        
        if re.match(flight_pattern, text_upper):
            # Это номер рейса
            flights = self.manager.get_arrivals()
            found_flights = [f for f in flights if text_upper in f['number'].replace(' ', '').upper()]
            
            if found_flights:
                message = f"🔍 *Найден рейс {text}:*\n\n"
                for flight in found_flights[:3]:
                    icon = "🇮🇪" if flight['number'].startswith('FR') else "🇷🇴" if flight['number'].startswith('W6') else "🇵🇱"
                    message += f"{icon} *{flight['number']}* из {flight['origin']}\n"
                    message += f"Время: {flight['scheduled']}\n"
                    message += f"Статус: {flight['status']}\n\n"
            else:
                message = f"❌ *Рейс {text} не найден*\n\n"
                message += "Попробуйте обновить данные командой /refresh"
            
            await update.message.reply_text(message, parse_mode='Markdown')
            return
        
        # Ключевые слова
        keywords = ['модлин', 'modlin', 'рейс', 'расписание', 'аэропорт', 'рейсы', 'самолет']
        if any(keyword in text.lower() for keyword in keywords):
            await update.message.reply_text(
                "✈️ *Модлин - аэропорт Варшавы*\n\n"
                "Используйте /arrivals для расписания прилётов\n"
                "Или /stats для статистики работы бота\n\n"
                "💫 *Сделано для группы Небесная Канцелярия*\n"
                "❤️ *С любовью КЕША*",
                parse_mode='Markdown'
            )
    
    def setup_handlers(self, application):
        """Настройка обработчиков"""
        # Регистрируем обработчики команд
        application.add_handler(CommandHandler("start", self.start_command))
        application.add_handler(CommandHandler("arrivals", self.arrivals_command))
        application.add_handler(CommandHandler("stats", self.stats_command))
        application.add_handler(CommandHandler("status", self.stats_command))
        application.add_handler(CommandHandler("refresh", self.refresh_command))
        application.add_handler(CommandHandler("help", self.help_command))
        
        # Обработчик кнопок
        application.add_handler(CallbackQueryHandler(self.button_handler))
        
        # Обработчик текстовых сообщений
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_text))
    
    def run(self):
        """Запуск бота"""
        print("\n" + "=" * 60)
        print("🚀 Запуск Telegram бота Modlin Airport")
        print("=" * 60)
        
        # Проверяем наличие токена
        if not TOKEN or TOKEN == 'ваш_токен_здесь':
            print("❌ ОШИБКА: Укажите TELEGRAM_TOKEN в файле .env")
            print("Пример: TELEGRAM_TOKEN=5417553014:AAHgSRHOsyH0js_p-yXjx2yUWmiVEK-lyzA")
            return
        
        # Создаем приложение
        self.application = Application.builder().token(self.token).build()
        
        # Настраиваем обработчики
        self.setup_handlers(self.application)
        
        print(f"\n✅ Telegram бот запускается...")
        print(f"📊 База данных: bot_stats.db")
        print(f"📝 Логи: logs/telegram_bot.log")
        print("\n" + "=" * 60)
        print("💫 Сделано для группы Небесная Канцелярия")
        print("❤️ С любовью КЕША")
        print("=" * 60 + "\n")
        
        # Запускаем бота
        logger.info("🤖 Telegram бот запущен")
        self.application.run_polling(drop_pending_updates=True)

# ========== ЗАПУСК ==========
def main():
    """Основная функция запуска Telegram бота"""
    bot = TelegramBot(TOKEN)
    bot.run()

if __name__ == '__main__':
    main()