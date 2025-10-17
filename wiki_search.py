#!/usr/bin/env python3
"""
Wikipedia Six Degrees of Separation Finder
Находит цепочку переходов между двумя статьями Wikipedia
Оптимизированная версия с двунаправленным BFS
"""

import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from collections import deque
import time
import sys


# Глобальный кэш для страниц
page_cache = {}


def extract_language(url):
    """Извлекает код языка из URL википедии (en, ru, etc)"""
    parsed = urlparse(url)
    # en.wikipedia.org -> en
    lang = parsed.netloc.split('.')[0]
    return lang


def normalize_url(url, base_lang):
    """Нормализует URL к полному виду"""
    if url.startswith('/wiki/'):
        return f"https://{base_lang}.wikipedia.org{url}"
    return url


def get_wiki_links(url, base_lang, rate_limit, max_links=100):
    """
    Получает ссылки на статьи википедии из основного контента страницы
    
    Args:
        url: URL статьи
        base_lang: язык википедии (en, ru, etc)
        rate_limit: максимум запросов в минуту
        max_links: максимальное количество ссылок для возврата
    
    Returns:
        set: множество URL статей (ограничено max_links)
    """
    # Проверяем кэш
    if url in page_cache:
        return page_cache[url]
    
    # Rate limiting
    delay = 60.0 / rate_limit
    time.sleep(delay)
    
    try:
        headers = {
            'User-Agent': 'WikiPathFinder/1.0 (Educational Project)'
        }
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Ищем основной контент статьи
        content = soup.find('div', {'id': 'mw-content-text'})
        if not content:
            page_cache[url] = set()
            return set()
        
        # Ищем первые параграфы (они обычно содержат самые важные ссылки)
        main_content = content.find('div', {'class': 'mw-parser-output'})
        if not main_content:
            main_content = content
        
        links = []
        links_set = set()
        
        # Приоритет: сначала параграфы, потом все остальное
        for p in main_content.find_all(['p', 'li'], limit=50):
            for link in p.find_all('a', href=True):
                href = link['href']
                
                # Только внутренние ссылки википедии
                if not href.startswith('/wiki/'):
                    continue
                
                # Исключаем служебные страницы
                if any(x in href for x in [':', 'Special:', 'File:', 'Help:', 'Template:', 'Category:', 'Wikipedia:', 'Talk:', 'Portal:']):
                    continue
                
                # Исключаем якоря
                if '#' in href:
                    href = href.split('#')[0]
                
                if href and href not in links_set:
                    full_url = normalize_url(href, base_lang)
                    links.append(full_url)
                    links_set.add(href)
                    
                    # Ограничиваем количество ссылок
                    if len(links) >= max_links:
                        break
            
            if len(links) >= max_links:
                break
        
        result = set(links)
        page_cache[url] = result
        return result
    
    except Exception as e:
        print(f"Ошибка при получении {url}: {e}")
        page_cache[url] = set()
        return set()


