# bot_core.py - Общее ядро системы
import os
import logging
import time
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, List, Any
import requests

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ========== БАЗА ДАННЫХ ==========
class Database:
    def __init__(self, db_path='bot_stats.db'):
        self.db_path = db_path
        self.init_db()
    
    def init_db(self):
        """Инициализация базы данных"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                messages_count INTEGER DEFAULT 0,
                last_activity TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                chat_id INTEGER,
                message_text TEXT,
                is_command BOOLEAN,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS commands (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                command TEXT,
                parameters TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def save_user(self, user_id: int, username: str, first_name: str, last_name: str = ''):
        """Сохранение/обновление пользователя"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT OR REPLACE INTO users 
            (user_id, username, first_name, last_name, last_activity) 
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, username, first_name, last_name, datetime.now()))
        
        conn.commit()
        conn.close()
    
    def save_message(self, user_id: int, chat_id: int, message_text: str, is_command: bool = False):
        """Сохранение сообщения"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            UPDATE users SET 
            messages_count = messages_count + 1,
            last_activity = ?
            WHERE user_id = ?
        ''', (datetime.now(), user_id))
        
        cursor.execute('''
            INSERT INTO messages (user_id, chat_id, message_text, is_command)
            VALUES (?, ?, ?, ?)
        ''', (user_id, chat_id, message_text, is_command))
        
        conn.commit()
        conn.close()
    
    def save_command(self, user_id: int, command: str, parameters: str = ''):
        """Сохранение команды"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO commands (user_id, command, parameters)
            VALUES (?, ?, ?)
        ''', (user_id, command, parameters))
        
        conn.commit()
        conn.close()
    
    def get_stats(self) -> Dict[str, Any]:
        """Получение статистики"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('SELECT COUNT(*) FROM users')
        total_users = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM messages')
        total_messages = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM commands')
        total_commands = cursor.fetchone()[0]
        
        time_threshold = datetime.now() - timedelta(hours=24)
        cursor.execute('''
            SELECT COUNT(DISTINCT user_id) FROM messages 
            WHERE timestamp > ?
        ''', (time_threshold,))
        active_users = cursor.fetchone()[0]
        
        cursor.execute('''
            SELECT command, COUNT(*) as count FROM commands 
            GROUP BY command ORDER BY count DESC LIMIT 5
        ''')
        popular_commands = cursor.fetchall()
        
        conn.close()
        
        return {
            'total_users': total_users,
            'total_messages': total_messages,
            'total_commands': total_commands,
            'active_users_24h': active_users,
            'popular_commands': popular_commands
        }

# ========== МЕНЕДЖЕР ДАННЫХ ==========
class DataManager:
    def __init__(self):
        self.db = Database()
        self.cached_flights = []
        self.last_update = None
        self.cache_duration = 300  # 5 минут
        self.cache_hits = 0
        self.cache_misses = 0
        self.start_time = datetime.now()
    
    def get_arrivals(self, force_refresh=False) -> List[Dict]:
        """Получение данных о прилётах"""
        now = datetime.now()
        
        if (not force_refresh and 
            self.cached_flights and 
            self.last_update and 
            (now - self.last_update).total_seconds() < self.cache_duration):
            
            self.cache_hits += 1
            return self.cached_flights
        
        self.cache_misses += 1
        flights = self._fetch_flights()
        self.cached_flights = flights
        self.last_update = now
        return flights
    
    def _fetch_flights(self) -> List[Dict]:
        """Получение рейсов"""
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            
            try:
                url = "https://api.flightradar24.com/common/v1/airport.json?code=WMI&plugin[]=schedule&plugin-setting[schedule][mode]=arrivals&page=1&limit=10"
                response = requests.get(url, headers=headers, timeout=10)
                
                if response.status_code == 200:
                    flights = self._parse_api_response(response.json())
                    if flights:
                        logger.info(f"✅ Получено {len(flights)} рейсов из API")
                        return flights
                    else:
                        logger.warning("⚠️ API вернул пустой ответ, используем тестовые данные")
            except requests.exceptions.RequestException as e:
                logger.warning(f"⚠️ Ошибка API: {e}, используем тестовые данные")
            
            return self._get_test_flights()
            
        except Exception as e:
            logger.error(f"❌ Ошибка получения рейсов: {e}")
            return self._get_test_flights()
    
    def _parse_api_response(self, data: Dict) -> List[Dict]:
        """Парсинг API ответа"""
        flights = []
        
        try:
            # Альтернативный путь парсинга
            arrivals_data = data.get('result', {}).get('response', {}).get('airport', {}).get('pluginData', {}).get('schedule', {}).get('arrivals', {}).get('data', [])
            
            if not arrivals_data:
                logger.warning("⚠️ arrivals_data пуст в API ответе")
                return flights
            
            for flight_data in arrivals_data[:8]:
                try:
                    flight_info = flight_data.get('flight', {})
                    
                    flight_number = flight_info.get('identification', {}).get('number', {}).get('default', 'N/A')
                    origin = flight_info.get('airport', {}).get('origin', {}).get('name', 'N/A')
                    airline = flight_info.get('airline', {}).get('name', 'N/A')
                    
                    flight = {
                        'number': flight_number,
                        'origin': origin,
                        'scheduled': self._parse_timestamp(flight_info.get('time', {}).get('scheduled', {}).get('arrival')),
                        'status': self._convert_status(flight_info.get('status', {}).get('text', 'N/A')),
                        'airline': airline,
                        'parsed_at': datetime.now().strftime('%H:%M'),
                        'source': 'flightradar24'
                    }
                    
                    if flight['number'] != 'N/A' and flight['origin'] != 'N/A':
                        flights.append(flight)
                        logger.debug(f"✈️ Парсено: {flight['number']} из {flight['origin']}")
                        
                except Exception as e:
                    logger.debug(f"⚠️ Ошибка парсинга рейса: {e}")
                    continue
            
            if flights:
                logger.info(f"✅ Успешно распарсено {len(flights)} рейсов")
                    
        except Exception as e:
            logger.error(f"❌ Ошибка парсинга API: {e}")
        
        return flights if flights else self._get_test_flights()
    
    def _parse_timestamp(self, timestamp):
        """Парсинг временной метки"""
        if timestamp:
            try:
                return datetime.fromtimestamp(timestamp).strftime('%H:%M')
            except:
                pass
        return '??:??'
    
    def _convert_status(self, status_text: str) -> str:
        """Конвертация статуса на русский"""
        status_map = {
            'landed': 'Приземлился',
            'estimated': 'Ожидается',
            'scheduled': 'По расписанию',
            'delayed': 'Задержан',
            'cancelled': 'Отменён',
        }
        
        status_lower = status_text.lower()
        for eng, rus in status_map.items():
            if eng in status_lower:
                return rus
        
        return status_text
    
    def _get_test_flights(self) -> List[Dict]:
        """Тестовые данные"""
        current_time = datetime.now()
        
        flights = [
            {
                'number': 'FR 1002',
                'origin': 'БЕРГАМО',
                'scheduled': (current_time + timedelta(minutes=30)).strftime('%H:%M'),
                'status': 'Ожидается',
                'airline': 'Ryanair',
                'parsed_at': current_time.strftime('%H:%M'),
                'source': 'test_data'
            },
            {
                'number': 'W6 1422',
                'origin': 'КИШИНЁВ',
                'scheduled': (current_time + timedelta(minutes=45)).strftime('%H:%M'),
                'status': 'Задержан',
                'airline': 'Wizz Air',
                'parsed_at': current_time.strftime('%H:%M'),
                'source': 'test_data'
            },
            {
                'number': 'FR 4178',
                'origin': 'ДУБЛИН',
                'scheduled': (current_time + timedelta(minutes=60)).strftime('%H:%M'),
                'status': 'По расписанию',
                'airline': 'Ryanair',
                'parsed_at': current_time.strftime('%H:%M'),
                'source': 'test_data'
            },
            {
                'number': 'FR 4036',
                'origin': 'ЛОНДОН СТАНСТЕД',
                'scheduled': (current_time + timedelta(minutes=90)).strftime('%H:%M'),
                'status': 'Ожидается',
                'airline': 'Ryanair',
                'parsed_at': current_time.strftime('%H:%M'),
                'source': 'test_data'
            },
            {
                'number': 'W6 1404',
                'origin': 'БРИНДИЗИ',
                'scheduled': (current_time + timedelta(minutes=120)).strftime('%H:%M'),
                'status': 'По расписанию',
                'airline': 'Wizz Air',
                'parsed_at': current_time.strftime('%H:%M'),
                'source': 'test_data'
            }
        ]
        
        return flights
    
    def get_bot_stats(self) -> Dict[str, Any]:
        """Получение статистики бота"""
        db_stats = self.db.get_stats()
        
        uptime_seconds = int((datetime.now() - self.start_time).total_seconds())
        days = uptime_seconds // 86400
        hours = (uptime_seconds % 86400) // 3600
        minutes = (uptime_seconds % 3600) // 60
        seconds = uptime_seconds % 60
        
        uptime_str = f"{days}д {hours}ч {minutes}м {seconds}с"
        
        total_cache = self.cache_hits + self.cache_misses
        hit_ratio = f"{(self.cache_hits / total_cache * 100):.1f}%" if total_cache > 0 else "0%"
        
        return {
            'bot': {
                'start_time': self.start_time.strftime('%Y-%m-%d %H:%M:%S'),
                'uptime': uptime_str,
                'is_running': True,
                'cache_hits': self.cache_hits,
                'cache_misses': self.cache_misses,
                'hit_ratio': hit_ratio,
                'cached_flights': len(self.cached_flights),
                'last_update': self.last_update.strftime('%Y-%m-%d %H:%M:%S') if self.last_update else 'Никогда'
            },
            'database': db_stats
        }