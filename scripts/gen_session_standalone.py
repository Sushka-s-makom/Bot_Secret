"""
gen_session_standalone.py — генератор StringSession.

Запусти на своём компьютере ОДИН РАЗ:
    pip install telethon python-dotenv
    python scripts/gen_session_standalone.py

Скрипт попросит номер телефона и код прямо в терминале,
затем выведет SESSION_STRING — вставь её в .env файл.

Никакие данные никуда не отправляются. Всё происходит
напрямую между твоим компьютером и серверами Telegram.
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from telethon.sync import TelegramClient
from telethon.sessions import StringSession

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

API_ID   = os.environ.get("API_ID")
API_HASH = os.environ.get("API_HASH")
PROXY_URL = os.environ.get("PROXY_URL") or None

if not API_ID or not API_HASH:
    print("Ошибка: API_ID и API_HASH должны быть в .env файле.")
    print("Получить на https://my.telegram.org → App configuration")
    exit(1)

API_ID = int(API_ID)


def get_proxy():
    if not PROXY_URL:
        return None
    try:
        import socks
        from urllib.parse import urlparse
        p = urlparse(PROXY_URL)
        pt = {
            "socks5": socks.SOCKS5,
            "socks4": socks.SOCKS4,
            "http":   socks.HTTP,
        }.get(p.scheme.lower(), socks.SOCKS5)
        return {
            "proxy_type": pt,
            "addr":       p.hostname,
            "port":       p.port,
            "username":   p.username or None,
            "password":   p.password or None,
            "rdns":       True,
        }
    except ImportError:
        print("Для прокси установи: pip install PySocks")
        return None


def main():
    print("=" * 60)
    print("  Генератор StringSession")
    print("=" * 60)
    print()

    proxy = get_proxy()
    if proxy:
        print(f"Используется прокси: {PROXY_URL}")

    print("Подключаюсь к Telegram...")
    print()

    with TelegramClient(StringSession(), API_ID, API_HASH, proxy=proxy) as client:
        client.start()
        me = client.get_me()

        if getattr(me, "bot", False):
            print()
            print("Ошибка: это сессия бота, а не аккаунта.")
            print("Вводи номер телефона (+79001234567), не токен от BotFather.")
            return

        session_string = client.session.save()

    print()
    print("=" * 60)
    print("  Готово! Твой SESSION_STRING:")
    print("=" * 60)
    print()
    print(session_string)
    print()
    print("=" * 60)
    print()
    print("Вставь эту строку в .env файл:")
    print(f"SESSION_STRING={session_string}")
    print()
    print(f"Аккаунт: {me.first_name or ''} {me.last_name or ''} | +{me.phone}")


if __name__ == "__main__":
    main()
