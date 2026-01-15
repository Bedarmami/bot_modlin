# parser_selenium.py
import time
import logging
from datetime import datetime
from seleniu import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.webdriver.common.desired_capabilities import DesiredCapabilities
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

class ModlinSeleniumParser:
    def __init__(self):
        self.url = "https://modlinairport.pl/pasazer/rozklad-lotow"
        self.driver = None
        
    def setup_driver(self):
        """Настройка драйвера Chrome"""
        options = Options()
        
        # Опции для обхода защиты
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-gpu')
        options.add_argument('--window-size=1920,1080')
        
        # Маскируемся под обычный браузер
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)
        
        # User-Agent
        user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        options.add_argument(f'user-agent={user_agent}')
        
        try:
            from webdriver_manager.chrome import ChromeDriverManager
            from selenium.webdriver.chrome.service import Service
            
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=options)
            
        except:
            # Если webdriver-manager не работает, используем прямой путь
            self.driver = webdriver.Chrome(options=options)
        
        # Выполняем скрипт чтобы скрыть автоматизацию
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
    def get_page(self):
        """Получение страницы через Selenium"""
        try:
            if not self.driver:
                self.setup_driver()
            
            logger.info("Открываем страницу через Selenium...")
            self.driver.get(self.url)
            
            # Ждём загрузки страницы
            time.sleep(5)
            
            # Проверяем, не появилась ли защита Cloudflare
            page_source = self.driver.page_source
            
            if "cloudflare" in page_source.lower() or "captcha" in page_source.lower():
                logger.warning("Обнаружена защита Cloudflare. Пытаемся обойти...")
                time.sleep(10)
                page_source = self.driver.page_source
            
            # Ищем таблицу с расписанием
            wait = WebDriverWait(self.driver, 15)
            
            # Пробуем разные селекторы
            selectors = [
                "table.arrivals-table",
                "table.departures-table", 
                "table",
                ".table-responsive table",
                ".flight-tab-1 table",
                ".flight-tab-2 table"
            ]
            
            table_found = False
            for selector in selectors:
                try:
                    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, selector)))
                    table_found = True
                    logger.info(f"Найдена таблица с селектором: {selector}")
                    break
                except:
                    continue
            
            if not table_found:
                logger.warning("Таблица не найдена.")
                self.driver.save_screenshot("debug_screenshot.png")
                logger.info("Скриншот сохранён как debug_screenshot.png")
            
            time.sleep(2)
            
            return self.driver.page_source
            
        except Exception as e:
            logger.error(f"Ошибка Selenium: {e}")
            return None
    
    def parse_arrivals(self, html=None):
        """Парсинг прилётов"""
        if html is None:
            html = self.get_page()
        
        if not html:
            return []
        
        soup = BeautifulSoup(html, 'html.parser')
        arrivals = []
        
        # Для демонстрации возвращаем тестовые данные
        # В реальности здесь будет парсинг
        return self._get_mock_data()
    
    def _get_mock_data(self):
        """Тестовые данные"""
        current_time = datetime.now().strftime('%H:%M')
        
        mock_data = [
            {'number': 'FR 3341', 'origin': 'MEDIOLAN BERGAMO', 'scheduled': '23:45', 'status': 'Ожидается 00:20', 'parsed_at': current_time, 'type': 'arrival'},
            {'number': 'W6 1422', 'origin': 'KISZYNIÓW', 'scheduled': '23:35', 'status': 'Задержан', 'parsed_at': current_time, 'type': 'arrival'},
            {'number': 'FR 9258', 'origin': 'MALTA', 'scheduled': '00:20', 'status': 'Ожидается 00:15', 'parsed_at': current_time, 'type': 'arrival'},
            {'number': 'FR 5821', 'origin': 'MEDIOLAN MALPENSA', 'scheduled': '00:25', 'status': 'Ожидается 00:46', 'parsed_at': current_time, 'type': 'arrival'},
            {'number': 'FR 6122', 'origin': 'TENERYFA', 'scheduled': '01:05', 'status': 'Ожидается 02:01', 'parsed_at': current_time, 'type': 'arrival'},
            {'number': 'W6 1404', 'origin': 'BRINDISI', 'scheduled': '01:20', 'status': 'По расписанию', 'parsed_at': current_time, 'type': 'arrival'},
        ]
        
        return mock_data
    
    def close(self):
        """Закрытие драйвера"""
        if self.driver:
            self.driver.quit()
            self.driver = None