def bidirectional_bfs(start_url, target_url, base_lang, rate_limit, max_depth=5):
    """
    Двунаправленный поиск: одновременно с обоих концов
    
    Args:
        start_url: начальная статья
        target_url: целевая статья
        base_lang: язык википедии
        rate_limit: лимит запросов в минуту
        max_depth: максимальная глубина поиска
    
    Returns:
        list: путь от start к target или None
    """
    if start_url == target_url:
        return [start_url]
    
    # Две очереди: от начала и от конца
    queue_forward = deque([(start_url, 0)])
    queue_backward = deque([(target_url, 0)])
    
    # Для восстановления пути
    parent_forward = {start_url: None}
    parent_backward = {target_url: None}
    
    # Посещенные страницы
    visited_forward = {start_url}
    visited_backward = {target_url}
    
    def reconstruct_path(meet_point):
        """Восстанавливает путь через точку встречи"""
        # Путь от старта до точки встречи
        path1 = []
        current = meet_point
        while current:
            path1.append(current)
            current = parent_forward.get(current)
        path1.reverse()
        
        # Путь от точки встречи до цели
        path2 = []
        current = parent_backward.get(meet_point)
        while current:
            path2.append(current)
            current = parent_backward.get(current)
        
        return path1 + path2
    
    # Чередуем поиск с обоих направлений
    while queue_forward and queue_backward:
        # Шаг вперед
        if queue_forward:
            current_url, depth = queue_forward.popleft()
            
            if depth < max_depth:
                print(f"→ Вперед ({depth + 1}/5): {current_url.split('/wiki/')[-1]}")
                
                links = get_wiki_links(current_url, base_lang, rate_limit, max_links=50)
                
                for link in links:
                    # Проверяем встречу
                    if link in visited_backward:
                        parent_forward[link] = current_url
                        return reconstruct_path(link)
                    
                    if link not in visited_forward:
                        visited_forward.add(link)
                        parent_forward[link] = current_url
                        queue_forward.append((link, depth + 1))
        
        # Шаг назад
        if queue_backward:
            current_url, depth = queue_backward.popleft()
            
            if depth < max_depth:
                print(f"← Назад ({depth + 1}/5): {current_url.split('/wiki/')[-1]}")
                
                links = get_wiki_links(current_url, base_lang, rate_limit, max_links=50)
                
                for link in links:
                    # Проверяем встречу
                    if link in visited_forward:
                        parent_backward[link] = current_url
                        return reconstruct_path(link)
                    
                    if link not in visited_backward:
                        visited_backward.add(link)
                        parent_backward[link] = current_url
                        queue_backward.append((link, depth + 1))
    
    return None


def format_path(path):
    """Форматирует путь для вывода"""
    if not path:
        return "Путь не найден за 5 переходов"
    
    # Извлекаем названия статей из URL
    titles = [url.split('/wiki/')[-1] for url in path]
    return " => ".join(titles)


def main():
    if len(sys.argv) != 4:
        print("Использование: python wiki_search.py URL1 URL2 RATE_LIMIT")
        print("Пример: python wiki_search.py \"https://en.wikipedia.org/wiki/Six_degrees_of_separation\" \"https://en.wikipedia.org/wiki/American_Broadcasting_Company\" 10")
        sys.exit(1)
    
    url1 = sys.argv[1]
    url2 = sys.argv[2]
    
    try:
        rate_limit = int(sys.argv[3])
        if rate_limit <= 0:
            raise ValueError
    except ValueError:
        print("Rate limit должен быть положительным числом")
        sys.exit(1)
    
    # Проверяем, что оба URL на одном языке
    lang1 = extract_language(url1)
    lang2 = extract_language(url2)
    
    if lang1 != lang2:
        print(f"Ошибка: статьи на разных языках ({lang1} и {lang2})")
        sys.exit(1)
    
    base_lang = lang1
    
    print(f"Поиск пути между статьями (язык: {base_lang}, rate limit: {rate_limit} req/min)")
    print(f"Старт: {url1.split('/wiki/')[-1]}")
    print(f"Цель: {url2.split('/wiki/')[-1]}")
    print()
    
    # Поиск в направлении url1 -> url2
    print("=" * 60)
    print("Направление: URL1 => URL2")
    print("=" * 60)
    global page_cache
    page_cache = {}  # Очищаем кэш
    path1 = bidirectional_bfs(url1, url2, base_lang, rate_limit)
    
    print()
    
    # Поиск в направлении url2 -> url1
    print("=" * 60)
    print("Направление: URL2 => URL1")
    print("=" * 60)
    page_cache = {}  # Очищаем кэш
    path2 = bidirectional_bfs(url2, url1, base_lang, rate_limit)
    
    print()
    print("=" * 60)
    print("РЕЗУЛЬТАТ")
    print("=" * 60)
    
    if path1:
        print(f"URL1 => URL2: {format_path(path1)}")
        print(f"  Длина пути: {len(path1)} статей")
    else:
        print("URL1 => URL2: Путь не найден за 5 переходов")
    
    print()
    
    if path2:
        print(f"URL2 => URL1: {format_path(path2)}")
        print(f"  Длина пути: {len(path2)} статей")
    else:
        print("URL2 => URL1: Путь не найден за 5 переходов")


if __name__ == "__main__":
    main()
